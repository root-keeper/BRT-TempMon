// SPDX-License-Identifier: GPL-3.0-or-later
// TempMon storage profile. No mounted paths or device nodes are opened here.

use std::collections::HashSet;
use std::fs;
use std::path::{Path, PathBuf};

pub(super) fn running(bus: &zbus::Connection) -> bool {
    crate::async_runtime().block_on(async {
        let Ok(proxy) = zbus::fdo::DBusProxy::new(bus).await else {
            return false;
        };
        let Ok(name) = "org.freedesktop.UDisks2".try_into() else {
            return false;
        };
        proxy.name_has_owner(name).await.unwrap_or(false)
    })
}

pub(super) fn temperature(ata: Option<f64>, nvme: Option<u16>) -> Option<u32> {
    ata.filter(|k| k.is_finite() && *k > 0.0)
        .or_else(|| nvme.filter(|k| *k > 0).map(f64::from))
        .map(|k| (k * 1000.0).round() as u32)
        .filter(|mk| *mk > 0)
}

pub(super) fn system_disks() -> HashSet<String> {
    let Ok(data) = fs::read("/proc/self/mountinfo") else {
        return HashSet::new();
    };
    roots(&String::from_utf8_lossy(&data), Path::new("/sys"))
}

fn root_node(line: &str, sys: &Path) -> Option<PathBuf> {
    let (mount, source) = line.split_once(" - ")?;
    let mut fields = mount.split_ascii_whitespace();
    let dev = fields.nth(2)?;
    if fields.nth(1)? != "/" {
        return None;
    }
    let (major, minor) = dev.split_once(':')?;
    let major = major.parse::<u32>().ok()?;
    let minor = minor.parse::<u32>().ok()?;
    if major != 0 {
        return Some(sys.join(format!("dev/block/{major}:{minor}")));
    }
    // Btrfs may have an anonymous superblock dev_t. Use the source name
    // only as a sysfs key. Never resolve a mount path or a /dev symlink.
    let mut fields = source.split_ascii_whitespace();
    if fields.next()? != "btrfs" {
        return None;
    }
    let name = fields.next()?.strip_prefix("/dev/")?;
    if let Some(alias) = name.strip_prefix("mapper/") {
        // A Btrfs root on LUKS can name the mapper alias instead of dm-N.
        for entry in fs::read_dir(sys.join("block")).ok()?.flatten() {
            if entry.file_name().as_encoded_bytes().starts_with(b"dm-")
                && fs::read_to_string(entry.path().join("dm/name"))
                    .is_ok_and(|n| n.trim_end() == alias)
            {
                return Some(entry.path());
            }
        }
        return None;
    }
    if name.is_empty() || name.contains('/') || matches!(name, "." | "..") {
        return None;
    }
    Some(sys.join("class/block").join(name))
}

fn roots(mountinfo: &str, sys: &Path) -> HashSet<String> {
    let mut result = HashSet::new();
    let mut seen = HashSet::new();
    let mut pending: Vec<_> = mountinfo.lines().filter_map(|s| root_node(s, sys)).collect();
    while let Some(path) = pending.pop() {
        let Ok(mut node) = path.canonicalize() else { continue };
        if node.join("partition").exists() {
            node.pop();
        }
        if !seen.insert(node.clone()) {
            continue;
        }
        if let Some(name) = node.file_name().and_then(|n| n.to_str()) {
            result.insert(name.to_owned());
        }
        // Follow stacked roots (dm-crypt, LVM, md) down to whole devices.
        if let Ok(entries) = fs::read_dir(node.join("slaves")) {
            pending.extend(entries.flatten().map(|e| e.path()));
        }
    }
    result
}

#[cfg(all(test, feature = "tempmon-storage"))]
mod tests {
    use super::*;
    use std::os::unix::fs::symlink;

    #[test]
    fn storage_temperature_units_and_missing_cache() {
        assert_eq!(temperature(None, None), None);
        assert_eq!(temperature(Some(0.0), Some(0)), None);
        assert_eq!(temperature(Some(f64::NAN), None), None);
        assert_eq!(temperature(Some(273.15), None), Some(273150));
        assert_eq!(temperature(None, Some(306)), Some(306000));
    }

    #[test]
    fn storage_warmup_and_refresh_without_sensor_fallback() {
        let mut wrapper = super::super::disk_wrapper::DiskWrapper::default();
        // Empty proxy cache. Neither warmup nor refresh should invent a reading.
        crate::async_runtime().block_on(async {
            for _ in 0..2 {
                assert_eq!(wrapper.get_temperature().await, None);
                assert_eq!(wrapper.get_formatted_bytes().await, None);
            }
        });
    }

    #[test]
    fn storage_root_partition_btrfs_stacked_and_unrelated_mounts() {
        let sys = std::env::temp_dir().join(format!("magpie-root-{}", std::process::id()));
        fs::create_dir(&sys).unwrap();
        for dir in ["dev/block", "class/block", "devices/dm-0/slaves",
                    "devices/sda/sda1", "devices/nvme0n1/nvme0n1p2"] {
            fs::create_dir_all(sys.join(dir)).unwrap();
        }
        let link = |target: &str, name: &str| symlink(sys.join(target), sys.join(name)).unwrap();
        for part in ["devices/sda/sda1", "devices/nvme0n1/nvme0n1p2"] {
            fs::write(sys.join(part).join("partition"), "1").unwrap();
        }
        link("devices/sda/sda1", "dev/block/8:1");
        link("devices/nvme0n1/nvme0n1p2", "class/block/nvme0n1p2");
        link("devices/dm-0", "dev/block/253:0");
        link("devices/sda/sda1", "devices/dm-0/slaves/sda1");
        fs::create_dir(sys.join("block")).unwrap();
        fs::create_dir(sys.join("devices/dm-0/dm")).unwrap();
        fs::write(sys.join("devices/dm-0/dm/name"), "root\n").unwrap();
        link("devices/dm-0", "block/dm-0");
        let mapped = "3 0 0:27 /@ / rw - btrfs /dev/mapper/root rw";
        assert!(roots(mapped, &sys).contains("sda"));
        let direct = "1 0 8:1 / / rw - ext4 /dev/root rw";
        let stacked = "2 0 253:0 / / rw - ext4 /dev/mapper/root rw";
        let btrfs = "3 0 0:27 /@ / rw shared:1 - btrfs /dev/nvme0n1p2 rw";
        assert_eq!(roots(direct, &sys), HashSet::from(["sda".into()]));
        assert!(roots(stacked, &sys).contains("sda"));
        assert_eq!(roots(btrfs, &sys), HashSet::from(["nvme0n1".into()]));
        assert!(roots("4 0 8:1 / /home rw - ext4 /dev/sda1 rw", &sys).is_empty());
        assert!(roots("bad\n5 0 0:42 / / rw - overlay overlay rw", &sys).is_empty());
        fs::remove_dir_all(sys).unwrap();
    }
}
