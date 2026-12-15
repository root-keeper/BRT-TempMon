# Third-Party Notices — Windows Bundled Assemblies

This directory documents the licenses and provenance of the third-party .NET
assemblies bundled in `windows-portable/` (and the LibreHardwareMonitor DLL in the
repository root). All bundled binaries were checked against their upstream
package metadata or repository licenses. No bundled Windows DLL had to be removed.

## License texts

| File | Applies to |
| :--- | :--- |
| [licenses/MPL-2.0.txt](licenses/MPL-2.0.txt) | LibreHardwareMonitor, BlackSharp.Core, DiskInfoToolkit, RAMSPDToolkit-NDD |
| [licenses/Aga.Controls-LICENSE.txt](licenses/Aga.Controls-LICENSE.txt) | Aga.Controls.dll (BSD 2-clause style) |
| [licenses/HidSharp-LICENSE.txt](licenses/HidSharp-LICENSE.txt) | HidSharp.dll (Apache-2.0 plus HIDSharp notice) |
| [licenses/OxyPlot-LICENSE.txt](licenses/OxyPlot-LICENSE.txt) | OxyPlot.dll, OxyPlot.WindowsForms.dll (MIT) |
| [licenses/TaskScheduler-LICENSE.txt](licenses/TaskScheduler-LICENSE.txt) | Microsoft.Win32.TaskScheduler.dll (MIT) |
| [licenses/dotNET-LICENSE.txt](licenses/dotNET-LICENSE.txt) | Microsoft.Bcl.* and System.* assemblies (MIT) |
| [licenses/LGPL-2.1.txt](licenses/LGPL-2.1.txt) | PawnIO.Modules embedded in LibreHardwareMonitorLib (LGPL-2.1-or-later) |
| [../LibreHardwareMonitor/LICENSE](../LibreHardwareMonitor/LICENSE) | LibreHardwareMonitorLib.dll (MPL-2.0) |
| [../LibreHardwareMonitor/THIRD-PARTY-NOTICES.txt](../LibreHardwareMonitor/THIRD-PARTY-NOTICES.txt) | Aga.Controls and embedded PawnIO.Modules (LGPL-2.1-or-later) notices shipped with LibreHardwareMonitor |

## LibreHardwareMonitor and embedded components

- **LibreHardwareMonitorLib.dll 0.9.6.0** — <https://github.com/LibreHardwareMonitor/LibreHardwareMonitor>
  (commit `3d331e3370efb858411f19511373eff65a218701`) — MPL-2.0.
- The library embeds PawnIO.Modules resources under LGPL-2.1-or-later and includes an
  Aga.Controls assembly; both notices are reproduced in
  [../LibreHardwareMonitor/THIRD-PARTY-NOTICES.txt](../LibreHardwareMonitor/THIRD-PARTY-NOTICES.txt).
  PawnIO.Modules source is available at tag `0.2.2` / commit
  `e12a858d952461ee2e919897cacbff7f905fe370`; the 12 embedded module files match
  that release's `.bin` artifacts byte-for-byte. Rebuild details and archive
  checksums are in [../LibreHardwareMonitor/NOTICE.md](../LibreHardwareMonitor/NOTICE.md).
- Copies in the repository root and `windows-portable/` are identical.

## Bundled assemblies

| Assembly | Version | Upstream / source | License |
| :--- | :--- | :--- | :--- |
| Aga.Controls.dll | 1.7.0.0 | TreeViewAdv / Aga.Controls (bundled with LibreHardwareMonitor `3d331e33...`) | BSD 2-clause style |
| BlackSharp.Core.dll | 1.0.7 | <https://github.com/Blacktempel/BlackSharp> | MPL-2.0 |
| DiskInfoToolkit.dll | 1.1.2 | <https://github.com/Blacktempel/DiskInfoToolkit> | MPL-2.0 |
| HidSharp.dll | 2.6.4 | <https://software.seekye.com/hidsharp> (NuGet `HidSharp` 2.6.4) | Apache-2.0 |
| LibreHardwareMonitorLib.dll | 0.9.6.0 | <https://github.com/LibreHardwareMonitor/LibreHardwareMonitor> | MPL-2.0 |
| Microsoft.Bcl.AsyncInterfaces.dll | 10.0.3 | NuGet `Microsoft.Bcl.AsyncInterfaces` 10.0.3 | MIT |
| Microsoft.Bcl.HashCode.dll | 6.0.0 | NuGet `Microsoft.Bcl.HashCode` 6.0.0 | MIT |
| Microsoft.Win32.TaskScheduler.dll | 2.12.2.0 | <https://github.com/dahall/TaskScheduler> (NuGet `TaskScheduler` 2.12.2) | MIT |
| OxyPlot.dll | 2.2.0 | <https://github.com/oxyplot/oxyplot> | MIT |
| OxyPlot.WindowsForms.dll | 2.2.0 | <https://github.com/oxyplot/oxyplot> | MIT |
| RAMSPDToolkit-NDD.dll | 1.4.2 | <https://github.com/Blacktempel/RAMSPDToolkit> | MPL-2.0 |
| System.Buffers.dll | 4.6.1 | NuGet `System.Buffers` 4.6.1 (.NET) | MIT |
| System.CodeDom.dll | 10.0.3 | NuGet `System.CodeDom` 10.0.3 (.NET) | MIT |
| System.Collections.Immutable.dll | 10.0.3 | NuGet `System.Collections.Immutable` 10.0.3 (.NET) | MIT |
| System.Formats.Nrbf.dll | 10.0.3 | NuGet `System.Formats.Nrbf` 10.0.3 (.NET) | MIT |
| System.IO.Pipelines.dll | 10.0.3 | NuGet `System.IO.Pipelines` 10.0.3 (.NET) | MIT |
| System.Memory.dll | 4.6.3 | NuGet `System.Memory` 4.6.3 (.NET) | MIT |
| System.Numerics.Vectors.dll | 4.6.1 | NuGet `System.Numerics.Vectors` 4.6.1 (.NET) | MIT |
| System.Reflection.Metadata.dll | 10.0.3 | NuGet `System.Reflection.Metadata` 10.0.3 (.NET) | MIT |
| System.Resources.Extensions.dll | 10.0.3 | NuGet `System.Resources.Extensions` 10.0.3 (.NET) | MIT |
| System.Runtime.CompilerServices.Unsafe.dll | 6.1.2 | NuGet `System.Runtime.CompilerServices.Unsafe` 6.1.2 (.NET) | MIT |
| System.Security.AccessControl.dll | 6.0.0 | NuGet `System.Security.AccessControl` 6.0.0 (.NET) | MIT |
| System.Security.Principal.Windows.dll | 5.0.0 | NuGet `System.Security.Principal.Windows` 5.0.0 (.NET) | MIT |
| System.Text.Encodings.Web.dll | 10.0.3 | NuGet `System.Text.Encodings.Web` 10.0.3 (.NET) | MIT |
| System.Text.Json.dll | 10.0.3 | NuGet `System.Text.Json` 10.0.3 (.NET) | MIT |
| System.Threading.AccessControl.dll | 10.0.3 | NuGet `System.Threading.AccessControl` 10.0.3 (.NET) | MIT |
| System.Threading.Tasks.Extensions.dll | 4.6.3 | NuGet `System.Threading.Tasks.Extensions` 4.6.3 (.NET) | MIT |

## MPL-2.0 source availability (binaries bundled here)

The following MPL-2.0 binaries are unmodified. Their corresponding source code
is available from the exact upstream commits below; the commit IDs are also
embedded in the DLL `ProductVersion` metadata.

| Assembly | Version | Exact source commit | Source archive |
| :--- | :--- | :--- | :--- |
| LibreHardwareMonitorLib.dll | 0.9.6.0 | `3d331e3370efb858411f19511373eff65a218701` | <https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/archive/3d331e3370efb858411f19511373eff65a218701.tar.gz> |
| BlackSharp.Core.dll | 1.0.7 | `c70b735c6cec123ee8a046ac4a0bc6c606f52cf0` | <https://github.com/Blacktempel/BlackSharp/archive/c70b735c6cec123ee8a046ac4a0bc6c606f52cf0.tar.gz> |
| DiskInfoToolkit.dll | 1.1.2 | `25319eae5781e75bcf141e844ceab2afe94d40ea` | <https://github.com/Blacktempel/DiskInfoToolkit/archive/25319eae5781e75bcf141e844ceab2afe94d40ea.tar.gz> |
| RAMSPDToolkit-NDD.dll | 1.4.2 | `3b47b960e0830fef344624ad5e389675d5f0a1ce` | <https://github.com/Blacktempel/RAMSPDToolkit/archive/3b47b960e0830fef344624ad5e389675d5f0a1ce.tar.gz> |

Rebuild conditions for these .NET libraries: use the .NET SDK `10.0.x` on
Windows (these projects target `net10.0` among other frameworks); restore with
`dotnet restore` and build with `dotnet build <project>.csproj -c Release -f net10.0`.
For DiskInfoToolkit and RAMSPDToolkit, NuGet restores the pinned dependency
versions declared by their project files. For LibreHardwareMonitorLib use the
`net472` build command and target-framework requirement documented in
[../LibreHardwareMonitor/NOTICE.md](../LibreHardwareMonitor/NOTICE.md); it also
documents how to rebuild the embedded PawnIO.Modules resources.

## Restoring dependencies

If the binary bundle is ever removed or needs to be rebuilt, restore the exact
NuGet package versions listed above from nuget.org (for `Microsoft.Win32.TaskScheduler`
the package ID is `TaskScheduler`), and obtain `Aga.Controls.dll` and
`LibreHardwareMonitorLib.dll` from LibreHardwareMonitor commit
`3d331e3370efb858411f19511373eff65a218701` (or its corresponding 0.9.6 release
archive). Place the resulting DLLs next to `tray_monitor_portable.pyw` in
`windows-portable/`.
