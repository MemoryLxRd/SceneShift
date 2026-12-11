# -*- coding: utf-8 -*-
"""
Локализация интерфейса (RU / EN) с автоопределением языка Windows.
"""
from __future__ import annotations

import ctypes
import locale

STRINGS: dict[str, dict[str, str]] = {
    "ru": {
        "nav_title": "НАВИГАЦИЯ",
        "nav_tiles": "  Плитки",
        "nav_devices": "  Устройства",
        "nav_hotkeys": "  Хоткеи",
        "nav_settings": "  Настройки",
        "btn_widget": "  Виджет",
        "btn_theme": "  Тема",
        "btn_add_tile": "＋  Добавить плитку",
        "btn_save": "  Сохранить конфигурацию",
        "btn_refresh": "  Обновить аудио и экраны",
        "btn_record": "  Записать",
        "btn_recording": "Нажмите…",
        "btn_wizard": "  Мастер настройки",
        "btn_scan_tv": "  Найти ТВ в сети",
        "btn_test_adb": "  Тест ADB",
        "btn_scan_hdmi": "  Найти HDMI-порты",
        "btn_dl_adb": "⬇  Скачать ADB",
        "badge_none": "Режим не выбран",
        "page_tiles_title": "Профили переключения",
        "page_tiles_sub": "Выберите связку экрана и аудиовыхода в один клик",
        "page_devices_title": "Профили и устройства",
        "page_hotkeys_title": "Горячие клавиши",
        "page_settings_title": "Настройки",
        "card_sys": "Система и виджет",
        "card_tv": "Настройка ТВ (ADB и Wake-on-LAN)",
        "card_tv_hint": "Автопоиск ТВ в локальной сети, пробуждение по Wake-on-LAN / ADB и выбор входа HDMI.",
        "card_hk": "Глобальные комбинации",
        "card_hk_hint": "Работают поверх любых окон. Нажмите «Записать» и затем нужную комбинацию.",
        "lbl_autostart": "Запускать вместе с Windows",
        "lbl_swap": "Поменять 1-й и 2-й экран местами (для простого режима DisplaySwitch)",
        "lbl_stream_warn": "Показывать предупреждение перед отключением монитора",
        "lbl_lang": "Язык / Language:",
        "lbl_win_ctrl": "Кнопки управления окном:",
        "lbl_widget_mode": "Режим виджета:",
        "lbl_widget_lock": "Закрепить позицию виджета (запретить перетаскивание)",
        "lbl_widget_hide": "Сворачивать виджет после выбора профиля",
        "tray_widget": "Открыть виджет",
        "tray_main": "Главное окно…",
        "tray_quit": "Выход",
        "widget_ready": "Готов к переключению",
        "wiz_title": "Мастер настройки SceneShift",
        "wiz_step1": "1. Сценарий",
        "wiz_step2": "2. Экраны и ТВ",
        "wiz_step3": "3. Звук и опции",
        "wiz_skip": "Пропустить",
        "wiz_back": "← Назад",
        "wiz_next": "Далее →",
        "wiz_finish": "  Завершить и сохранить",
        "saved_ok": "Конфигурация сохранена",
        "tv_wait_banner": "Ожидание ТВ... Дождитесь автовключения или включите его с пульта (если ТВ не будится по сети)",
        "tv_guide_title": "Быстрая настройка автовключения ТВ:",
        "tv_guide_body": (
            "1. Включите на ТВ <b>Отладку по сети (ADB)</b> (Настройки → Для разработчиков) "
            "и <b>Включение по сети (Wake-on-LAN / WoL)</b>.<br>"
            "2. При первой проверке подтвердите запрос отладки на экране ТВ и отметьте <b>«Всегда разрешать»</b>.<br>"
            "3. Утилита сама определит HDMI-порт и MAC-адрес и будет будить ТВ автоматически "
            "(а при глубоком сне просто дождётся включения с пульта)."
        ),
        "lbl_displays_prefix": "Подключенные экраны: ",
        "lbl_displays_none": "Подключенные экраны: не обнаружены",
        "lbl_disp_active": "активен",
        "lbl_disp_off": "выкл",
        "lbl_disp_primary": "основной",
        "lbl_prof_name": "Название:",
        "lbl_prof_audio": "Звук:",
        "lbl_prof_displays": "Экраны:",
        "lbl_prof_steam": "Steam:",
        "lbl_prof_type": "Тип:",
        "btn_save_layout": "Запомнить раскладку",
        "lbl_layout_prefix": "Раскладка: ",
        "lbl_no_layout": "Раскладка не записана",
        "ph_tile_title": "Название плитки",
        "ph_audio_kw": "часть имени аудиоустройства…",
        "audio_auto": "Не менять (авто)",
        "dm_simple_int": "Простой: 1-й экран (internal)",
        "dm_simple_ext": "Простой: 2-й экран (external)",
        "dm_topology": "Мультимонитор: сохранённая раскладка",
        "dm_none": "Только звук (не менять экраны)",
        "steam_none": "Не трогать",
        "steam_open": "Открыть Big Picture",
        "steam_close": "Закрыть Big Picture",
        "kind_pc": "ПК / Монитор",
        "kind_tv": "ТВ (HDMI-CEC)",
        "kind_stream": "Стриминг (портативка) [BETA]",
        "sub_1st_display": "1-й экран",
        "sub_2nd_display": "2-й экран",
        "sub_virtual_stream": "Виртуальный экран (стриминг)",
        "sub_audio_only": "Только звук",
        "sub_saved_layout": "Сохранённая раскладка",
        "sub_no_audio": "звук не задан",
        "sb_audio": "Аудио",
        "sb_adb": "ADB",
        "sb_found": "найден",
        "sb_not_found": "не найден",
        "status_saved_at": "Сохранено в config.json · {time}",
        "status_layout_saved": "Раскладка «{label}» запомнена — нажмите «Сохранить конфигурацию»",
        "stream_info_title": "Как работает режим стриминга (Beta):",
        "stream_info_dl": "Скачать Virtual Display Driver (GitHub)",
        "stream_info_body": (
            "• Программа автоматически находит виртуальный дисплей (сразу или в режиме ожидания), "
            "делает его основным и отключает физические мониторы.<br>"
            "• <b>Важно:</b> установите драйвер виртуального экрана (если его ещё нет) и "
            "<b>включите виртуальный дисплей</b> при запуске стрима (например, в Apollo или диспетчере устройств).<br>"
            "• При выборе обычного повтора экрана физический монитор не погаснет (выключается только кнопкой).<br>"
            "• <b>Возврат на рабочий стол:</b> монитор ПК автоматически вернётся, как только вы "
            "отключите виртуальный дисплей на портативке (или при выборе любой обычной плитки ПК в окне программы)."
        ),
        "lbl_theme": "Тема оформления:",
        "wc_right": "Справа (классические)",
        "wc_left": "Слева (светофоры)",
        "wm_popup": "Всплывающий (по кнопке «Виджет» / из трея)",
        "wm_desktop": "Стационарный на рабочем столе (под окнами)",
        "wm_off": "Отключён",
        "lbl_tv_ip": "IP-адрес ТВ:",
        "ph_tv_ip": "например 192.168.1.50",
        "lbl_tv_mac": "MAC-адрес (WoL):",
        "ph_tv_mac": "опционально, напр. AA:BB:CC:DD:EE:FF",
        "lbl_tv_hdmi": "Вход HDMI:",
        "hdmi_universal": "HDMI {n} (универсальный keycode)",
        "lbl_adb_hdmi1": "Переключать ТВ на выбранный HDMI по ADB при запуске профиля ТВ",
        "btn_adb_help_closed": "Как включить ADB на Android TV ▸",
        "btn_adb_help_open": "Как включить ADB на Android TV ▾",
        "lbl_adb_help": (
            "1. Узнайте IP телевизора в меню «Настройки → Сеть и интернет».\n"
            "2. Откройте «Настройки устройства → Об устройстве» и нажмите 7 раз на «Сборка».\n"
            "3. Перейдите в «Для разработчиков» и включите «Отладка по USB / по сети»."
        ),
        "ph_hk": "например: ctrl+page down",
        "adb_not_found": "adb.exe не найден — скачайте автоматически или положите рядом",
    },
    "en": {
        "nav_title": "NAVIGATION",
        "nav_tiles": "  Tiles",
        "nav_devices": "  Devices",
        "nav_hotkeys": "  Hotkeys",
        "nav_settings": "  Settings",
        "btn_widget": "  Widget",
        "btn_theme": "  Theme",
        "btn_add_tile": "＋  Add Tile",
        "btn_save": "  Save Configuration",
        "btn_refresh": "  Refresh Audio && Displays",
        "btn_record": "  Record",
        "btn_recording": "Press keys…",
        "btn_wizard": "  Setup Wizard",
        "btn_scan_tv": "  Find TV on LAN",
        "btn_test_adb": "  Test ADB",
        "btn_scan_hdmi": "  Find HDMI Inputs",
        "btn_dl_adb": "⬇  Download ADB",
        "badge_none": "No active mode",
        "page_tiles_title": "Switch Profiles",
        "page_tiles_sub": "Select a display and audio preset in one click",
        "page_devices_title": "Profiles & Devices",
        "page_hotkeys_title": "Hotkeys",
        "page_settings_title": "Settings",
        "card_sys": "System & Widget",
        "card_tv": "TV Setup (ADB & Wake-on-LAN)",
        "card_tv_hint": "Auto-discover TV on LAN, wake via Wake-on-LAN / ADB, and switch HDMI input.",
        "card_hk": "Global Shortcuts",
        "card_hk_hint": "Work over any window. Click \"Record\" and press the desired key combination.",
        "lbl_autostart": "Start with Windows",
        "lbl_swap": "Swap 1st and 2nd displays (for simple DisplaySwitch mode)",
        "lbl_stream_warn": "Show warning before turning off physical monitor",
        "lbl_lang": "Язык / Language:",
        "lbl_win_ctrl": "Window control buttons:",
        "lbl_widget_mode": "Widget mode:",
        "lbl_widget_lock": "Lock widget position (disable dragging)",
        "lbl_widget_hide": "Hide widget after switching profile",
        "tray_widget": "Open Widget",
        "tray_main": "Main Window…",
        "tray_quit": "Quit",
        "widget_ready": "Ready to switch",
        "wiz_title": "SceneShift Setup Wizard",
        "wiz_step1": "1. Scenario",
        "wiz_step2": "2. Displays & TV",
        "wiz_step3": "3. Audio & Options",
        "wiz_skip": "Skip",
        "wiz_back": "← Back",
        "wiz_next": "Next →",
        "wiz_finish": "  Finish & Save",
        "saved_ok": "Configuration saved",
        "tv_wait_banner": "Waiting for TV... Wait for auto-wake or use your remote (if network wake isn't supported)",
        "tv_guide_title": "Quick TV auto-wake setup:",
        "tv_guide_body": (
            "1. Enable <b>Network Debugging (ADB)</b> (Settings → Developer options) "
            "and <b>Wake-on-LAN (WoL)</b> on your TV.<br>"
            "2. On first check, accept the debugging prompt on the TV screen and check <b>«Always allow»</b>.<br>"
            "3. SceneShift will auto-detect the HDMI port and MAC address to wake the TV automatically "
            "(or wait in deep sleep until you turn it on with the remote)."
        ),
        "lbl_displays_prefix": "Connected displays: ",
        "lbl_displays_none": "Connected displays: none detected",
        "lbl_disp_active": "active",
        "lbl_disp_off": "off",
        "lbl_disp_primary": "primary",
        "lbl_prof_name": "Name:",
        "lbl_prof_audio": "Audio:",
        "lbl_prof_displays": "Displays:",
        "lbl_prof_steam": "Steam:",
        "lbl_prof_type": "Type:",
        "btn_save_layout": "Save Layout",
        "lbl_layout_prefix": "Layout: ",
        "lbl_no_layout": "No layout saved",
        "ph_tile_title": "Tile name",
        "ph_audio_kw": "part of audio device name…",
        "audio_auto": "Do not change (auto)",
        "dm_simple_int": "Simple: 1st display (internal)",
        "dm_simple_ext": "Simple: 2nd display (external)",
        "dm_topology": "Saved layout",
        "dm_none": "Audio only (do not switch displays)",
        "steam_none": "Do nothing",
        "steam_open": "Open Big Picture",
        "steam_close": "Close Big Picture",
        "kind_pc": "PC / Monitor",
        "kind_tv": "TV (HDMI-CEC)",
        "kind_stream": "Streaming [BETA]",
        "sub_1st_display": "1st display",
        "sub_2nd_display": "2nd display",
        "sub_virtual_stream": "Virtual display (streaming)",
        "sub_audio_only": "Audio only",
        "sub_saved_layout": "Saved layout",
        "sub_no_audio": "no audio set",
        "sb_audio": "Audio",
        "sb_adb": "ADB",
        "sb_found": "found",
        "sb_not_found": "not found",
        "status_saved_at": "Saved to config.json · {time}",
        "status_layout_saved": "Layout «{label}» saved — click «Save Configuration»",
        "stream_info_title": "How Streaming Mode (Beta) works:",
        "stream_info_dl": "Download Virtual Display Driver (GitHub)",
        "stream_info_body": (
            "• Automatically detects a virtual display (immediately or while waiting), "
            "sets it as primary, and turns off physical monitors.<br>"
            "• <b>Important:</b> install a virtual display driver (if not installed) and "
            "<b>enable the virtual display</b> when starting the stream (e.g. in Apollo or Device Manager).<br>"
            "• If standard display mirroring/duplication is used, the physical monitor will stay on.<br>"
            "• <b>Return to desktop:</b> your PC monitor automatically comes back as soon as you "
            "turn off the virtual display on your handheld (or click any PC tile)."
        ),
        "lbl_theme": "Theme:",
        "wc_right": "Right (classic)",
        "wc_left": "Left (traffic lights)",
        "wm_popup": "Popup (via «Widget» button / tray)",
        "wm_desktop": "Desktop widget (below windows)",
        "wm_off": "Disabled",
        "lbl_tv_ip": "TV IP Address:",
        "ph_tv_ip": "e.g. 192.168.1.50",
        "lbl_tv_mac": "MAC Address (WoL):",
        "ph_tv_mac": "optional, e.g. AA:BB:CC:DD:EE:FF",
        "lbl_tv_hdmi": "HDMI Input:",
        "hdmi_universal": "HDMI {n} (universal keycode)",
        "lbl_adb_hdmi1": "Switch TV to selected HDMI via ADB when launching TV profile",
        "btn_adb_help_closed": "How to enable ADB on Android TV ▸",
        "btn_adb_help_open": "How to enable ADB on Android TV ▾",
        "lbl_adb_help": (
            "1. Find your TV IP in «Settings → Network & Internet».\n"
            "2. Open «Device Preferences → About» and tap «Build» 7 times.\n"
            "3. Go to «Developer options» and enable «USB / Network debugging»."
        ),
        "ph_hk": "e.g. ctrl+page down",
        "adb_not_found": "adb.exe not found — download automatically or place nearby",
    },
}


def detect_system_language() -> str:
    """Определяет язык Windows: 'ru' для русской локали, иначе 'en'."""
    try:
        lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        if (lang_id & 0xFF) == 0x19:  # LANG_RUSSIAN
            return "ru"
    except Exception:  # noqa: BLE001
        pass
    try:
        loc = (locale.getlocale()[0] or "").lower()
        if loc.startswith("ru"):
            return "ru"
    except Exception:  # noqa: BLE001
        pass
    return "en"


def tr(lang: str | None, key: str) -> str:
    table = STRINGS.get(lang or "ru", STRINGS["ru"])
    return table.get(key, STRINGS["ru"].get(key, key))


STANDARD_PROFILE_NAMES: list[tuple[str, str]] = [
    ("Основной монитор + Колонки", "Primary Monitor + Speakers"),
    ("Основной монитор + Наушники", "Primary Monitor + Headphones"),
    ("ТВ + Звук ТВ", "TV + TV Audio"),
    ("ТВ + Беспроводные наушники", "TV + Wireless Headphones"),
    ("Стриминг (Beta)", "Streaming (Beta)"),
]

STANDARD_SHORT_NAMES: list[tuple[str, str]] = [
    ("Колонки", "Speakers"),
    ("Наушники", "Headphones"),
    ("Звук ТВ", "TV Audio"),
    ("BT Наушники", "BT Audio"),
    ("Стриминг", "Streaming"),
]

_PROFILE_NAME_TO_RU: dict[str, str] = {}
_PROFILE_NAME_TO_EN: dict[str, str] = {}
for _ru_name, _en_name in STANDARD_PROFILE_NAMES + STANDARD_SHORT_NAMES:
    _PROFILE_NAME_TO_RU[_ru_name] = _ru_name
    _PROFILE_NAME_TO_RU[_en_name] = _ru_name
    _PROFILE_NAME_TO_EN[_ru_name] = _en_name
    _PROFILE_NAME_TO_EN[_en_name] = _en_name


def get_profile_display_name(profile: dict, lang: str | None = "ru", short: bool = False) -> str:
    """Возвращает локализованное имя стандартного профиля или пользовательское имя без изменений."""
    raw = ((profile.get("short_title") or profile.get("title", "")) if short else profile.get("title", "")).strip()
    if not raw:
        raw = (profile.get("title") or "").strip()
    if not raw:
        return "Profile" if lang == "en" else "Профиль"
    table = _PROFILE_NAME_TO_EN if lang == "en" else _PROFILE_NAME_TO_RU
    return table.get(raw, raw)
