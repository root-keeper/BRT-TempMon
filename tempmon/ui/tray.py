"""System tray icon rendering (3 gradient status circles C/G/R) and tooltip/menu."""

from __future__ import annotations

from tempmon.i18n import tr
from tempmon.models import GpuSnapshot, SystemSnapshot, fmt_bytes, fmt_freq_mhz, fmt_pct, fmt_temp, fmt_watts
from tempmon.qt_compat import QtCore, QtGui


def gradient_color(value: float | None, green_at: float, red_at: float) -> QtGui.QColor:
    """Smooth green -> yellow -> red gradient matching original TempMon."""
    if value is None:
        return QtGui.QColor(95, 98, 112)

    t = (value - green_at) / max(1e-6, (red_at - green_at))
    t = max(0.0, min(1.0, t))

    if t < 0.5:
        u = t * 2.0
        r = int(40 + u * (230 - 40))
        g = int(200 + u * (210 - 200))
        b = int(60 + u * (40 - 60))
    else:
        u = (t - 0.5) * 2.0
        r = int(230 + u * (220 - 230))
        g = int(210 - u * (210 - 30))
        b = int(40 + u * (30 - 40))
    return QtGui.QColor(r, g, b)


def make_tray_icon(
    cpu_temp: float | None,
    gpu_temp: float | None,
    ram_pct: float | None,
    scale: float = 2.0,
    offline: bool = False,
) -> QtGui.QIcon:
    logical = 64
    px_size = int(logical * scale)
    pix = QtGui.QPixmap(px_size, px_size)
    pix.setDevicePixelRatio(scale)
    pix.fill(QtCore.Qt.GlobalColor.transparent)

    p = QtGui.QPainter(pix)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing, True)

    p.setPen(QtCore.Qt.PenStyle.NoPen)
    p.setBrush(QtGui.QColor(15, 15, 22, 210))
    p.drawRoundedRect(QtCore.QRectF(0, 0, logical, logical), 12, 12)

    if offline:
        # Keep the warning legible at panel size, even without the tooltip.
        p.setBrush(QtGui.QColor(255, 190, 60))
        p.drawRoundedRect(QtCore.QRectF(26, 8, 12, 31), 5, 5)
        p.drawEllipse(QtCore.QRectF(26, 45, 12, 12))
        p.end()
        return QtGui.QIcon(pix)

    circles = [
        (16.0, 18.0, gradient_color(cpu_temp, 40.0, 80.0), "C"),
        (48.0, 18.0, gradient_color(gpu_temp, 40.0, 80.0), "G"),
        (32.0, 46.0, gradient_color(ram_pct, 20.0, 80.0), "R"),
    ]
    r = 11.0
    font = QtGui.QFont("Noto Sans", 9, QtGui.QFont.Weight.Bold)
    p.setFont(font)

    for cx, cy, col, label in circles:
        glow = QtGui.QColor(col.red(), col.green(), col.blue(), 75)
        p.setBrush(glow)
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.drawEllipse(QtCore.QRectF(cx - r - 2.2, cy - r - 2.2, (r + 2.2) * 2, (r + 2.2) * 2))

        p.setBrush(col)
        p.drawEllipse(QtCore.QRectF(cx - r, cy - r, r * 2, r * 2))

        p.setBrush(QtGui.QColor(255, 255, 255, 125))
        p.drawEllipse(QtCore.QRectF(cx - r + 2.5, cy - r + 2.0, 4.5, 4.5))

        p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 240)))
        p.drawText(QtCore.QRectF(cx - r, cy - r, r * 2, r * 2), QtCore.Qt.AlignmentFlag.AlignCenter, label)

    p.end()
    return QtGui.QIcon(pix)


def tray_gpu(snap: SystemSnapshot) -> GpuSnapshot | None:
    # Keep other metrics when no sensor reports a temperature. Break ties by ID.
    return max(
        snap.gpus,
        key=lambda g: (g.temp_c if g.temp_c is not None else -float("inf"), g.gpu_id),
        default=None,
    )


def gpu_label(gpu: GpuSnapshot) -> str:
    name = gpu.name.strip()
    if name in ("", "Unknown GPU", f"GPU {gpu.gpu_id}"):
        return gpu.gpu_id
    return f"{name} ({gpu.gpu_id})"


def format_tray_lines(snap: SystemSnapshot, gpu: GpuSnapshot | None = None) -> tuple[str, str, str, str]:
    cpu = snap.cpu
    cpu_line = " | ".join(
        [
            fmt_temp(cpu.temp_c),
            fmt_pct(cpu.total_usage_pct),
            fmt_freq_mhz(cpu.freq_mhz, as_ghz=True),
            fmt_watts(cpu.power_w),
        ]
    )

    g = gpu if gpu is not None else tray_gpu(snap)
    if g is not None:
        vram_part = (
            f"VRAM {fmt_bytes(g.vram_used_bytes, 1)}/{fmt_bytes(g.vram_total_bytes, 1)}"
            if g.vram_total_bytes
            else tr("VRAM N/A")
        )
        gpu_line = " | ".join(
            [
                f"{gpu_label(g)}: {fmt_temp(g.temp_c)}",
                fmt_pct(g.utilization_pct),
                vram_part,
                fmt_watts(g.power_card_w),
            ]
        )
    else:
        gpu_line = tr("N/A")

    mem = snap.memory
    if mem.total_bytes and mem.used_bytes is not None:
        ram_line = (
            f"{fmt_bytes(mem.used_bytes, 2)} / {fmt_bytes(mem.total_bytes, 2)} "
            f"({fmt_pct(mem.used_pct)})"
        )
    else:
        ram_line = tr("N/A")

    if snap.disks:
        temp_disks = [d for d in snap.disks if d.temp_c is not None]
        if temp_disks:
            hottest = max(temp_disks, key=lambda d: d.temp_c or -999.0)
            disk_line = f"{hottest.disk_id}: {fmt_temp(hottest.temp_c)}"
        else:
            disk_line = tr("{0}: N/A", snap.disks[0].disk_id)
    else:
        disk_line = tr("N/A")

    return cpu_line, gpu_line, ram_line, disk_line
