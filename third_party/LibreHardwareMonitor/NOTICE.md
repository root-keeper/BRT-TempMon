# LibreHardwareMonitor Notice

The Windows implementation of BRT™ TempMon uses and redistributes
LibreHardwareMonitorLib.dll **0.9.6.0** (MPL-2.0).

## LibreHardwareMonitor

- **Upstream:** <https://github.com/LibreHardwareMonitor/LibreHardwareMonitor>
- **Pinned upstream revision:** commit `3d331e3370efb858411f19511373eff65a218701`
  (2026-02-14; version 0.9.6) — the commit is also recorded in the DLL
  `ProductVersion` metadata.
- **Bundled file:** `LibreHardwareMonitorLib.dll` (target framework `net472`;
  repository root and `windows-portable/` are identical).
- **License:** Mozilla Public License 2.0 (MPL-2.0).
- **Full MPL text:** [LICENSE](LICENSE) in this directory.
- **Corresponding source code:**
  <https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/archive/3d331e3370efb858411f19511373eff65a218701.tar.gz>
  (commit page:
  <https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/commit/3d331e3370efb858411f19511373eff65a218701>).
  The bundled DLL is unmodified.
- **Rebuild conditions (upstream CI toolchain):** Windows runner with .NET SDK
  `10.0.x`, NuGet restore, and MSBuild; for the bundled `net472` target run
  `dotnet restore LibreHardwareMonitorLib/LibreHardwareMonitorLib.csproj` followed
  by `dotnet build LibreHardwareMonitorLib/LibreHardwareMonitorLib.csproj -c Release --no-restore -p:Platform=x64 -f net472`
  (a Windows .NET Framework 4.7.2 targeting pack is required). The PawnIO module
  `.bin` files listed in the project file are compiled into the DLL as
  `EmbeddedResource` entries; see the PawnIO section below to rebuild/replace
  them.

## Embedded third-party components (notices preserved)

- [THIRD-PARTY-NOTICES.txt](THIRD-PARTY-NOTICES.txt) is taken from the same
  pinned LibreHardwareMonitor commit and contains the notices and full license
  texts for Aga.Controls (BSD) and PawnIO.Modules (LGPL-2.1-or-later).
- Aga.Controls.dll is also bundled separately in `windows-portable/`; see
  [../windows/NOTICE.md](../windows/NOTICE.md).

### PawnIO.Modules

- **Upstream:** <https://github.com/namazso/PawnIO.Modules>
- **Exact upstream revision:** release tag `0.2.2`, commit
  `e12a858d952461ee2e919897cacbff7f905fe370`. LibreHardwareMonitor integrated
  these modules in commit `4b3ed8bb4623128927480aaa8cdf0d9e09ebc999`
  ("Update PawnIO modules to 2.2", 2026-01-20, included in the pinned LHM commit).
- **License:** GNU Lesser General Public License v2.1 or later
  (`LGPL-2.1-or-later`); the `.p` source headers carry
  `SPDX-License-Identifier: LGPL-2.1-or-later`, while the `include/*.inc` files
  carry `0BSD`. The LGPL-2.1 text is in
  [../windows/licenses/LGPL-2.1.txt](../windows/licenses/LGPL-2.1.txt) and in
  [THIRD-PARTY-NOTICES.txt](THIRD-PARTY-NOTICES.txt); upstream `COPYING` is the
  same LGPL-2.1 text.
- **Embedded files:** the 12 module resources in
  `LibreHardwareMonitorLib/Resources/PawnIo/` (`AMDFamily0F.bin`,
  `AMDFamily10.bin`, `AMDFamily17.bin`, `IntelMSR.bin`, `IsaBridgeEC.bin`,
  `LpcACPIEC.bin`, `LpcCrOSEC.bin`, `LpcIO.bin`, `RyzenSMU.bin`, `SmbusI801.bin`,
  `SmbusNCT6793.bin`, `SmbusPIIX4.bin`) are byte-identical to the files in the
  PawnIO.Modules `0.2.2` release archive.
- **Corresponding source:**
  <https://github.com/namazso/PawnIO.Modules/archive/refs/tags/0.2.2.tar.gz>
  (commit `e12a858d952461ee2e919897cacbff7f905fe370`).
- **Upstream release archive used by LHM:**
  <https://github.com/namazso/PawnIO.Modules/releases/download/0.2.2/release_0_2_2.zip>
  (SHA-256 `b9e05e52c07fd76b7f9db3da0f542b710d55511dc995d4f4ca08e9179b4c4032`).
- **Rebuild conditions (upstream CI):** the tag `0.2.2` source archive includes
  the Pawn compiler RPM `_pawn/pawn-4.1.7152-1.el9.x86_64.rpm` (source RPM also
  present) and upstream CI runs in an Oracle Linux 9 container with:
  `for f in ./*.p; do [ -f "$f" ] && pawncc "$f" '-iinclude' '-C64' '-;+' '-(+' '-p'; done`.
  This produces `*.amx` files; upstream publishes the signed `.bin` builds in
  its releases, and those `0.2.2` `.bin` files are the ones embedded in the
  bundled DLL. To rebuild the DLL with modified/replacement modules, place the
  files under `LibreHardwareMonitorLib/Resources/PawnIo/` (or update the
  `EmbeddedResource` list in `LibreHardwareMonitorLib.csproj`) and run the LHM
  build command above.

LibreHardwareMonitor is not used by the Linux implementation, which uses
Magpie instead. The licenses of the other Windows assemblies bundled alongside
it are documented in [../windows/NOTICE.md](../windows/NOTICE.md).
