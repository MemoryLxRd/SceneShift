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
        "btn_refresh": "  Refresh Audio & Displays",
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
        "card_tv": "Smart TV (ADB & Wake-on-LAN)",
        "card_tv_hint": "Auto-discover TV on LAN, Wake-on-LAN / ADB wake and HDMI input switching.",
        "card_hk": "Global Shortcuts",
        "card_hk_hint": "Work on top of any window. Click «Record» and press your key combination.",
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
