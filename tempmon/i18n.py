"""Linux UI messages. English source strings double as catalog keys."""

from __future__ import annotations

_language = "en"


def set_language(choice: str, system_locale: str) -> None:
    global _language
    locale = system_locale if choice == "system" else choice
    _language = "ru" if locale.lower().replace("-", "_").split("_")[0] == "ru" else "en"


def tr(message: str, *args: object) -> str:
    template = _RU[message] if _language == "ru" else message
    return template.format(*args) if args else template


_RU = {
    ".": ",",
    "B KiB MiB GiB TiB PiB EiB": "Б КиБ МиБ ГиБ ТиБ ПиБ ЭиБ",
    "/s": "/с",
    "Statistics": "Статистика",
    "Reset": "Сбросить",
    "Waiting for a new sample": "Ожидание новой пробы",
    "No validated block statistics": "Нет подтверждённых данных блочного устройства",
    "Session": "За сессию",
    "Kernel totals": "Счётчики ядра",
    "Min": "Мин.",
    "Average": "Средняя",
    "Max": "Макс.",
    "Read": "Чтение",
    "Write": "Запись",
    "Block device since registration or reset. Excludes SMART and NAND statistics.": "С регистрации или сброса блочного устройства. Данные SMART и NAND сюда не входят.",
    "Busy (avg / max) {0} / {1}": "Занятость (сред. / макс.) {0} / {1}",
    "Observed {0} · Gaps {1}": "Наблюдение {0} · Разрывов {1}",
    "Coverage (rates / busy) {0} / {1}": "Покрытие (скорости / занятость) {0} / {1}",
    "Averages exclude gaps. Session bytes may include them.": "Средние исключают разрывы. Объём за сессию может включать их.",
    "Busy capped at 100% in {0} intervals": "Занятость ограничена до 100% в {0} интервалах",
    "New session after counter reset": "Новая сессия после сброса счётчиков",
    "New device generation": "Новое поколение устройства",
    "Stale data": "Данные устарели",
    "Reset session statistics for {0}? Kernel counters will be kept.": "Сбросить статистику сессии для {0}? Счётчики ядра сохранятся.",
    "Hide": "Скрыть",
    "Details": "Подробнее",
    "Loading...": "Загрузка...",
    "Core temps: ": "Темп. ядер: ",
    "Core temps: N/A": "Темп. ядер: н/д",
    "Threads: ": "Потоки: ",
    "Threads: N/A": "Потоки: н/д",
    "N/A": "н/д",
    "Voltage: {0}  |  Throttling: {1}  |  Governor: {2} ({3})": "Напряжение: {0}  |  Троттлинг: {1}  |  Профиль: {2} ({3})",
    "VRAM: N/A": "VRAM: н/д",
    "   |   GTT: N/A": "   |   GTT: н/д",
    "Engines: Render/3D {0} · Compute {1} · Video {2} · Copy {3}": "Движки: Рендер/3D {0} · Вычисления {1} · Видео {2} · Копирование {3}",
    " (PWM N/A)": " (PWM н/д)",
    "Temp: GPU {0} · VRAM {1} (ch max {2}) · MCtrl {3} · PCIe {4}\nPower: Board {5} (limit {6}) · Chip {7} · Voltage {8} · Fan {9}": "Темп.: GPU {0} · VRAM {1} (макс. по каналам {2}) · MCtrl {3} · PCIe {4}\nПитание: Карта {5} (лимит {6}) · Чип {7} · Напр. {8} · Вент. {9}",
    "Clocks: GT0 {0} · GT1(Media) {1} · Mem {2}\nPCIe: {3} (max {4}) · Throttling: {5}": "Частоты: GT0 {0} · GT1(медиа) {1} · Память {2}\nPCIe: {3} (макс {4}) · Троттлинг: {5}",
    "Top 5 GPU processes:": "Процессы GPU (топ-5):",
    "GPU processes: no active clients": "Процессы GPU: нет активных клиентов",
    "Memory and swap / ZRAM": "Оперативная память и Swap / ZRAM",
    "RAM: {0} / {1} ({2})  ·  Available: {3}": "RAM: {0} / {1} ({2})  ·  Доступно: {3}",
    "RAM: N/A": "RAM: н/д",
    "Disabled / N/A": "Отключён / н/д",
    "ZRAM: compressed {0} from {1} ({2:.2f}x), RAM used: {3} (included in RAM usage)": "ZRAM: сжато {0} из {1} ({2:.2f}x), занято в RAM: {3} (уже учтено в использованной RAM)",
    "ZRAM: N/A / unused": "ZRAM: н/д / не используется",
    "Swap: {0}  |  Cache: {1}  |  Buffers: {2}\n{3}": "Swap: {0}  |  Кэш: {1}  |  Буферы: {2}\n{3}",
    "Drives": "Накопители",
    " · System": " · Системный",
    "Temp: {0}  |  Busy: {1}  |  R: {2} · W: {3}": "Темп: {0}  |  Активность: {1}  |  Чт.: {2} · Зап.: {3}",
    "Response time: {0:.1f} ms": "Отклик: {0:.1f} ms",
    "Sensors: ": "Датчики: ",
    "HDD (no forced wake-up)": "HDD (без принудительного пробуждения)",
    "Drive: {0} ({1})": "Накопитель: {0} ({1})",
    "Last SMART self-test: {0}": "Последний самотест SMART: {0}",
    "Power-on time: {0:.0f} h": "Время работы: {0:.0f} ч",
    "Power-on time: N/A": "Время работы: н/д",
    "Percentage used: {0}%": "Износ (Percentage Used): {0}%",
    "Wear: N/A": "Износ: н/д",
    "Available spare: {0}%": "Резерв (Available Spare): {0}%",
    "Available spare: N/A": "Резерв: н/д",
    "Media errors: {0}": "Ошибки носителя: {0}",
    "Media errors: N/A": "Ошибки носителя: н/д",
    "Unsafe shutdowns: {0}": "Небезопасные выключения: {0}",
    "Power cycles: {0}": "Циклы питания: {0}",
    "Total read: {0}": "Всего прочитано: {0}",
    "Total written: {0}": "Всего записано: {0}",
    "\nKey ATA attributes (ID | Name | Val/Worst/Thresh | Interpreted):": "\nОсновные ATA-атрибуты (ID | Имя | Знач./Худш./Порог | Значение):",
    "Connecting to Magpie...": "Подключение к Magpie...",
    "Settings": "Настройки",
    "Minimize to tray": "Свернуть в трей",
    "Quit": "Выход",
    "No data": "Нет данных",
    "Magpie unavailable · No data": "Magpie недоступен · Нет данных",
    "Connection lost · Stale data ({0} s ago)": "Связь потеряна · Данные устарели ({0} с назад)",
    "Show / hide window": "Открыть / Скрыть панель",
    "Settings...": "Настройки...",
    "SMART data unavailable": "SMART-данные недоступны",
    "offline": "нет связи",
    " · restarts: {0}": " · рестартов: {0}",
    "Backend: Magpie ({0}{1})": "Бэкенд: Magpie ({0}{1})",
    "CPU: {0}\nGPU: {1}\nRAM: {2}\nDrive: {3}": "CPU: {0}\nGPU: {1}\nRAM: {2}\nДиск: {3}",
    "Drive: {0}": "Диск: {0}",
    "CPU overheating": "CPU перегрев",
    "GPU overheating": "GPU перегрев",
    "High memory usage": "RAM почти заполнена",
    "Used: {0:.0f}%": "Использовано: {0:.0f}%",
    "{0} settings": "Настройки {0}",
    "{0} sectors": "Секторов: {0}",
    " ms": " мс",
    "Polling interval:": "Интервал опроса:",
    "Auto (KDE theme)": "Авто (тема KDE)",
    "Dark": "Тёмная",
    "Light": "Светлая",
    "Theme:": "Тема оформления:",
    "CPU alert threshold:": "Порог тревоги CPU:",
    "GPU alert threshold:": "Порог тревоги GPU:",
    "RAM alert threshold:": "Порог тревоги RAM:",
    "Show CPU": "Показывать секцию CPU",
    "Show GPU": "Показывать секцию GPU",
    "Show memory / ZRAM": "Показывать секцию памяти / ZRAM",
    "Show drives": "Показывать секцию накопителей",
    "Show sparklines": "Мини-графики истории (sparklines)",
    "Show GPU processes in details": "Показывать процессы GPU (в деталях)",
    "Temperature and memory alerts": "Уведомления о перегреве / заполнении RAM",
    "Minimize to tray on close": "Сворачивать в трей при закрытии окна",
    "Start at login (KDE Plasma)": "Автозапуск при входе в KDE Plasma",
    "VRAM N/A": "VRAM н/д",
    "{0}: N/A": "{0}: н/д",
    "Could not update the autostart entry at {0}.": "Не удалось изменить файл автозапуска {0}.",
    "Language:": "Язык:",
    "System default": "Как в системе",
    "Cancel": "Отмена",
    "No drives detected": "Накопители не обнаружены",
    "Magpie unavailable": "Magpie недоступен",
    "Build or install tempmon-magpie.": "Соберите или установите tempmon-magpie.",
    "Could not retrieve telemetry from Magpie.": "Не удалось получить данные от Magpie.",
    "Magpie not found": "Magpie не найден",
    "Could not read SMART data": "Не удалось прочитать данные SMART",
    "No SMART data for this drive": "Для этого диска нет данных SMART",
    "Active: {0}": "Активен: {0}",
    "Inactive (history: {0})": "Неактивен (история: {0})",
    "None": "Нет",
    "Code {0}": "Код {0}",
    "Unknown CPU": "Неизвестный процессор",
    "Unknown GPU": "Неизвестный графический процессор",
    "Unknown Disk": "Неизвестный накопитель",
    "Unknown": "Неизвестно",
    "Optical": "Оптический",
    "Floppy": "Дискета",
    "Aborted": "Прерван",
    "Fatal Error": "Критическая ошибка",
    "In Progress": "Выполняется",
    "Compute": "Вычисления",
    "3D+Compute": "3D+Вычисления",
}


def telemetry_label(value: str | None) -> str:
    """Translate known display values only, preserving driver identifiers."""
    if not value:
        return tr("N/A")
    if value.startswith("Code "):
        return tr("Code {0}", value[5:])
    if value.startswith("Active: "):
        return tr("Active: {0}", value[8:])
    if value.startswith("None now (hist: ") and value.endswith(")"):
        return tr("Inactive (history: {0})", value[16:-1])
    if value in ("None", "Unknown", "Optical", "Floppy", "Aborted", "Fatal Error",
                 "In Progress", "Compute", "3D+Compute"):
        return tr(value)
    return value
