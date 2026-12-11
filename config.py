# -*- coding: utf-8 -*-
"""
Конфигурация приложения, динамические профили, работа с config.json и автозапуском Windows.
"""
from __future__ import annotations

import copy
import json
import logging
import os
import sys
import winreg

import backend

log = logging.getLogger("SceneShift")

APP_NAME = "SceneShift"
APP_TITLE = "SceneShift"
APP_DIR = backend.APP_DIR
CONFIG_PATH = os.path.join(APP_DIR, "config.json")
LOG_PATH = os.path.join(APP_DIR, "sceneshift.log")

DEFAULT_PROFILES: list[dict] = [
    {
        "id": "pc_soundbar",
        "title": "Монитор + Саундбар",
        "short_title": "Саундбар",
        "kind": "pc",
        "audio_icon": "soundbar",
        "display_mode": "simple",
        "simple_display": "internal",
        "topology_data": None,
        "audio_keyword": "Redmi",
        "hotkey": "ctrl+page down",
        "steam_big_picture": "none",
    },
    {
        "id": "pc_headphones",
        "title": "Монитор + Наушники",
        "short_title": "Наушники",
        "kind": "pc",
        "audio_icon": "headphones",
        "display_mode": "simple",
        "simple_display": "internal",
        "topology_data": None,
        "audio_keyword": "Наушники (Realtek(R) Audio)",
        "hotkey": "ctrl+alt+page down",
        "steam_big_picture": "none",
    },
    {
        "id": "tv_audio",
        "title": "ТВ + Звук ТВ",
        "short_title": "ТВ (HDMI)",
        "kind": "tv",
        "audio_icon": "tv",
        "display_mode": "simple",
        "simple_display": "external",
        "topology_data": None,
        "audio_keyword": "KIVI",
        "hotkey": "ctrl+page up",
        "steam_big_picture": "none",
    },
    {
        "id": "tv_airpods",
        "title": "ТВ + Беспроводные наушники",
        "short_title": "BT Наушники",
        "kind": "tv",
        "audio_icon": "airpods",
        "display_mode": "simple",
        "simple_display": "external",
        "topology_data": None,
        "audio_keyword": "AirPods",
        "hotkey": "ctrl+alt+page up",
        "steam_big_picture": "none",
    },
]

DEFAULT_CONFIG = {
    "profiles": copy.deepcopy(DEFAULT_PROFILES),
    "autostart": False,
    "swap_displays": True,
    "adb_ip": "",
    "tv_mac": "",
    "adb_hdmi1": True,
    "adb_hdmi_uri": "",
    "adb_hdmi_port": 1,
    "adb_hdmi_inputs": {},
    "wait_timeout": 45,
    "last_profile": "",
    "last_desktop_profile": "",
    "skip_stream_warning": False,
    "language": "",
    "theme": "midnight",
    "window_controls": "windows",
    "widget_mode": "popup",
    "widget_locked": False,
    "widget_pos": None,
    "widget_auto_hide": False,
    "setup_completed": False,
}

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def get_profiles(cfg: dict) -> list[dict]:
    profs = cfg.get("profiles")
    if isinstance(profs, list) and profs:
        return profs
    return DEFAULT_PROFILES


def find_profile(cfg: dict, pid: str) -> dict | None:
    for p in get_profiles(cfg):
        if p.get("id") == pid:
            return p
    return None


def profile_subtitle(prof: dict, lang: str = "ru") -> str:
    """Короткая подпись экрана для UI/OSD без захардкоженных имён."""
    from ui.i18n import tr

    dm = prof.get("display_mode")
    if dm == "none":
        return tr(lang, "sub_audio_only")
    if dm == "topology" and isinstance(prof.get("topology_data"), dict):
        return prof["topology_data"].get("label") or tr(lang, "sub_saved_layout")
    if prof.get("kind") == "stream":
        return tr(lang, "sub_virtual_stream")
    return tr(lang, "sub_2nd_display") if prof.get("simple_display") == "external" else tr(lang, "sub_1st_display")


_EN_DEFAULT_TITLES = {
    "pc_soundbar": ("Primary Monitor + Speakers", "Speakers"),
    "pc_headphones": ("Primary Monitor + Headphones", "Headphones"),
    "tv_audio": ("TV + TV Audio", "TV Audio"),
    "tv_airpods": ("TV + Wireless Headphones", "BT Audio"),
}


def load_config() -> dict:
    from ui.i18n import detect_system_language

    cfg = copy.deepcopy(DEFAULT_CONFIG)
    cfg["language"] = detect_system_language()
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        if cfg["language"] == "en":
            for p in cfg["profiles"]:
                en_t = _EN_DEFAULT_TITLES.get(p.get("id", ""))
                if en_t:
                    p["title"], p["short_title"] = en_t
        return cfg
    except Exception as e:  # noqa: BLE001
        log.error("config.json повреждён: %s", e)
        return cfg

    # Если файл уже существовал до появления мастера, не беспокоим пользователя повторно
    if "setup_completed" not in data:
        cfg["setup_completed"] = True

    # Миграция со старой схемы (devices / hotkeys) на динамический список profiles
    if "profiles" not in data and ("devices" in data or "hotkeys" in data):
        old_devs = data.get("devices") or {}
        old_hk = data.get("hotkeys") or {}
        for p in cfg["profiles"]:
            pid = p["id"]
            if pid in old_devs and old_devs[pid]:
                p["audio_keyword"] = old_devs[pid]
            if pid in old_hk and old_hk[pid]:
                p["hotkey"] = old_hk[pid]
        for k in ("autostart", "swap_displays", "adb_ip", "adb_hdmi1", "wait_timeout",
                  "last_profile", "theme", "window_controls", "widget_mode",
                  "widget_locked", "widget_pos", "widget_auto_hide"):
            if k in data:
                cfg[k] = data[k]
        return cfg

    for k, v in data.items():
        if k == "profiles" and isinstance(v, list) and v:
            # Дополняем недостающие поля у каждого профиля дефолтными значениями
            norm = []
            for item in v:
                base = {
                    "id": item.get("id", ""),
                    "title": item.get("title", "Профиль"),
                    "short_title": item.get("short_title") or item.get("title", "Профиль"),
                    "kind": item.get("kind", "pc"),
                    "audio_icon": item.get("audio_icon", "soundbar"),
                    "display_mode": item.get("display_mode", "simple"),
                    "simple_display": item.get("simple_display", "external" if item.get("kind") == "tv" else "internal"),
                    "topology_data": item.get("topology_data"),
                    "audio_keyword": item.get("audio_keyword", ""),
                    "hotkey": "" if item.get("kind", "pc") == "stream" else item.get("hotkey", ""),
                    "steam_big_picture": (
                        "none"
                        if item.get("kind", "pc") == "pc" and item.get("steam_big_picture") == "close"
                        else item.get("steam_big_picture", "none")
                    ),
                }
                norm.append(base)
            cfg["profiles"] = norm
        elif k == "return_hotkey":
            continue
        elif k == "language" and not v:
            continue
        else:
            cfg[k] = v
    return cfg


def save_config(cfg: dict) -> None:
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def _autostart_command() -> str:
    if backend.FROZEN:
        return f'"{sys.executable}" --tray'
    exe = sys.executable
    if exe.lower().endswith("python.exe"):
        cand = exe[:-10] + "pythonw.exe"
        if os.path.isfile(cand):
            exe = cand
    script = os.path.join(APP_DIR, "main.py")
    return f'"{exe}" "{script}" --tray'


def set_autostart(enabled: bool) -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, _autostart_command())
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except FileNotFoundError:
                pass


def is_autostart(default: bool = False) -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP_NAME)
            return True
    except FileNotFoundError:
        return False
    except OSError as e:
        log.warning("Реестр недоступен: %s", e)
        return default


def format_hotkey(combo: str) -> str:
    """Форматирует 'ctrl+alt+page down' → 'Ctrl + Alt + PgDn' для красивого отображения."""
    if not combo:
        return "Не задан"
    repl = {
        "ctrl": "Ctrl",
        "control": "Ctrl",
        "alt": "Alt",
        "shift": "Shift",
        "page up": "PgUp",
        "page down": "PgDn",
        "page_up": "PgUp",
        "page_down": "PgDn",
        "windows": "Win",
        "win": "Win",
    }
    parts = [p.strip().lower() for p in combo.split("+") if p.strip()]
    out = [repl.get(p, p.upper() if len(p) == 1 else p.capitalize()) for p in parts]
    return " + ".join(out)
