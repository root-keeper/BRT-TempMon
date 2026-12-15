# Windows implementation and LibreHardwareMonitor

The Linux Magpie/Qt6 implementation is the primary BRT™ TempMon implementation.
The Windows version in this repository is **experimental** and is preserved
alongside it in the original project layout.

## Provenance

- Windows sources: original TempMon Windows version (classic and portable
  implementations).
- The portable implementation is in `windows-portable/`; its source, PyInstaller
  spec, setup scripts and runtime .NET assemblies are preserved.
- Built Windows executables, PyInstaller build output and installers are not
  stored in the repository (`windows-portable/build/` and `windows-portable/dist/`
  are ignored by Git).
- The original Windows launcher paths were made relative and the personal
  workstation identifiers found in the original sensor snapshot were removed
  before publication. See `bat.bat` and `windows-portable/setup.ps1`.

## LibreHardwareMonitor

- **Upstream:** LibreHardwareMonitor, <https://github.com/LibreHardwareMonitor/LibreHardwareMonitor>
- **Bundled library version:** `LibreHardwareMonitorLib.dll` **0.9.6.0** (`FileVersion`/`ProductVersion` metadata).
- **License:** Mozilla Public License 2.0 (MPL-2.0). The full license text is
  included at [third_party/LibreHardwareMonitor/LICENSE](third_party/LibreHardwareMonitor/LICENSE)
  and the attribution/source notice is at
  [third_party/LibreHardwareMonitor/NOTICE.md](third_party/LibreHardwareMonitor/NOTICE.md).
- **Third-party notices inside LHM:** Aga.Controls (BSD) and embedded
  PawnIO.Modules (LGPL-2.1-or-later) notices are preserved in
  [third_party/LibreHardwareMonitor/THIRD-PARTY-NOTICES.txt](third_party/LibreHardwareMonitor/THIRD-PARTY-NOTICES.txt).
- **Embedded PawnIO.Modules source:** the 12 module resources match release
  `0.2.2` (commit `e12a858d952461ee2e919897cacbff7f905fe370`); exact source
  archives, checksums and rebuild commands are recorded in
  [third_party/LibreHardwareMonitor/NOTICE.md](third_party/LibreHardwareMonitor/NOTICE.md).
- **Classic `tray_monitor.pyw`:** reads LibreHardwareMonitor JSON from
  `http://localhost:8085/data.json`; the LHM Remote Web Server must be enabled on
  port 8085.
- **Portable `windows-portable/tray_monitor_portable.pyw`:** loads
  `LibreHardwareMonitorLib.dll` through pythonnet (`clr`) and opens a
  `LibreHardwareMonitor.Hardware.Computer` instance directly.
- The original personal `lhm.json` sensor dump (which contained a machine name,
  hardware inventory and network identifiers) was removed before publication; it
  was not loaded by the Linux implementation or by the Windows scripts.

## Included files

- Root Windows files: `tray_monitor.pyw`, `bat.bat`, `LibreHardwareMonitorLib.dll`.
- Portable implementation: `windows-portable/tray_monitor_portable.pyw`, PyInstaller
  spec, setup scripts and the bundled runtime DLLs (including LHM, HidSharp,
  RAMSPDToolkit-NDD, DiskInfoToolkit, OxyPlot, Aga.Controls, BlackSharp.Core,
  Microsoft and .NET runtime assemblies).
- The `LibreHardwareMonitorLib.dll` copies in the repository root and
  `windows-portable/` are identical.

## Licenses and restoring Windows dependencies

All bundled Windows assemblies have confirmed upstream licenses. The full list,
versions, upstream links and license texts are in
[third_party/windows/NOTICE.md](third_party/windows/NOTICE.md). The confirmed
licenses are MPL-2.0 (LHM, BlackSharp.Core, DiskInfoToolkit,
RAMSPDToolkit-NDD), BSD (Aga.Controls), Apache-2.0 (HidSharp), MIT (OxyPlot,
TaskScheduler and the Microsoft/.NET runtime assemblies), plus LGPL-2.1-or-later for
PawnIO.Modules embedded in LHM. No DLL had to be excluded.

If the binary DLL bundle needs to be restored, follow the exact package/version
table in [third_party/windows/NOTICE.md](third_party/windows/NOTICE.md): restore
the listed NuGet packages from nuget.org (for example `HidSharp` 2.6.4,
`DiskInfoToolkit` 1.1.2, `RAMSPDToolkit-NDD` 1.4.2, `BlackSharp.Core` 1.0.7,
`TaskScheduler` 2.12.2, `OxyPlot.WindowsForms` 2.2.0, `LibreHardwareMonitorLib`
0.9.6 and the listed Microsoft/System packages), and obtain `Aga.Controls.dll`
from LibreHardwareMonitor commit `3d331e3370efb858411f19511373eff65a218701`. Place
the resulting DLLs next to `windows-portable/tray_monitor_portable.pyw`.

## Status

Both Windows implementations are preserved for reference and future work. The
Windows backend was not executed or built as part of the Linux test run, so the
Windows implementation remains experimental. License notices for the bundled
Windows dependencies are complete and documented above.
