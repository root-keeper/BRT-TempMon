"""
Tray Monitor — три кружка: CPU, GPU, RAM
Плавный градиент зелёный → красный.

CPU/GPU: 40°C зелёный → 80°C красный (шаг 2.5°C)
RAM: 20% зелёный → 80% красный (шаг 10%)

Зависимости:
    pip install psutil pillow pywin32 requests

Для CPU температуры нужен LibreHardwareMonitor с включённым Web Server:
    Options → Remote Web Server (порт 8085)
"""

import os
import time
import threading
import subprocess
import io
import tempfile

import requests
from PIL import Image, ImageDraw, ImageFont
import psutil
import win32api
import win32con
import win32gui

# ── Параметры градиента ────────────────────────────────────────────────────
TEMP_GREEN = 40      # зелёный
TEMP_RED   = 80      # красный

RAM_GREEN  = 20
RAM_RED    = 80

# Критические значения для уведомлений
CPU_CRIT = 85
GPU_CRIT = 85
RAM_CRIT = 90

CHECK_INTERVAL = 2
ALERT_COOLDOWN = 60

CREATE_NO_WINDOW = 0x08000000


# ── Сбор метрик ─────────────────────────────────────────────────────────────

LHM_URL = "http://localhost:8085/data.json"


def fetch_lhm_data():
    """Читает JSON через HTTP API LibreHardwareMonitor."""
    try:
        r = requests.get(LHM_URL, timeout=2)
        if r.status_code == 200:
            return r.json()
    except:
        pass
    return None


def parse_lhm_cpu_gpu(data):
    """Парсит данные о CPU и GPU из JSON LHM."""
    cpu_temps = {}
    gpu_temp = None
    gpu_use = None
    gpu_vram_used = None
    gpu_vram_total = None

    def walk(node, is_cpu=False, is_gpu=False):
        nonlocal gpu_temp, gpu_use, gpu_vram_used, gpu_vram_total

        text = node.get("Text", "")
        img_url = node.get("ImageURL", "").lower()
        val_str = str(node.get("Value", ""))

        next_is_cpu = is_cpu
        next_is_gpu = is_gpu

        # Определяем тип узла оборудования
        if not is_cpu and not is_gpu:
            t_low = text.lower()
            if "cpu.png" in img_url or "intel core" in t_low or "amd ryzen" in t_low:
                next_is_cpu = True
            elif "nvidia" in img_url or "ati" in img_url or "amd" in img_url or "intel" in img_url or "graphics" in t_low or "arc " in t_low or "gpu" in t_low:
                if "core" not in t_low:  # Исключаем совпадение Intel CPU по img_url
                    next_is_gpu = True
                    next_is_cpu = False

        name = text.lower()
        # Сбор температур CPU
        if next_is_cpu and "°c" in val_str:
            if "distance" not in name and "tjmax" not in name:
                try:
                    num = float(val_str.replace("°C", "").replace(",", ".").strip())
                    cpu_temps[name] = num
                except:
                    pass

        # Сбор данных GPU
        if next_is_gpu:
            if "°c" in val_str and "gpu core" in name:
                try:
                    gpu_temp = float(val_str.replace("°C", "").replace(",", ".").strip())
                except:
                    pass
            elif "%" in val_str and "gpu core" in name:
                try:
                    gpu_use = float(val_str.replace("%", "").replace(",", ".").strip())
                except:
                    pass
            elif "mb" in val_str.lower() or "gb" in val_str.lower():
                try:
                    is_gb = "gb" in val_str.lower()
                    num_str = val_str.lower().replace("mb", "").replace("gb", "").replace(",", ".").strip()
                    num = float(num_str)
                    if is_gb:
                        num *= 1024
                    if "memory used" in name:
                        gpu_vram_used = num
                    elif "memory total" in name:
                        gpu_vram_total = num
                except:
                    pass

        for child in node.get("Children", []):
            walk(child, next_is_cpu, next_is_gpu)

    if data:
        walk(data)

    cpu_temp = None
    if cpu_temps:
        # Приоритет выбора температуры CPU, чтобы не брать max (что завышает показатель)
        if "cpu package" in cpu_temps:
            cpu_temp = cpu_temps["cpu package"]
        elif "core average" in cpu_temps:
            cpu_temp = cpu_temps["core average"]
        elif "core (tctl/tdie)" in cpu_temps:
            cpu_temp = cpu_temps["core (tctl/tdie)"]
        else:
            cores = [v for k, v in cpu_temps.items() if "cpu core #" in k]
            if cores:
                cpu_temp = sum(cores) / len(cores)
            else:
                cpu_temp = list(cpu_temps.values())[0]

    return cpu_temp, gpu_temp, gpu_use, gpu_vram_used, gpu_vram_total


def get_cpu_data():
    """Возвращает (use%, freq_mhz)."""
    try:
        use = psutil.cpu_percent(interval=None)
        freq = psutil.cpu_freq()
        freq_mhz = freq.current if freq else None
        return (use, freq_mhz)
    except:
        return (None, None)


def get_ram_data():
    """Возвращает (percent, used_gb, total_gb)."""
    try:
        v = psutil.virtual_memory()
        return (v.percent, v.used / (1024**3), v.total / (1024**3))
    except:
        return (None, None, None)


# ── Градиент цвета ──────────────────────────────────────────────────────────

def gradient_color(value, green_at, red_at):
    """Плавная интерполяция зелёный → жёлтый → красный."""
    if value is None:
        return (90, 90, 90)

    t = (value - green_at) / (red_at - green_at)
    t = max(0.0, min(1.0, t))

    # Двухступенчатая интерполяция через жёлтый
    if t < 0.5:
        u = t * 2
        # (40, 200, 60) → (230, 210, 40)
        r = int(40 + u * (230 - 40))
        g = int(200 + u * (210 - 200))
        b = int(60 + u * (40 - 60))
    else:
        u = (t - 0.5) * 2
        # (230, 210, 40) → (220, 30, 30)
        r = int(230 + u * (220 - 230))
        g = int(210 - u * (210 - 30))
        b = int(40 + u * (30 - 40))
    return (r, g, b)


# ── Иконка ──────────────────────────────────────────────────────────────────

def make_icon(cpu_t, gpu_t, ram_p):
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=10,
                        fill=(15, 15, 15, 180))

    cpu_col = gradient_color(cpu_t, TEMP_GREEN, TEMP_RED)
    gpu_col = gradient_color(gpu_t, TEMP_GREEN, TEMP_RED)
    ram_col = gradient_color(ram_p, RAM_GREEN, RAM_RED)

    r = 11

    positions = [
        (16, 18, cpu_col, "C"),  # CPU верх-лево
        (48, 18, gpu_col, "G"),  # GPU верх-право
        (32, 46, ram_col, "R"),  # RAM низ-центр
    ]

    try:
        font = ImageFont.truetype("arialbd.ttf", 10)
    except:
        font = ImageFont.load_default()

    for cx, cy, color, label in positions:
        # Свечение
        d.ellipse([cx - r - 2, cy - r - 2, cx + r + 2, cy + r + 2],
                  fill=(*color, 70))
        # Круг
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(*color, 255))
        # Блик
        d.ellipse([cx - r + 2, cy - r + 2, cx - r + 6, cy - r + 6],
                  fill=(255, 255, 255, 130))
        # Буква
        bbox = d.textbbox((0, 0), label, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        d.text((cx - tw / 2, cy - th / 2 - 1), label,
               fill=(255, 255, 255, 230), font=font)

    return img


def img_to_hicon(img):
    buf = io.BytesIO()
    img.save(buf, format="ICO", sizes=[(64, 64), (32, 32), (16, 16)])
    tmp = tempfile.mktemp(suffix=".ico")
    with open(tmp, "wb") as f:
        f.write(buf.getvalue())
    hicon = win32gui.LoadImage(
        0, tmp, win32con.IMAGE_ICON, 0, 0,
        win32con.LR_LOADFROMFILE | win32con.LR_DEFAULTSIZE
    )
    try:
        os.unlink(tmp)
    except:
        pass
    return hicon


# ── Tray ────────────────────────────────────────────────────────────────────

WM_TRAY = win32con.WM_USER + 20
ID_QUIT = 1001


class TrayApp:
    def __init__(self):
        self.cpu_temp = None
        self.cpu_use = None
        self.cpu_freq = None
        self.gpu_temp = None
        self.gpu_use = None
        self.gpu_vram_used = None
        self.gpu_vram_total = None
        self.ram_pct = None
        self.ram_used = None
        self.ram_total = None
        self.last_alert = {}
        self.hwnd = None
        self.hicon = None
        self.running = True

    def can_alert(self, key):
        now = time.time()
        if now - self.last_alert.get(key, 0) > ALERT_COOLDOWN:
            self.last_alert[key] = now
            return True
        return False

    def balloon(self, title, msg):
        try:
            win32gui.Shell_NotifyIcon(win32gui.NIM_MODIFY, (
                self.hwnd, 0, win32gui.NIF_INFO,
                WM_TRAY, self.hicon,
                "Balloon", msg, 6000, title, win32gui.NIIF_WARNING
            ))
        except:
            pass

    def check_alerts(self):
        if self.cpu_temp and self.cpu_temp >= CPU_CRIT and self.can_alert("cpu"):
            self.balloon("CPU ПЕРЕГРЕВ", f"CPU: {self.cpu_temp:.0f}°C")
        if self.gpu_temp and self.gpu_temp >= GPU_CRIT and self.can_alert("gpu"):
            self.balloon("GPU ПЕРЕГРЕВ", f"GPU: {self.gpu_temp:.0f}°C")
        if self.ram_pct and self.ram_pct >= RAM_CRIT and self.can_alert("ram"):
            self.balloon("RAM почти заполнена",
                         f"Использовано: {self.ram_pct:.0f}%")

    def build_tooltip(self):
        lines = []

        # CPU
        cpu_parts = []
        if self.cpu_temp is not None:
            cpu_parts.append(f"{self.cpu_temp:.0f}°C")
        if self.cpu_use is not None:
            cpu_parts.append(f"{self.cpu_use:.0f}%")
        if self.cpu_freq is not None:
            cpu_parts.append(f"{self.cpu_freq/1000:.1f} GHz")
        lines.append("CPU: " + (", ".join(cpu_parts) if cpu_parts else "N/A"))

        # GPU
        gpu_parts = []
        if self.gpu_temp is not None:
            gpu_parts.append(f"{self.gpu_temp:.0f}°C")
        if self.gpu_use is not None:
            gpu_parts.append(f"{self.gpu_use:.0f}%")
        if self.gpu_vram_used is not None and self.gpu_vram_total is not None:
            gpu_parts.append(f"VRAM: {self.gpu_vram_used/1024:.1f}/{self.gpu_vram_total/1024:.1f} GB")
        lines.append("GPU: " + (", ".join(gpu_parts) if gpu_parts else "N/A"))

        # RAM
        if self.ram_pct is not None:
            lines.append(f"RAM: {self.ram_used:.1f}/{self.ram_total:.1f} GB ({self.ram_pct:.0f}%)")
        else:
            lines.append("RAM: N/A")

        # Tooltip limit 127 chars (для надёжности)
        tip = "\n".join(lines)
        return tip[:127]

    def update_icon(self):
        new = img_to_hicon(make_icon(self.cpu_temp, self.gpu_temp, self.ram_pct))
        if not new:
            return

        tip = self.build_tooltip()
        try:
            win32gui.Shell_NotifyIcon(win32gui.NIM_MODIFY, (
                self.hwnd, 0,
                win32gui.NIF_ICON | win32gui.NIF_TIP,
                WM_TRAY, new, tip
            ))
        except:
            pass

        old = self.hicon
        self.hicon = new
        if old:
            try:
                win32gui.DestroyIcon(old)
            except:
                pass

    def update_loop(self):
        # psutil.cpu_percent с interval=None требует прогрева
        psutil.cpu_percent(interval=None)
        time.sleep(0.5)

        while self.running:
            try:
                lhm_data = fetch_lhm_data()
                c_temp, g_temp, g_use, g_vram_u, g_vram_t = parse_lhm_cpu_gpu(lhm_data)

                self.cpu_temp = c_temp
                self.gpu_temp = g_temp
                self.gpu_use = g_use
                self.gpu_vram_used = g_vram_u
                self.gpu_vram_total = g_vram_t

                self.cpu_use, self.cpu_freq = get_cpu_data()
                self.ram_pct, self.ram_used, self.ram_total = get_ram_data()

                self.check_alerts()
                self.update_icon()
            except Exception:
                pass
            time.sleep(CHECK_INTERVAL)

    def show_menu(self):
        menu = win32gui.CreatePopupMenu()

        # CPU блок
        cpu_line = f"CPU: {self.cpu_temp:.0f}°C" if self.cpu_temp else "CPU: N/A"
        if self.cpu_use is not None:
            cpu_line += f"  |  {self.cpu_use:.0f}%"
        if self.cpu_freq is not None:
            cpu_line += f"  |  {self.cpu_freq/1000:.2f} GHz"
        win32gui.AppendMenu(menu, win32con.MF_STRING | win32con.MF_GRAYED, 0, cpu_line)

        # GPU блок
        gpu_line = f"GPU: {self.gpu_temp:.0f}°C" if self.gpu_temp else "GPU: N/A"
        if self.gpu_use is not None:
            gpu_line += f"  |  {self.gpu_use:.0f}%"
        win32gui.AppendMenu(menu, win32con.MF_STRING | win32con.MF_GRAYED, 0, gpu_line)
        if self.gpu_vram_used is not None and self.gpu_vram_total is not None:
            vram_line = f"VRAM: {self.gpu_vram_used/1024:.2f}/{self.gpu_vram_total/1024:.2f} GB"
            win32gui.AppendMenu(menu, win32con.MF_STRING | win32con.MF_GRAYED, 0, vram_line)

        # RAM блок
        if self.ram_pct is not None:
            ram_line = f"RAM: {self.ram_used:.2f}/{self.ram_total:.2f} GB ({self.ram_pct:.0f}%)"
        else:
            ram_line = "RAM: N/A"
        win32gui.AppendMenu(menu, win32con.MF_STRING | win32con.MF_GRAYED, 0, ram_line)

        win32gui.AppendMenu(menu, win32con.MF_SEPARATOR, 0, "")
        win32gui.AppendMenu(menu, win32con.MF_STRING, ID_QUIT, "Выход")

        pos = win32gui.GetCursorPos()
        win32gui.SetForegroundWindow(self.hwnd)
        win32gui.TrackPopupMenu(menu, win32con.TPM_LEFTALIGN,
                                pos[0], pos[1], 0, self.hwnd, None)
        win32gui.DestroyMenu(menu)

    def wnd_proc(self, hwnd, msg, wparam, lparam):
        if msg == WM_TRAY:
            if lparam == win32con.WM_RBUTTONUP:
                self.show_menu()
        elif msg == win32con.WM_COMMAND:
            cmd = wparam & 0xFFFF
            if cmd == ID_QUIT:
                self.running = False
                try:
                    win32gui.Shell_NotifyIcon(win32gui.NIM_DELETE,
                                              (self.hwnd, 0))
                except:
                    pass
                win32gui.PostQuitMessage(0)
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

    def run(self):
        hinst = win32api.GetModuleHandle(None)
        clsname = "TrayMonitor3v2"

        wc = win32gui.WNDCLASS()
        wc.hInstance = hinst
        wc.lpszClassName = clsname
        wc.lpfnWndProc = self.wnd_proc

        atom = win32gui.RegisterClass(wc)
        self.hwnd = win32gui.CreateWindow(
            atom, "TrayMonitor", 0, 0, 0, 0, 0, 0, 0, hinst, None
        )
        self.hicon = win32gui.LoadIcon(0, win32con.IDI_APPLICATION)

        win32gui.Shell_NotifyIcon(win32gui.NIM_ADD, (
            self.hwnd, 0,
            win32gui.NIF_ICON | win32gui.NIF_MESSAGE | win32gui.NIF_TIP,
            WM_TRAY, self.hicon, "Загрузка..."
        ))

        threading.Thread(target=self.update_loop, daemon=True).start()
        win32gui.PumpMessages()


if __name__ == "__main__":
    try:
        TrayApp().run()
    except Exception:
        import traceback
        traceback.print_exc()
