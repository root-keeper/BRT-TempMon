# BRT™ TempMon 2.0.1 for Linux

Switch between English and Russian without restarting TempMon. This release
also fixes disappearing SMART controls, handles missing sensor readings more
reliably and improves shutdown and autostart on Debian.

## Choose your download

Check the codename in `/etc/os-release` and confirm that
`dpkg --print-architecture` prints `amd64`. Download **one** package and
`SHA256SUMS` from this release.

| System | File |
| --- | --- |
| Debian 13 (Trixie) | `tempmon_2.0.1_amd64_debian13.deb` |
| Debian 14 (Forky) | `tempmon_2.0.1_amd64_debian14.deb` |

Both packages install `tempmon` version `2.0.1-1`. Each includes a Magpie
backend compiled on the corresponding Debian release. The experimental
Windows version remains at 2.0.0 and was neither changed nor tested.

## Install or upgrade

Quit any running TempMon instance from the tray. In the download directory,
run the block for your system. Installation proceeds only if verification succeeds.

**Debian 13**

```bash
grep -F '  tempmon_2.0.1_amd64_debian13.deb' SHA256SUMS | sha256sum -c - &&
    sudo apt install ./tempmon_2.0.1_amd64_debian13.deb
```

**Debian 14**

```bash
grep -F '  tempmon_2.0.1_amd64_debian14.deb' SHA256SUMS | sha256sum -c - &&
    sudo apt install ./tempmon_2.0.1_amd64_debian14.deb
```

Launch **BRT™ TempMon** from the application menu or run `tempmon` as a
regular user. Upgrading from 2.0.0 preserves your settings. If autostart
was broken in the previous Debian package, disable it in Settings, click
**OK**, then enable it again to recreate the entry.

## What changed

- **Language selection.** Open **Settings → Language** or **Настройки → Язык**.
  Choose **System default**, **English** or **Русский**, then click **OK**.
  The selection takes effect immediately and persists across launches.
  System default selects Russian for Russian locales and English otherwise.
- **Storage.** Disk details and the SMART button stay visible across updates.
  The dialog identifies the last SMART self-test and shows interpreted ATA
  values with their units when known.
- **Sensor reliability.** Non-finite samples are excluded from graphs and
  alerts. Missing readings show as `N/A` or `н/д` until valid data returns.
  Temporary Intel Xe sensor read failures no longer interrupt monitoring.
- **Shutdown and integration.** TempMon closes failed IPC connections and
  waits for its private backend to stop. Closing the window exits the app
  when minimizing to the tray is disabled. Debian autostart uses the installed
  launcher. The source uninstaller leaves other running processes alone.
- **Debian compatibility.** The Linux client supports both NNG 1 and NNG 2.

## Testing and limitations

Both amd64 packages passed clean installation, upgrade from 2.0.0-1,
startup and removal tests in separate Debian containers using Qt offscreen.
All 11 regression tests passed with PyQt6 on both targets and with PySide6
on Trixie. A separate KDE Plasma Wayland check on one Forky system covered
live language and theme changes, tray controls, NVMe SMART and shutdown.

- ATA SMART and additional GPU configurations were tested with synthetic
  data. Sensor and SMART availability depend on drivers, permissions and
  device support. On multi-GPU systems the tray and temperature alerts use
  the first GPU.
- SMART details are requested on demand. TempMon starts no self-tests.
  Background temperature reads can affect sleep timers on some drives.
- A new desktop login and actual notification delivery were not tested.
  The published comparative benchmarks are for **2.0.0** only.

Developed by ByReT (FqU) · GPL-3.0-or-later
