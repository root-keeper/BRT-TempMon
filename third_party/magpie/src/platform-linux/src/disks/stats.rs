/* src/disks/stats.rs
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

use magpie_platform::disks::{Disk, IoSample};
use std::{fs, path::Path};

pub fn clock(id: libc::clockid_t) -> Option<u64> {
    let mut ts = libc::timespec {
        tv_sec: 0,
        tv_nsec: 0,
    };
    // SAFETY: ts is writable and only used on success.
    if unsafe { libc::clock_gettime(id, &mut ts) } != 0 {
        return None;
    }
    u64::try_from(ts.tv_sec)
        .ok()?
        .checked_mul(1_000_000_000)?
        .checked_add(u64::try_from(ts.tv_nsec).ok()?)
}

pub fn generation(path: &Path) -> Option<u64> {
    fs::read_to_string(path.join("diskseq"))
        .ok()?
        .trim()
        .parse()
        .ok()
        .filter(|v| *v > 0)
}

// Never infer physical identity from a model, serial, or transport.
// A validated whole leaf is still only an OS-visible block device.
pub fn leaf(sys: &Path, path: &Path) -> Option<String> {
    let dev = fs::read_to_string(path.join("dev")).ok()?;
    let (a, b) = dev.trim().split_once(':')?;
    let dev = format!("{}:{}", a.parse::<u32>().ok()?, b.parse::<u32>().ok()?);
    let real = path.canonicalize().ok()?;
    let name = path.file_name()?.to_str()?;
    if real != sys.join("dev/block").join(&dev).canonicalize().ok()?
        || real.starts_with(sys.join("devices/virtual/block"))
        || path.join("partition").try_exists().ok()?
        || fs::read_dir(path.join("slaves")).ok()?.next().is_some()
        || [
            "dm-", "md", "loop", "ram", "zram", "nbd", "rbd", "sr", "drbd", "zd",
        ]
        .iter()
        .any(|p| name.starts_with(p))
        || (name.starts_with("mmcblk") && (name.contains("boot") || name.ends_with("rpmb")))
    {
        return None;
    }
    Some(dev)
}

pub struct Stats {
    fields: [u64; 17],
    mono: u64,
    boot: u64,
}

impl Stats {
    fn parse(text: &str, mono: u64, boot: u64) -> Option<Self> {
        let mut fields = [0u64; 17];
        let mut n = 0;
        for token in text.split_ascii_whitespace() {
            if !token.bytes().all(|b| b.is_ascii_digit()) {
                return None;
            }
            let value = token.parse().ok()?;
            if n < fields.len() {
                fields[n] = value;
            }
            n += 1;
        }
        if !matches!(n, 11 | 15 | 17..) {
            return None;
        }
        fields[2] = fields[2].checked_mul(512)?;
        fields[6] = fields[6].checked_mul(512)?;
        Some(Self { fields, mono, boot })
    }

    pub fn sample(path: &Path, disk: &mut Disk, prev: &mut Option<Self>, mut io: IoSample) {
        io.valid = Some(false);
        io.rates_valid = Some(false);
        let next = (|| {
            let mono = clock(libc::CLOCK_MONOTONIC)?;
            let boot = clock(libc::CLOCK_BOOTTIME)?;
            Self::parse(&fs::read_to_string(path.join("stat")).ok()?, mono, boot)
        })();
        if let Some(new) = next {
            let f = new.fields;
            io.valid = Some(true);
            io.monotonic_ns = Some(new.mono);
            io.boottime_ns = Some(new.boot);
            io.io_ticks_ms = Some(f[9]);
            disk.rx_bytes_total = f[2];
            disk.tx_bytes_total = f[6];
            if let Some(old) = prev.as_ref() {
                let dt = new.mono.saturating_sub(old.mono);
                let db = new.boot.saturating_sub(old.boot);
                if dt > 0
                    && db.abs_diff(dt) <= 250_000_000
                    && [2, 6, 9].iter().all(|&i| f[i] >= old.fields[i])
                {
                    let delta = |i: usize| f[i].saturating_sub(old.fields[i]) as f64;
                    let secs = dt as f64 / 1e9;
                    disk.rx_speed_bytes_ps = (delta(2) / secs).round() as u64;
                    disk.tx_speed_bytes_ps = (delta(6) / secs).round() as u64;
                    disk.busy_percent = (delta(9) / secs / 10.).min(100.) as f32;
                    let ops = delta(0) + delta(4) + delta(11) + delta(15);
                    disk.response_time_ms = if ops > 0. {
                        ((delta(3) + delta(7) + delta(14) + delta(16)) / ops) as f32
                    } else {
                        0.
                    };
                    io.rates_valid = Some(true);
                }
            }
            *prev = Some(new);
        }
        disk.io_sample = Some(io);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::os::unix::fs::symlink;

    #[test]
    fn storage_stat_groups_overflow() {
        for n in 0..=18 {
            let text = "1 ".repeat(n);
            assert_eq!(
                Stats::parse(&text, 1, 1).is_some(),
                matches!(n, 11 | 15 | 17 | 18)
            );
        }
        for bad in ["-1", "x", "18446744073709551616", "36028797018963968"] {
            assert!(Stats::parse(&format!("1 1 {bad} 0 0 0 0 0 0 0 0"), 1, 1).is_none());
        }
    }

    #[test]
    fn storage_generation_topology_and_failed_read() {
        let sys = std::env::temp_dir().join(format!("magpie-io-{}", std::process::id()));
        fs::create_dir(&sys).unwrap();
        fs::create_dir_all(sys.join("dev/block")).unwrap();
        fs::create_dir(sys.join("block")).unwrap();
        for name in [
            "sda",
            "nvme0n1",
            "nvme0n2",
            "mmcblk1",
            "mmcblk1boot0",
            "dm-0",
            "md1",
            "sr0",
            "vda",
        ] {
            let dir = sys.join("block").join(name);
            fs::create_dir_all(dir.join("slaves")).unwrap();
            fs::create_dir_all(dir.join("holders/md0")).unwrap();
            fs::write(dir.join("dev"), "8:0").unwrap();
            let link = sys.join("dev/block/8:0");
            symlink(&dir, &link).unwrap();
            assert_eq!(
                leaf(&sys, &dir).is_some(),
                matches!(name, "sda" | "nvme0n1" | "nvme0n2" | "mmcblk1" | "vda")
            );
            fs::write(dir.join("slaves/sdb"), "").unwrap();
            assert!(leaf(&sys, &dir).is_none());
            fs::remove_file(dir.join("slaves/sdb")).unwrap();
            fs::write(dir.join("partition"), "1").unwrap();
            assert!(leaf(&sys, &dir).is_none());
            fs::remove_file(link).unwrap();
        }
        let dir = sys.join("block/sda");
        let mut disk = Disk::default();
        let mut prev = None;
        fs::write(dir.join("diskseq"), "123").unwrap();
        let before = generation(&dir);
        fs::write(dir.join("stat"), "0 0 8 0 0 0 0 0 0 45 0").unwrap();
        Stats::sample(&dir, &mut disk, &mut prev, IoSample::default());
        assert_eq!(disk.rx_bytes_total, 4096);
        assert_eq!(disk.io_sample.as_ref().unwrap().io_ticks_ms, Some(45));
        fs::remove_file(dir.join("stat")).unwrap();
        Stats::sample(&dir, &mut disk, &mut prev, IoSample::default());
        assert_eq!(disk.io_sample.unwrap().valid, Some(false));
        assert_eq!(prev.unwrap().fields[2], 4096);
        fs::write(dir.join("diskseq"), "124").unwrap();
        assert_ne!(before, generation(&dir));
        fs::remove_dir_all(sys).unwrap();
    }
}
