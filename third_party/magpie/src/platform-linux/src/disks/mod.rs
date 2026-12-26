/* src/disks/mod.rs
 *
 * Copyright 2025 Mission Center Developers
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, either version 3 of the License, or
 * (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program.  If not, see <http://www.gnu.org/licenses/>.
 *
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

use std::collections::HashMap;

use phf::phf_set;
use uucore::fsext::read_fs_list;

use magpie_platform::disks::{DiskList, IoSample};

use crate::disks::disk_wrapper::DiskWrapper;
use crate::{async_runtime, sync, system_bus};

pub use manager::DisksManager;

mod disk_wrapper;
mod manager;
mod passive;
mod smart_data;
mod stats;
mod util;

const PASSIVE: bool = cfg!(feature = "tempmon-storage");

static IGNORED_DISK_PREFIXES: phf::Set<&'static str> = phf_set! {
    "loop",
    "ram",
    "zram",
    "fd",
    "md",
    "dm",
    "zd",
};

pub struct DisksCache {
    udisks2: Option<udisks2::Client>,

    list: DiskList,
    disk_wrappers: HashMap<String, DiskWrapper>,
}

impl magpie_platform::disks::DisksCache for DisksCache {
    fn new() -> Self
    where
        Self: Sized,
    {
        let read_id = |file| {
            std::fs::read_to_string(file)
                .ok()
                .map(|s| s.trim().to_owned())
                .filter(|s| !s.is_empty())
        };
        let list = DiskList {
            complete: Some(false),
            sequence: Some(0),
            backend_id: read_id("/proc/sys/kernel/random/uuid"),
            boot_id: read_id("/proc/sys/kernel/random/boot_id"),
            ..Default::default()
        };
        let bus = match system_bus().filter(|bus| !PASSIVE || passive::running(bus)) {
            Some(bus) => bus.clone(),
            None => {
                log::debug!("System bus or active UDisks service unavailable");
                return Self {
                    list,
                    udisks2: None,

                    disk_wrappers: HashMap::new(),
                };
            }
        };

        let rt = async_runtime();
        let udisks2 = match sync!(rt, udisks2::Client::new_for_connection(bus)) {
            Ok(udisks2) => Some(udisks2),
            Err(e) => {
                log::warn!("Failed to connect to udisks2: {}", e);
                None
            }
        };

        Self {
            list,
            udisks2,

            disk_wrappers: HashMap::new(),
        }
    }

    fn refresh(&mut self) {
        self.list.complete = Some(false);
        self.list.started_ns = stats::clock(libc::CLOCK_MONOTONIC);
        self.list.sequence = self.list.sequence.and_then(|n| n.checked_add(1));
        let udisks2 = self.udisks2.as_ref();
        let rt = async_runtime();

        let dir = match std::fs::read_dir("/sys/block") {
            Ok(dir) => dir,
            Err(e) => {
                log::warn!("Failed to read `/sys/block`: {e}");
                return;
            }
        };

        // Warmup and subsequent refreshes use exactly the same policy.
        let roots = PASSIVE.then(passive::system_disks);
        let mounts = (!PASSIVE).then(read_fs_list).and_then(Result::ok);
        let fs_list = mounts.map(|mut mis| {
            let mut fs_list: HashMap<String, Vec<_>> = HashMap::with_capacity(mis.len());
            for mi in mis
                .drain(..)
                .filter(|mi| !mi.dummy && !mi.remote && mi.dev_name.starts_with("/dev"))
            {
                let key = std::fs::canonicalize(&mi.dev_name)
                    .ok()
                    .map(|p| p.to_string_lossy().to_string())
                    // if ANYTHING goes wrong lets forget about this whole misadventure
                    .unwrap_or_else(|| mi.dev_name.clone());
                fs_list.entry(key).or_default().push(mi);
            }
            fs_list
        });

        let mut new_wrappers: HashMap<_, _> = Default::default();

        let sys = std::path::Path::new("/sys");
        for entry in dir {
            let Ok(entry) = entry else { return };
            let file_name = entry.file_name();
            let Some(disk_id) = file_name.to_str() else {
                return;
            };
            if IGNORED_DISK_PREFIXES
                .iter()
                .any(|prefix| disk_id.starts_with(prefix))
            {
                continue;
            }

            let path = entry.path();
            let diskseq = stats::generation(&path);
            let mut disk_wrapper = match self
                .disk_wrappers
                .remove(disk_id)
                .filter(|w| w.disk.io_sample.as_ref().and_then(|io| io.diskseq) == diskseq)
            {
                Some(d) => d,
                None => {
                    if let Some((udisks2, object)) = udisks2
                        .and_then(|client| util::object(client, disk_id).map(|obj| (client, obj)))
                    {
                        sync!(rt, DiskWrapper::new(disk_id, udisks2, object))
                    } else if PASSIVE {
                        // Do not start UDisks just to list block devices.
                        let mut wrapper = DiskWrapper::default();
                        wrapper.disk_id = disk_id.to_owned();
                        wrapper.disk = sync!(rt, wrapper.create_disk_obj());

                        wrapper
                    } else {
                        continue;
                    }
                }
            };

            sync!(rt, disk_wrapper.update_disk_obj(udisks2));

            if let Some(roots) = &roots {
                disk_wrapper.disk.is_system = roots.contains(disk_id);
            } else if let Some(fs_list) = fs_list.as_ref() {
                disk_wrapper.update_partitions(fs_list);
            }

            let dev = stats::leaf(sys, &path);
            let io = IoSample {
                diskseq,
                leaf: Some(dev.is_some()),
                dev,
                ..Default::default()
            };
            stats::Stats::sample(&path, &mut disk_wrapper.disk, &mut disk_wrapper.stats, io);
            // Never publish mixed metadata and counters. Keep the last complete list.
            if stats::generation(&path) != diskseq || !path.exists() {
                return;
            }
            new_wrappers.insert(disk_id.to_string(), disk_wrapper);
        }

        self.disk_wrappers = new_wrappers;

        self.list.complete = Some(true);
        self.list.disks = self
            .disk_wrappers
            .values()
            .map(|v| v.disk.clone())
            .collect();
    }

    fn snapshot(&self) -> DiskList {
        self.list.clone()
    }
}

#[cfg(test)]
mod tests {
    use magpie_platform::disks::DisksCache;

    #[test]
    fn test_disks_cache() {
        let mut cache = super::DisksCache::new();
        cache.refresh();
    }
}
