/* src/disks/smart_data.rs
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

use tokio::runtime::Handle;
use udisks2::ata::AtaProxy;
use udisks2::nvme::controller::ControllerProxy;
use udisks2::Object;
use zbus::zvariant::{Array, OwnedValue};

use magpie_platform::disks::{
    DiskSmartAtaAttribute, DiskSmartData, DiskSmartDataAta, DiskSmartDataNvme,
    DiskSmartDataVariant, DiskSmartPrettyUnitKind, DiskSmartTestResult,
};

use crate::sync;

use std::path::Path;
use zbus::proxy::CacheProperties;

pub fn guard_generation(
    path: &Path,
    expected: Option<u64>,
    read: impl FnOnce() -> Option<DiskSmartData>,
) -> Option<DiskSmartData> {
    let before = super::stats::generation(path);
    if expected.is_some() && before != expected {
        return None;
    }
    let mut snapshot = read()?;
    if before != super::stats::generation(path) {
        return None;
    }
    snapshot.diskseq = before;
    Some(snapshot)
}

// Read properties from UDisks2 itself. A cached SmartUpdated could hide a
// change between the two reads. This never asks UDisks2 to refresh SMART.
pub fn smart_data(rt: &Handle, drive: &Object) -> Option<DiskSmartData> {
    if let Ok(proxy) = sync!(rt, drive.drive_ata()) {
        let builder = AtaProxy::builder(proxy.inner().connection())
            .path(proxy.inner().path().to_owned())
            .ok()?;
        let ata = sync!(rt, builder.cache_properties(CacheProperties::No).build()).ok()?;
        return ata_smart_data(rt, ata);
    }
    let proxy = sync!(rt, drive.nvme_controller()).ok()?;
    let builder = ControllerProxy::builder(proxy.inner().connection())
        .path(proxy.inner().path().to_owned())
        .ok()?;
    let nvme = sync!(rt, builder.cache_properties(CacheProperties::No).build()).ok()?;
    nvme_smart_data(rt, nvme)
}

fn bounded(value: String, limit: usize, truncated: &mut bool) -> String {
    if value.chars().count() > limit {
        *truncated = true;
        value.chars().take(limit).collect()
    } else {
        value
    }
}

fn finish(
    mut data: DiskSmartData,
    start: Option<u64>,
    end: Option<u64>,
    power: Option<u64>,
    status: Option<String>,
    remaining: Option<i32>,
    mut partial: bool,
    mut truncated: bool,
) -> Option<DiskSmartData> {
    let changed = matches!((start,end),(Some(a),Some(b)) if a!=b);
    let stamp = end.or(start);
    let power = power.filter(|n| *n > 0);
    data.source_changed = start.zip(end).map(|(a, b)| a != b);
    data.updated_valid = Some(!changed && stamp.is_some_and(|n| n > 0));
    data.last_update_time = if changed {
        0
    } else {
        stamp.unwrap_or_default()
    };
    data.powered_on_valid = Some(power.is_some());
    data.powered_on_seconds = power.unwrap_or_default();
    if let Some(code) = status.filter(|v| !v.is_empty()) {
        match DiskSmartTestResult::try_from(code.as_str()) {
            Ok(result) => {
                data.test_result = Some(result as i32);
                if result == DiskSmartTestResult::InProgress {
                    data.test_remaining = remaining
                        .filter(|n| (0..=100).contains(n))
                        .map(|n| n as u32);
                    partial |= data.test_remaining.is_none();
                }
            }
            Err(_) => data.unknown_test_status = Some(bounded(code, 64, &mut truncated)),
        }
    }
    data.truncated = Some(truncated);
    data.cache_empty = Some(stamp == Some(0) && !changed);
    data.partial = Some(
        partial
            || truncated
            || changed
            || start.is_none()
            || end.is_none()
            || data.last_update_time == 0
            || power.is_none()
            || data.test_result.is_none()
            || data.attributes_available != Some(true),
    );
    Some(data)
}

fn ata_smart_data(rt: &Handle, ata: AtaProxy) -> Option<DiskSmartData> {
    let start = sync!(rt, ata.smart_updated()).ok();
    let mut a = DiskSmartDataAta {
        supported: sync!(rt, ata.smart_supported()).ok(),
        enabled: sync!(rt, ata.smart_enabled()).ok(),
        ..Default::default()
    };
    let mut result = DiskSmartData::default();
    let mut truncated = false;
    let mut power = None;
    let mut status = None;
    let mut remaining = None;
    if start != Some(0) && a.supported != Some(false) && a.enabled != Some(false) {
        power = sync!(rt, ata.smart_power_on_seconds()).ok();
        status = sync!(rt, ata.smart_selftest_status()).ok();
        if status.as_deref() == Some("inprogress") {
            remaining = sync!(rt, ata.smart_selftest_percent_remaining()).ok();
        }
        a.failing = sync!(rt, ata.smart_failing()).ok();
        a.bad_sectors = sync!(rt, ata.smart_num_bad_sectors()).ok();
        a.attributes_failing = sync!(rt, ata.smart_num_attributes_failing()).ok();
        a.attributes_failed_in_the_past =
            sync!(rt, ata.smart_num_attributes_failed_in_the_past()).ok();
        if let Ok(rows) = sync!(rt, ata.smart_get_attributes(HashMap::new())) {
            result.attributes_available = Some(true);
            truncated |= rows.len() > 256;
            for row in rows.into_iter().take(256) {
                a.attributes.push(DiskSmartAtaAttribute {
                    id: row.0.into(),
                    name: bounded(row.1, 128, &mut truncated),
                    flags: row.2.into(),
                    value: row.3,
                    worst: row.4,
                    threshold: row.5,
                    pretty: row.6,
                    pretty_unit: if (0..=4).contains(&row.7) {
                        row.7
                    } else {
                        DiskSmartPrettyUnitKind::Unknown as i32
                    },
                });
            }
        }
    }
    let end = sync!(rt, ata.smart_updated()).ok();
    if start.is_none() && end == Some(0) {
        a = DiskSmartDataAta {
            supported: a.supported,
            enabled: a.enabled,
            ..Default::default()
        };
        result.attributes_available = Some(false);
        power = None;
        status = None;
    }
    result.attributes_available.get_or_insert(false);
    if start.is_none()
        && end.is_none()
        && a.supported.is_none()
        && a.enabled.is_none()
        && a.failing.is_none()
        && a.bad_sectors.is_none()
        && a.attributes_failing.is_none()
        && a.attributes_failed_in_the_past.is_none()
        && power.is_none()
        && status.is_none()
        && result.attributes_available == Some(false)
    {
        return None;
    }
    let partial = a.supported.is_none()
        || a.enabled.is_none()
        || a.failing.is_none()
        || a.bad_sectors.is_none_or(|n| n < 0)
        || a.attributes_failing.is_none_or(|n| n < 0)
        || a.attributes_failed_in_the_past.is_none_or(|n| n < 0);
    result.data = Some(DiskSmartDataVariant::Ata(a));
    finish(
        result, start, end, power, status, remaining, partial, truncated,
    )
}

fn nvme_smart_data(rt: &Handle, controller: ControllerProxy) -> Option<DiskSmartData> {
    let start = sync!(rt, controller.smart_updated()).ok();
    if start == Some(0) {
        return None;
    }
    let mut truncated = false;
    let power = sync!(rt, controller.smart_power_on_hours())
        .ok()
        .and_then(|n| n.checked_mul(3600));
    let status = sync!(rt, controller.smart_selftest_status()).ok();
    let remaining = if status.as_deref() == Some("inprogress") {
        sync!(rt, controller.smart_selftest_percent_remaining()).ok()
    } else {
        None
    };
    let mut nv = DiskSmartDataNvme::default();
    nv.composite_kelvin = sync!(rt, controller.smart_temperature())
        .ok()
        .map(u32::from);
    if let Ok(codes) = sync!(rt, controller.smart_critical_warning()) {
        truncated |= codes.len() > 32;
        nv.critical_warning.get_or_insert_default().codes = codes
            .into_iter()
            .take(32)
            .map(|code| bounded(code, 64, &mut truncated))
            .collect();
    }
    let attrs = sync!(rt, controller.smart_get_attributes(HashMap::new())).ok();
    let end = sync!(rt, controller.smart_updated()).ok();
    if (end == Some(0) && start.is_none())
        || (start.is_none()
            && end.is_none()
            && attrs.is_none()
            && power.is_none()
            && status.is_none()
            && nv.critical_warning.is_none()
            && nv.composite_kelvin.is_none())
    {
        return None;
    }
    let mut partial = nv.composite_kelvin.unwrap_or_default() == 0 || nv.critical_warning.is_none();
    let mut result = DiskSmartData {
        attributes_available: Some(attrs.is_some()),
        ..Default::default()
    };
    if let Some(attrs) = attrs {
        partial |= parse_nvme(&attrs, &mut nv, &mut truncated);
    }
    result.data = Some(DiskSmartDataVariant::Nvme(nv));
    finish(
        result, start, end, power, status, remaining, partial, truncated,
    )
}

fn parse_nvme(
    attrs: &HashMap<String, OwnedValue>,
    nv: &mut DiskSmartDataNvme,
    truncated: &mut bool,
) -> bool {
    let mut partial = false;
    macro_rules! field {
        ($name:ident, $key:literal, $ty:ty) => {
            nv.$name = attrs
                .get($key)
                .and_then(|v| <$ty>::try_from(v).ok())
                .map(Into::into);
            partial |= nv.$name.is_none();
        };
    }
    field!(avail_spare, "avail_spare", u8);
    field!(spare_thresh, "spare_thresh", u8);
    field!(percent_used, "percent_used", u8);
    field!(total_data_read, "total_data_read", u64);
    field!(total_data_written, "total_data_written", u64);
    field!(ctrl_busy_minutes, "ctrl_busy_time", u64);
    field!(power_cycles, "power_cycles", u64);
    field!(unsafe_shutdowns, "unsafe_shutdowns", u64);
    field!(media_errors, "media_errors", u64);
    field!(num_err_log_entries, "num_err_log_entries", u64);
    field!(warn_composite_temp_thresh, "wctemp", u16);
    field!(crit_composite_temp_thresh, "cctemp", u16);
    field!(warn_composite_temp_time, "warning_temp_time", u32);
    field!(crit_composite_temp_time, "critical_temp_time", u32);
    if let Some(array) = attrs
        .get("temp_sensors")
        .and_then(|v| <&Array>::try_from(v).ok())
    {
        *truncated |= array.len() > 8;
        nv.sensors_indexed = Some(true);
        for value in array.iter().take(8) {
            match u16::try_from(value) {
                Ok(k) => nv.temp_sensors.push(k.into()),
                Err(_) => {
                    partial = true;
                    nv.temp_sensors.push(0);
                }
            }
        }
    } else {
        partial = true;
    }
    partial
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::{
        fs,
        sync::atomic::{AtomicU64, Ordering},
    };
    use zbus::zvariant::Value;

    #[test]
    fn storage_smart_generation() {
        let path = std::env::temp_dir().join(format!("brt-smart-{}", std::process::id()));
        fs::create_dir(&path).unwrap();
        let file = path.join("diskseq");
        fs::write(&file, "12").unwrap();
        assert!(guard_generation(&path, Some(11), || panic!()).is_none());
        assert!(guard_generation(&path, Some(12), || {
            fs::write(&file, "13").unwrap();
            Some(Default::default())
        })
        .is_none());
        assert_eq!(
            guard_generation(&path, None, || Some(Default::default()))
                .unwrap()
                .diskseq,
            Some(13)
        );
        fs::remove_file(file).unwrap();
        fs::remove_dir(path).unwrap();
    }

    fn attrs() -> HashMap<String, OwnedValue> {
        HashMap::from([
            (
                "temp_sensors".into(),
                OwnedValue::try_from(Value::from(vec![300u16, 0, 320])).unwrap(),
            ),
            ("percent_used".into(), 125u8.into()),
            ("media_errors".into(), 0u64.into()),
            ("total_data_written".into(), ((1u64 << 60) + 1).into()),
        ])
    }

    #[test]
    fn storage_smart_types() {
        let values = attrs();
        let array = <&Array>::try_from(&values["temp_sensors"]).unwrap();
        assert!(u32::try_from(&array[0]).is_err());
        let mut nv = DiskSmartDataNvme::default();
        assert!(parse_nvme(&values, &mut nv, &mut false));
        assert_eq!(nv.temp_sensors, [300, 0, 320]);
        assert_eq!(nv.sensors_indexed, Some(true));
        assert_eq!(nv.total_data_written, Some((1u64 << 60) + 1));
        assert_eq!(nv.media_errors, Some(0));
        assert_eq!(nv.avail_spare, None);
        assert!(DiskSmartTestResult::try_from("interrupted").is_ok());
    }

    struct Nvme(AtomicU64);
    #[zbus::interface(name = "org.freedesktop.UDisks2.NVMe.Controller")]
    impl Nvme {
        #[zbus(property)]
        fn smart_updated(&self) -> u64 {
            self.0.fetch_add(1, Ordering::Relaxed)
        }
        #[zbus(property)]
        fn smart_temperature(&self) -> u16 {
            333
        }
        #[zbus(property)]
        fn smart_critical_warning(&self) -> Vec<String> {
            vec![]
        }
        #[zbus(property)]
        fn smart_selftest_status(&self) -> String {
            "future".into()
        }
        fn smart_get_attributes(
            &self,
            _options: HashMap<String, OwnedValue>,
        ) -> HashMap<String, OwnedValue> {
            attrs()
        }
    }

    struct Ata;
    #[zbus::interface(name = "org.freedesktop.UDisks2.Drive.Ata")]
    impl Ata {
        #[zbus(property)]
        fn smart_updated(&self) -> u64 {
            42
        }
        #[zbus(property)]
        fn smart_failing(&self) -> bool {
            true
        }
        #[zbus(property)]
        fn smart_num_bad_sectors(&self) -> i64 {
            -1
        }
        #[zbus(property)]
        fn smart_selftest_status(&self) -> String {
            "inprogress".into()
        }
        #[zbus(property)]
        fn smart_selftest_percent_remaining(&self) -> i32 {
            0
        }
    }

    #[test]
    #[ignore = "run under dbus-run-session"]
    fn storage_smart_private_bus() {
        let rt = crate::util::async_runtime();
        let server = rt.block_on(async {
            zbus::connection::Builder::session()
                .unwrap()
                .serve_at("/test", Nvme(AtomicU64::new(1)))
                .unwrap()
                .serve_at("/test", Ata)
                .unwrap()
                .build()
                .await
                .unwrap()
        });
        let client = sync!(rt, zbus::Connection::session()).unwrap();
        let dest = server.unique_name().unwrap();
        let proxy = sync!(
            rt,
            ControllerProxy::builder(&client)
                .destination(dest)
                .unwrap()
                .path("/test")
                .unwrap()
                .cache_properties(CacheProperties::No)
                .build()
        )
        .unwrap();
        let data = nvme_smart_data(rt, proxy).unwrap();
        assert_eq!(data.source_changed, Some(true));
        assert_eq!(data.updated_valid, Some(false));
        assert_eq!(data.powered_on_valid, Some(false));
        assert_eq!(data.unknown_test_status.as_deref(), Some("future"));
        let Some(DiskSmartDataVariant::Nvme(nv)) = data.data else {
            panic!()
        };
        assert!(nv.critical_warning.unwrap().codes.is_empty());
        assert_eq!(nv.temp_sensors, [300, 0, 320]);
        assert_eq!(nv.composite_kelvin, Some(333));
        let proxy = sync!(
            rt,
            AtaProxy::builder(&client)
                .destination(dest)
                .unwrap()
                .path("/test")
                .unwrap()
                .cache_properties(CacheProperties::No)
                .build()
        )
        .unwrap();
        let data = ata_smart_data(rt, proxy).unwrap();
        assert_eq!(data.attributes_available, Some(false));
        assert_eq!(data.test_remaining, Some(0));
        assert_eq!(data.partial, Some(true));
        let Some(DiskSmartDataVariant::Ata(a)) = data.data else {
            panic!()
        };
        assert_eq!(a.failing, Some(true));
        assert_eq!(a.bad_sectors, Some(-1));
        assert_eq!(a.enabled, None);
    }
}
