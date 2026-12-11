# -*- coding: utf-8 -*-
"""
Система тем и динамическая генерация QSS для главного окна, виджета, меню трея и OSD.
"""
from __future__ import annotations

import os
import backend

THEMES: dict[str, dict] = {
    "midnight": {
        "name": "Midnight Purple",
        "is_light": False,
        "bg": "#13111C",
        "sidebar": "#0D0B14",
        "card": "#1C192B",
        "card_hover": "#242038",
        "input_bg": "#110F1A",
        "nav_active": "rgba(139, 92, 246, 0.18)",
        "nav_hover": "rgba(255, 255, 255, 0.05)",
        "border": "rgba(255, 255, 255, 0.08)",
        "border_strong": "rgba(255, 255, 255, 0.15)",
        "text": "#F4F2FF",
        "text_muted": "#938DA8",
        "accent": "#8B5CF6",
        "accent_hover": "#9D74F7",
        "accent_alt": "#EC4899",
        "accent_soft": "rgba(139, 92, 246, 0.16)",
        "accent_alt_soft": "rgba(236, 72, 153, 0.15)",
        "ok": "#10B981",
        "error": "#EF4444",
        "pill_bg": "rgba(255, 255, 255, 0.05)",
        "menu_bg": "#1A1728",
        "menu_sel": "rgba(139, 92, 246, 0.25)",
        "widget_bg": "rgba(19, 17, 28, 240)",
        "osd_bg": (38, 36, 56, 246),
        "osd_border": (139, 92, 246, 210),
    },
    "cupertino_dark": {
        "name": "Cupertino Dark",
        "is_light": False,
        "bg": "#1E1E1E",
        "sidebar": "#161616",
        "card": "#282828",
        "card_hover": "#313131",
        "input_bg": "#1A1A1A",
        "nav_active": "rgba(10, 132, 255, 0.20)",
        "nav_hover": "rgba(255, 255, 255, 0.06)",
        "border": "rgba(255, 255, 255, 0.09)",
        "border_strong": "rgba(255, 255, 255, 0.17)",
        "text": "#F5F5F7",
        "text_muted": "#98989D",
        "accent": "#0A84FF",
        "accent_hover": "#2E96FF",
        "accent_alt": "#30D158",
        "accent_soft": "rgba(10, 132, 255, 0.16)",
        "accent_alt_soft": "rgba(48, 209, 88, 0.15)",
        "ok": "#30D158",
        "error": "#FF453A",
        "pill_bg": "rgba(255, 255, 255, 0.06)",
        "menu_bg": "#252526",
        "menu_sel": "rgba(10, 132, 255, 0.26)",
        "widget_bg": "rgba(30, 30, 30, 240)",
        "osd_bg": (48, 48, 52, 246),
        "osd_border": (10, 132, 255, 210),
    },
    "cupertino_light": {
        "name": "Cupertino Light",
        "is_light": True,
        "bg": "#F5F5F7",
        "sidebar": "#EAEAEF",
        "card": "#FFFFFF",
        "card_hover": "#F8F8FA",
        "input_bg": "#F2F2F6",
        "nav_active": "rgba(0, 122, 255, 0.14)",
        "nav_hover": "rgba(0, 0, 0, 0.04)",
        "border": "#DCDCE0",
        "border_strong": "#C7C7CC",
        "text": "#1D1D1F",
        "text_muted": "#6E6E73",
        "accent": "#007AFF",
        "accent_hover": "#1A86FF",
        "accent_alt": "#007AFF",
        "accent_soft": "#0066CC",
        "accent_alt_soft": "#0066CC",
        "tile_active_border": "1.5px solid #0052A3",
        "tile_active_text": "#FFFFFF",
        "tile_active_sub": "#CBD5E1",
        "ok": "#28CD41",
        "error": "#FF3B30",
        "pill_bg": "rgba(0, 0, 0, 0.05)",
        "menu_bg": "#FFFFFF",
        "menu_sel": "rgba(0, 122, 255, 0.14)",
        "widget_bg": "rgba(245, 245, 247, 244)",
        "osd_bg": (255, 255, 255, 250),
        "osd_border": (0, 122, 255, 190),
    },
    "console_blue": {
        "name": "Console Blue",
        "is_light": False,
        "is_console": True,
        "bg": "#0A0F1E",
        "window_bg": "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0A0F1E, stop:1 #0F1936)",
        "sidebar": "#070B17",
        "card": "rgba(21, 33, 66, 0.88)",
        "card_hover": "rgba(28, 45, 90, 0.94)",
        "input_bg": "#0D152C",
        "nav_active": "rgba(56, 189, 248, 0.20)",
        "nav_hover": "rgba(96, 165, 250, 0.10)",
        "border": "rgba(96, 165, 250, 0.22)",
        "border_strong": "rgba(56, 189, 248, 0.35)",
        "text": "#F8FAFC",
        "text_muted": "#93C5FD",
        "accent": "#0072CE",
        "accent_hover": "#1D8CE8",
        "accent_alt": "#38BDF8",
        "accent_soft": "rgba(0, 114, 206, 0.28)",
        "accent_alt_soft": "rgba(56, 189, 248, 0.22)",
        "ok": "#34D399",
        "error": "#F87171",
        "pill_bg": "rgba(56, 189, 248, 0.14)",
        "menu_bg": "#0F1936",
        "menu_sel": "rgba(56, 189, 248, 0.24)",
        "widget_bg": "rgba(10, 15, 30, 242)",
        "osd_bg": (19, 30, 61, 246),
        "osd_border": (56, 189, 248, 225),
        "tile_active_border": "2px solid #38BDF8",
        "tile_title_pt": "13pt",
        "tile_sub_pt": "9.8pt",
        "hotkey_pt": "9.5pt",
    },
}

_THEME_ALIASES = {
    "macos_dark": "cupertino_dark",
    "macos_light": "cupertino_light",
}


def get_theme(theme_id: str | None) -> dict:
    tid = _THEME_ALIASES.get(theme_id or "", theme_id or "midnight")
    return THEMES.get(tid, THEMES["midnight"])


def build_qss(theme_id: str | None) -> str:
    t = get_theme(theme_id)
    arrow_svg = os.path.join(backend.RES_DIR, "arrow.svg").replace("\\", "/")
    scroll_handle = "rgba(0, 0, 0, 0.18)" if t["is_light"] else "rgba(255, 255, 255, 0.16)"
    btn_bg = "#E5E5EA" if t["is_light"] else "rgba(255, 255, 255, 0.06)"
    btn_hover = "#D8D8DF" if t["is_light"] else "rgba(255, 255, 255, 0.11)"
    chk_bg = "#FFFFFF" if t["is_light"] else t["input_bg"]
    win_bg = t.get("window_bg", t["bg"])
    tile_pc_active_border = t.get("tile_active_border", f"1.5px solid {t['accent']}")
    tile_tv_active_border = t.get("tile_active_border", f"1.5px solid {t['accent_alt']}")
    tile_focus_border = "2px solid #38BDF8" if t.get("is_console") else f"2px solid {t['accent']}"
    tile_tv_focus_border = "2px solid #38BDF8" if t.get("is_console") else f"2px solid {t['accent_alt']}"
    tile_focus_bg = "rgba(56, 189, 248, 0.16)" if t.get("is_console") else t["card_hover"]
    tile_title_pt = t.get("tile_title_pt", "11.5pt")
    tile_sub_pt = t.get("tile_sub_pt", "9pt")
    hotkey_pt = t.get("hotkey_pt", "8.5pt")
    active_title_col = t.get("tile_active_text", t["text"])
    active_sub_col = t.get("tile_active_sub", t["text_muted"])

    return f"""
* {{ font-family: "Segoe UI"; font-size: 10pt; color: {t['text']}; }}

QFrame#windowFrame {{
    background: {win_bg};
    border: 1px solid {t['border_strong']};
    border-radius: 16px;
}}

QFrame#widgetFrame {{
    background: {t['widget_bg']};
    border: 1px solid {t['border_strong']};
    border-radius: 16px;
}}

QFrame#sidebar {{
    background: {t['sidebar']};
    border-top-left-radius: 15px;
    border-bottom-left-radius: 15px;
    border-right: 1px solid {t['border']};
}}

QWidget#titlebar {{
    background: transparent;
    border-bottom: 1px solid {t['border']};
}}

QWidget#contentArea {{
    background: transparent;
}}

QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 7px; margin: 4px; }}
QScrollBar::handle:vertical {{ background: {scroll_handle}; border-radius: 3px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}

QFrame#card {{
    background: {t['card']};
    border: 1px solid {t['border']};
    border-radius: 14px;
}}

QLabel#appTitle {{ font-size: 11.5pt; font-weight: 700; color: {t['text']}; }}
QLabel#pageTitle {{ font-size: 15pt; font-weight: 700; color: {t['text']}; }}
QLabel#h2 {{ font-size: 11pt; font-weight: 600; color: {t['text']}; }}
QLabel#navSection {{ font-size: 8pt; font-weight: 700; color: {t['text_muted']}; letter-spacing: 1px; }}
QLabel#muted {{ color: {t['text_muted']}; font-size: 9pt; }}
QLabel#status {{ color: {t['text_muted']}; font-size: 9pt; }}
QLabel#sidebarStatus {{ color: {t['text_muted']}; font-size: 8.5pt; }}
QLabel#badge {{
    background: {t['pill_bg']};
    border: 1px solid {t['border']};
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 9pt;
    color: {t['text']};
}}

/* macOS traffic lights */
QPushButton#macClose, QPushButton#macMin, QPushButton#macMax {{
    border: none;
    border-radius: 6px;
    min-width: 12px; max-width: 12px;
    min-height: 12px; max-height: 12px;
    padding: 0;
    font-size: 9px;
    font-weight: 800;
    color: rgba(0, 0, 0, 0.72);
}}
QPushButton#macClose {{ background: #FF5F57; }}
QPushButton#macClose:hover {{ background: #FF7B74; }}
QPushButton#macMin {{ background: #FEBC2E; }}
QPushButton#macMin:hover {{ background: #FECB57; }}
QPushButton#macMax {{ background: #28C840; }}
QPushButton#macMax:hover {{ background: #4AD85F; }}

/* Windows titlebar controls */
QPushButton#winBtn, QPushButton#winCloseBtn {{
    background: transparent;
    border: none;
    border-radius: 6px;
    min-width: 32px; max-width: 32px;
    min-height: 28px; max-height: 28px;
    padding: 0;
}}
QPushButton#winBtn:hover {{ background: {btn_hover}; }}
QPushButton#winCloseBtn:hover {{ background: #E81123; }}

/* Titlebar tool buttons */
QPushButton#topBtn {{
    background: {t['pill_bg']};
    border: 1px solid {t['border']};
    border-radius: 8px;
    padding: 4px 10px;
    font-size: 9pt;
    color: {t['text']};
}}
QPushButton#topBtn:hover {{
    background: {btn_hover};
    border-color: {t['border_strong']};
}}

/* Sidebar navigation buttons */
QPushButton#navBtn {{
    text-align: left;
    background: transparent;
    border: 1px solid transparent;
    border-radius: 9px;
    padding: 8px 12px;
    font-size: 9.5pt;
    font-weight: 500;
    color: {t['text_muted']};
}}
QPushButton#navBtn:hover {{
    background: {t['nav_hover']};
    color: {t['text']};
}}
QPushButton#navBtn:checked {{
    background: {t['nav_active']};
    border: 1px solid {t['border']};
    color: {t['text']};
    font-weight: 600;
}}

/* Standard buttons */
QPushButton {{
    background: {btn_bg};
    border: 1px solid {t['border']};
    border-radius: 9px;
    padding: 7px 14px;
    color: {t['text']};
}}
QPushButton:hover {{
    background: {btn_hover};
    border-color: {t['border_strong']};
}}
QPushButton:pressed {{
    opacity: 0.9;
}}

QPushButton#primary {{
    background: {t['accent']};
    border: none;
    color: #FFFFFF;
    font-weight: 600;
    padding: 9px 18px;
    border-radius: 10px;
}}
QPushButton#primary:hover {{
    background: {t['accent_hover']};
}}

QPushButton#record[recording="true"] {{
    background: {t['error']};
    border-color: {t['error']};
    color: #FFFFFF;
}}

/* Profile tiles (main & widget) */
QFrame#tilePc, QFrame#tileTv {{
    background: {t['card']};
    border: 1px solid {t['border']};
    border-radius: 16px;
}}
QFrame#tilePc:hover {{
    background: {t['card_hover']};
    border-color: {t['accent']};
}}
QFrame#tileTv:hover {{
    background: {t['card_hover']};
    border-color: {t['accent_alt']};
}}
QFrame#tilePc[active="true"] {{
    background: {t['accent_soft']};
    border: {tile_pc_active_border};
}}
QFrame#tileTv[active="true"] {{
    background: {t['accent_alt_soft']};
    border: {tile_tv_active_border};
}}
QFrame#tilePc[focused="true"] {{
    background: {tile_focus_bg};
    border: {tile_focus_border};
}}
QFrame#tileTv[focused="true"] {{
    background: {tile_focus_bg};
    border: {tile_tv_focus_border};
}}
QFrame#tilePc[active="true"][focused="true"] {{
    background: {t['accent_soft']};
    border: {tile_focus_border};
}}
QFrame#tileTv[active="true"][focused="true"] {{
    background: {t['accent_alt_soft']};
    border: {tile_tv_focus_border};
}}

/* Setup Wizard template cards */
QFrame#tplCard {{
    background: {t['card']};
    border: 1px solid {t['border']};
    border-radius: 14px;
}}
QFrame#tplCard:hover {{
    background: {t['card_hover']};
    border-color: {t['border_strong']};
}}
QFrame#tplCard[selected="true"] {{
    background: {t['accent_soft']};
    border: 1.5px solid {t['accent']};
}}
QLabel#stepPill {{
    background: {t['pill_bg']};
    border: 1px solid {t['border']};
    border-radius: 10px;
    padding: 4px 12px;
    font-size: 8.5pt;
    color: {t['text_muted']};
}}
QLabel#stepPill[state="active"] {{
    background: {t['accent_soft']};
    border-color: {t['accent']};
    color: {t['text']};
    font-weight: 600;
}}
QLabel#stepPill[state="done"] {{
    background: {t['pill_bg']};
    border-color: {t['ok']};
    color: {t['ok']};
}}

QFrame#miniTilePc, QFrame#miniTileTv {{
    background: {t['card']};
    border: 1px solid {t['border']};
    border-radius: 12px;
}}
QFrame#miniTilePc:hover {{
    background: {t['card_hover']};
    border-color: {t['accent']};
}}
QFrame#miniTileTv:hover {{
    background: {t['card_hover']};
    border-color: {t['accent_alt']};
}}
QFrame#miniTilePc[active="true"] {{
    background: {t['accent_soft']};
    border: {tile_pc_active_border};
}}
QFrame#miniTileTv[active="true"] {{
    background: {t['accent_alt_soft']};
    border: {tile_tv_active_border};
}}
QFrame#miniTilePc[focused="true"] {{
    background: {tile_focus_bg};
    border: {tile_focus_border};
}}
QFrame#miniTileTv[focused="true"] {{
    background: {tile_focus_bg};
    border: {tile_tv_focus_border};
}}
QFrame#miniTilePc[active="true"][focused="true"] {{
    background: {t['accent_soft']};
    border: {tile_focus_border};
}}
QFrame#miniTileTv[active="true"][focused="true"] {{
    background: {t['accent_alt_soft']};
    border: {tile_tv_focus_border};
}}

QLabel#tileTitle {{ font-size: {tile_title_pt}; font-weight: 600; color: {t['text']}; background: transparent; }}
QLabel#tileSub {{ font-size: {tile_sub_pt}; color: {t['text_muted']}; background: transparent; }}
QFrame#tilePc[active="true"] QLabel#tileTitle,
QFrame#tileTv[active="true"] QLabel#tileTitle,
QFrame#miniTilePc[active="true"] QLabel#miniTitle,
QFrame#miniTileTv[active="true"] QLabel#miniTitle {{ color: {active_title_col}; }}
QFrame#tilePc[active="true"] QLabel#tileSub,
QFrame#tileTv[active="true"] QLabel#tileSub,
QFrame#miniTilePc[active="true"] QLabel#miniHotkey,
QFrame#miniTileTv[active="true"] QLabel#miniHotkey {{ color: {active_sub_col}; }}
QLabel#hotkeyChip {{
    background: {t['pill_bg']};
    border: 1px solid {t['border']};
    border-radius: 6px;
    padding: 2px 8px;
    font-size: {hotkey_pt};
    color: {t['text_muted']};
}}
QLabel#miniTitle {{ font-size: 9.5pt; font-weight: 600; color: {t['text']}; background: transparent; }}
QLabel#miniHotkey {{ font-size: 8pt; color: {t['text_muted']}; background: transparent; }}

QLineEdit, QComboBox {{
    background: {t['input_bg']};
    border: 1px solid {t['border']};
    border-radius: 8px;
    padding: 7px 10px;
    selection-background-color: {t['accent']};
    color: {t['text']};
}}
QLineEdit:focus, QComboBox:focus {{ border-color: {t['accent']}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: url("{arrow_svg}"); width: 12px; height: 8px; margin-right: 10px; }}
QComboBox QAbstractItemView {{
    background: {t['menu_bg']};
    border: 1px solid {t['border_strong']};
    border-radius: 8px;
    selection-background-color: {t['menu_sel']};
    color: {t['text']};
    padding: 4px;
    outline: none;
}}

QCheckBox {{ spacing: 10px; }}
QCheckBox::indicator {{
    width: 18px; height: 18px;
    border-radius: 5px;
    border: 1px solid {t['border_strong']};
    background: {chk_bg};
}}
QCheckBox::indicator:checked {{
    background: {t['accent']};
    border-color: {t['accent']};
}}

QMenu {{
    background: {t['menu_bg']};
    border: 1px solid {t['border_strong']};
    border-radius: 10px;
    padding: 6px;
    color: {t['text']};
}}
QMenu::item {{ padding: 7px 22px 7px 14px; border-radius: 6px; color: {t['text']}; }}
QMenu::item:selected {{ background: {t['menu_sel']}; }}
QMenu::item:checked {{ font-weight: 600; }}
QMenu::separator {{ height: 1px; background: {t['border']}; margin: 5px 8px; }}
QToolTip {{ background: {t['menu_bg']}; border: 1px solid {t['border_strong']}; color: {t['text']}; padding: 6px; }}
"""
