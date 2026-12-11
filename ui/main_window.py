# -*- coding: utf-8 -*-
"""
Главное окно приложения: кастомный Titlebar (Windows / macOS), Sidebar и 4 страницы контента.
"""
from __future__ import annotations

import threading
import time
import uuid

from PySide6.QtCore import QEvent, QPoint, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox,
                               QDialog, QFrame, QGraphicsDropShadowEffect,
                               QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMainWindow, QMenu, QPushButton, QScrollArea,
                               QStackedWidget, QSystemTrayIcon, QVBoxLayout,
                               QWidget)

import backend
from config import (APP_TITLE, find_profile, format_hotkey, get_profiles,
                    is_autostart, profile_subtitle, save_config, set_autostart)
from core.controller import Bridge, Controller, HotkeyManager
from ui import next_tile_index
from ui.i18n import get_profile_display_name, tr
from ui.icons import draw_vector, get_icon, make_logo_pixmap, make_tray_icon
from ui.themes import THEMES, get_theme


class NoWheelComboBox(QComboBox):
    """Запрещает случайное переключение пунктов колёсиком мыши, пока список закрыт."""

    def wheelEvent(self, e):
        if self.view().isVisible():
            super().wheelEvent(e)
        else:
            e.ignore()


class ProfileTile(QFrame):
    clicked = Signal(str)
    hovered = Signal(str)

    def __init__(self, pid: str, prof: dict):
        super().__init__(objectName="tileTv" if prof.get("kind") in ("tv", "stream") else "tilePc")
        self.pid = pid
        self.prof = prof
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(152)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(10)
        self.main_icon = QLabel()
        self.main_icon.setFixedSize(40, 40)
        self.sub_icon = QLabel()
        self.sub_icon.setFixedSize(26, 26)
        top.addWidget(self.main_icon)
        top.addWidget(self.sub_icon, alignment=Qt.AlignBottom)
        top.addStretch()
        self.hk_chip = QLabel("", objectName="hotkeyChip")
        top.addWidget(self.hk_chip, alignment=Qt.AlignTop)
        lay.addLayout(top)

        lay.addStretch()
        self.title_lbl = QLabel(prof.get("title", "Профиль"), objectName="tileTitle")
        self.title_lbl.setWordWrap(True)
        self.sub_lbl = QLabel("", objectName="tileSub")
        self.sub_lbl.setWordWrap(True)
        lay.addWidget(self.title_lbl)
        lay.addWidget(self.sub_lbl)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit(self.pid)
        super().mousePressEvent(e)

    def enterEvent(self, e):
        self.hovered.emit(self.pid)
        super().enterEvent(e)

    def _apply_console_glow(self, active: bool, focused: bool, theme: dict):
        if (active or focused) and theme.get("is_console"):
            glow = QGraphicsDropShadowEffect(self)
            glow.setBlurRadius(24 if focused else 20)
            glow.setOffset(0, 0)
            glow.setColor(QColor(56, 189, 248, 165 if focused else 125))
            self.setGraphicsEffect(glow)
        else:
            self.setGraphicsEffect(None)

    def set_focused(self, focused: bool, theme: dict):
        self.setProperty("focused", focused)
        self.style().unpolish(self)
        self.style().polish(self)
        self._apply_console_glow(bool(self.property("active")), focused, theme)

    def update_visual(self, prof: dict, active: bool, theme: dict, waiting_text: str = "", lang: str = "ru"):
        self.prof = prof
        self.setProperty("active", active)
        self.style().unpolish(self)
        self.style().polish(self)

        kind = prof.get("kind", "pc")
        is_alt = kind in ("tv", "stream")
        accent = theme["accent_alt"] if is_alt else theme["accent"]
        if active and theme.get("is_light"):
            main_col = "#FFFFFF"
            sub_col = "#CBD5E1"
            self.title_lbl.setStyleSheet("color: #FFFFFF; background: transparent;")
            self.sub_lbl.setStyleSheet("color: #CBD5E1; background: transparent;")
            self.hk_chip.setStyleSheet(
                "background: rgba(255, 255, 255, 0.18); border: 1px solid rgba(255, 255, 255, 0.32); "
                "color: #FFFFFF; border-radius: 6px; padding: 2px 8px;"
            )
        else:
            main_col = accent if active else theme["text"]
            sub_col = accent if active else theme["text_muted"]
            self.title_lbl.setStyleSheet("")
            self.sub_lbl.setStyleSheet("")
            self.hk_chip.setStyleSheet("")

        main_ico = "gamepad" if kind == "stream" else ("tv" if kind == "tv" else "monitor")
        self.main_icon.setPixmap(draw_vector(main_ico, main_col, 36))
        a_icon = prof.get("audio_icon", "monitor" if kind == "stream" else ("tv" if kind == "tv" else "soundbar"))
        self.sub_icon.setPixmap(draw_vector(a_icon, sub_col, 24))
        self.title_lbl.setText(get_profile_display_name(prof, lang))
        if kind == "stream":
            self.hk_chip.setVisible(False)
        else:
            self.hk_chip.setVisible(True)
            self.hk_chip.setText(format_hotkey(prof.get("hotkey", "")))
        audio_kw = prof.get("audio_keyword") or tr(lang, "sub_no_audio")
        self.sub_lbl.setText(waiting_text or f"{profile_subtitle(prof, lang)}  ·  {audio_kw}")
        self._apply_console_glow(active, bool(self.property("focused")), theme)


def make_card(title: str, hint: str = "") -> tuple[QFrame, QVBoxLayout]:
    f = QFrame(objectName="card")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(20, 18, 20, 20)
    lay.setSpacing(12)
    head = QVBoxLayout()
    head.setSpacing(3)
    head.addWidget(QLabel(title, objectName="h2"))
    if hint:
        h = QLabel(hint, objectName="muted")
        h.setWordWrap(True)
        head.addWidget(h)
    lay.addLayout(head)
    return f, lay


class MacTrafficLights(QWidget):
    """Группа цветных кнопок macOS с появлением символов ×, −, + при наведении."""

    def __init__(self, on_close, on_min, on_max):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 10, 0)
        lay.setSpacing(8)

        self.btn_close = QPushButton(objectName="macClose")
        self.btn_close.setToolTip("Скрыть в трей")
        self.btn_close.clicked.connect(on_close)

        self.btn_min = QPushButton(objectName="macMin")
        self.btn_min.setToolTip("Свернуть")
        self.btn_min.clicked.connect(on_min)

        self.btn_max = QPushButton(objectName="macMax")
        self.btn_max.setToolTip("Развернуть / Восстановить")
        self.btn_max.clicked.connect(on_max)

        for b in (self.btn_close, self.btn_min, self.btn_max):
            b.setCursor(Qt.PointingHandCursor)
            lay.addWidget(b)

    def enterEvent(self, e):
        self.btn_close.setText("×")
        self.btn_min.setText("−")
        self.btn_max.setText("+")
        super().enterEvent(e)

    def leaveEvent(self, e):
        for b in (self.btn_close, self.btn_min, self.btn_max):
            b.setText("")
        super().leaveEvent(e)


class WinCloseButton(QPushButton):
    """Кнопка закрытия Windows, меняющая цвет крестика на белый при наведении на красный фон."""

    def __init__(self):
        super().__init__(objectName="winCloseBtn")
        self._normal_color = "#FFFFFF"

    def set_icon_color(self, color: str):
        self._normal_color = color
        self.setIcon(get_icon("win_close", color, 14))

    def enterEvent(self, e):
        self.setIcon(get_icon("win_close", "#FFFFFF", 14))
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.setIcon(get_icon("win_close", self._normal_color, 14))
        super().leaveEvent(e)


def ask_download_adb(parent: QWidget | None, theme: dict) -> bool:
    """Стилизованный диалог подтверждения скачивания ADB с сервера Google."""
    dlg = QDialog(parent, Qt.FramelessWindowHint | Qt.Dialog)
    dlg.setAttribute(Qt.WA_TranslucentBackground)
    dlg.setModal(True)
    dlg.setFixedWidth(440)

    outer = QVBoxLayout(dlg)
    outer.setContentsMargins(0, 0, 0, 0)
    frame = QFrame(objectName="windowFrame")
    outer.addWidget(frame)

    lay = QVBoxLayout(frame)
    lay.setContentsMargins(22, 20, 22, 18)
    lay.setSpacing(14)

    head = QHBoxLayout()
    head.setSpacing(10)
    ico = QLabel()
    ico.setPixmap(draw_vector("adb", theme["accent"], 22))
    head.addWidget(ico)
    head.addWidget(QLabel("Требуется модуль ADB", objectName="h2"), 1)
    lay.addLayout(head)

    msg = QLabel(
        "Модуль ADB не найден. Скачать его автоматически с официального сервера Google (~6 МБ)?",
        objectName="muted",
    )
    msg.setWordWrap(True)
    lay.addWidget(msg)

    btns = QHBoxLayout()
    btns.addStretch()
    no_btn = QPushButton("Отмена")
    no_btn.setCursor(Qt.PointingHandCursor)
    no_btn.clicked.connect(dlg.reject)
    yes_btn = QPushButton("Скачать ADB", objectName="primary")
    yes_btn.setCursor(Qt.PointingHandCursor)
    yes_btn.clicked.connect(dlg.accept)
    btns.addWidget(no_btn)
    btns.addWidget(yes_btn)
    lay.addLayout(btns)

    return dlg.exec() == QDialog.Accepted


AUDIO_AUTO_LABEL = "Не менять (авто)"
VDD_RELEASES_URL = "https://github.com/VirtualDrivers/Virtual-Display-Driver/releases"


def make_beta_badge(theme: dict) -> QLabel:
    b = QLabel("BETA")
    b.setStyleSheet(
        f"background: {theme['accent_soft']}; border: 1px solid {theme['accent_alt']}; "
        f"color: {theme['accent_alt']}; font-weight: 700; font-size: 7.5pt; "
        f"padding: 2px 7px; border-radius: 6px; letter-spacing: 0.6px;"
    )
    return b


def make_stream_info_box(theme: dict, lang: str | None = "ru") -> tuple[QFrame, QLabel, QPushButton, QLabel]:
    """Информационная плашка с подсказкой для Beta-режима стриминга."""
    box = QFrame()
    box.setStyleSheet(
        f"QFrame {{ background: {theme['accent_soft']}; border: 1px solid {theme['accent_alt']}; border-radius: 10px; }}"
    )
    bl = QVBoxLayout(box)
    bl.setContentsMargins(14, 12, 14, 12)
    bl.setSpacing(8)

    head = QHBoxLayout()
    head.setSpacing(8)
    head.addWidget(make_beta_badge(theme))
    t_lbl = QLabel(f"<b>{tr(lang, 'stream_info_title')}</b>")
    t_lbl.setStyleSheet("background: transparent; border: none;")
    head.addWidget(t_lbl, 1)

    dl_btn = QPushButton(tr(lang, "stream_info_dl"), objectName="topBtn")
    dl_btn.setCursor(Qt.PointingHandCursor)
    dl_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(VDD_RELEASES_URL)))
    head.addWidget(dl_btn)
    bl.addLayout(head)

    body = QLabel(tr(lang, "stream_info_body"))
    body.setWordWrap(True)
    body.setStyleSheet(f"background: transparent; border: none; color: {theme['text']}; font-size: 8.8pt;")
    bl.addWidget(body)
    return box, t_lbl, dl_btn, body


def make_tv_guide_box(theme: dict, lang: str | None) -> tuple[QFrame, QLabel, QLabel]:
    """Компактный мини-гайд из 3 пунктов по настройке ADB и Wake-on-LAN на ТВ."""
    box = QFrame()
    box.setStyleSheet(
        f"QFrame {{ background: {theme['pill_bg']}; border: 1px solid {theme['border_strong']}; border-radius: 10px; }}"
    )
    bl = QVBoxLayout(box)
    bl.setContentsMargins(14, 10, 14, 10)
    bl.setSpacing(6)

    t_lbl = QLabel(f"<b>{tr(lang, 'tv_guide_title')}</b>")
    t_lbl.setStyleSheet(f"background: transparent; border: none; color: {theme['text']}; font-size: 9pt;")
    bl.addWidget(t_lbl)

    body = QLabel(tr(lang, "tv_guide_body"))
    body.setWordWrap(True)
    body.setStyleSheet(f"background: transparent; border: none; color: {theme['text_muted']}; font-size: 8.6pt;")
    bl.addWidget(body)
    return box, t_lbl, body


def ask_stream_warning(parent: QWidget | None, cfg: dict, theme: dict, pid: str = "") -> bool:
    """Предупреждение перед отключением физического монитора в режиме стриминга."""
    dlg = QDialog(parent, Qt.FramelessWindowHint | Qt.Dialog)
    dlg.setAttribute(Qt.WA_TranslucentBackground)
    dlg.setModal(True)
    dlg.setFixedWidth(480)

    outer = QVBoxLayout(dlg)
    outer.setContentsMargins(0, 0, 0, 0)
    frame = QFrame(objectName="windowFrame")
    outer.addWidget(frame)

    lay = QVBoxLayout(frame)
    lay.setContentsMargins(24, 22, 24, 20)
    lay.setSpacing(14)

    head = QHBoxLayout()
    head.setSpacing(10)
    ico = QLabel()
    ico.setPixmap(draw_vector("gamepad", theme["accent_alt"], 24))
    head.addWidget(ico)
    head.addWidget(QLabel("Отключение физического монитора", objectName="h2"), 1)
    lay.addLayout(head)

    msg = QLabel(
        "Физический монитор ПК будет отключён для работы виртуального дисплея.",
        objectName="muted",
    )
    msg.setWordWrap(True)
    lay.addWidget(msg)

    hint = QLabel(
        "Монитор ПК автоматически вернётся, как только вы отключите виртуальный дисплей "
        "на портативке (или при выборе любой обычной плитки ПК в окне программы).",
        objectName="muted",
    )
    hint.setWordWrap(True)
    lay.addWidget(hint)

    skip_cb = QCheckBox("Больше не показывать это предупреждение")
    lay.addWidget(skip_cb)

    btns = QHBoxLayout()
    btns.addStretch()
    no_btn = QPushButton("Отмена")
    no_btn.setCursor(Qt.PointingHandCursor)
    no_btn.clicked.connect(dlg.reject)
    yes_btn = QPushButton("Включить режим", objectName="primary")
    yes_btn.setCursor(Qt.PointingHandCursor)
    yes_btn.clicked.connect(dlg.accept)
    btns.addWidget(no_btn)
    btns.addWidget(yes_btn)
    lay.addLayout(btns)

    if dlg.exec() == QDialog.Accepted:
        if skip_cb.isChecked():
            cfg["skip_stream_warning"] = True
            try:
                save_config(cfg)
            except Exception:  # noqa: BLE001
                pass
        return True
    return False


def ask_add_profile(parent: QWidget | None, theme: dict) -> dict | None:
    """Компактное модальное окно добавления новой плитки (профиля)."""
    dlg = QDialog(parent, Qt.FramelessWindowHint | Qt.Dialog)
    dlg.setAttribute(Qt.WA_TranslucentBackground)
    dlg.setModal(True)
    dlg.setFixedWidth(540)

    outer = QVBoxLayout(dlg)
    outer.setContentsMargins(0, 0, 0, 0)
    frame = QFrame(objectName="windowFrame")
    outer.addWidget(frame)

    lay = QVBoxLayout(frame)
    lay.setContentsMargins(24, 20, 24, 20)
    lay.setSpacing(14)

    head = QHBoxLayout()
    head.setSpacing(10)
    ico = QLabel()
    ico.setPixmap(draw_vector("tiles", theme["accent"], 22))
    head.addWidget(ico)
    head.addWidget(QLabel("Новая плитка профиля", objectName="h2"), 1)
    beta_badge = make_beta_badge(theme)
    beta_badge.setVisible(False)
    head.addWidget(beta_badge)
    lay.addLayout(head)

    g = QGridLayout()
    g.setHorizontalSpacing(10)
    g.setVerticalSpacing(10)
    g.setColumnStretch(1, 1)

    title_edit = QLineEdit()
    title_edit.setPlaceholderText("например: Стриминг (Beta)")

    kind_cb = NoWheelComboBox()
    kind_cb.addItem("Монитор (pc)", "pc")
    kind_cb.addItem("ТВ (tv)", "tv")
    kind_cb.addItem("Стриминг / Геймпад (stream) [BETA]", "stream")

    audio_cb = NoWheelComboBox()
    audio_cb.setEditable(True)
    audio_cb.setInsertPolicy(QComboBox.NoInsert)
    audio_cb.lineEdit().setPlaceholderText(AUDIO_AUTO_LABEL)
    audio_cb.addItem(AUDIO_AUTO_LABEL)
    try:
        audio_cb.addItems([n for n, _ in backend.list_active_outputs()])
    except Exception:  # noqa: BLE001
        pass
    audio_cb.setEditText("")

    hk_lbl = QLabel("Горячая клавиша:")
    hk_edit = QLineEdit()
    hk_edit.setPlaceholderText("опционально")

    g.addWidget(QLabel("Название:"), 0, 0)
    g.addWidget(title_edit, 0, 1)
    g.addWidget(QLabel("Тип / Иконка:"), 1, 0)
    g.addWidget(kind_cb, 1, 1)
    g.addWidget(QLabel("Аудиоустройство:"), 2, 0)
    g.addWidget(audio_cb, 2, 1)
    g.addWidget(hk_lbl, 3, 0)
    g.addWidget(hk_edit, 3, 1)
    lay.addLayout(g)

    stream_info_box, _, _, _ = make_stream_info_box(theme)
    stream_info_box.setVisible(False)
    lay.addWidget(stream_info_box)

    def _on_kind_changed():
        is_stream = (kind_cb.currentData() == "stream")
        beta_badge.setVisible(is_stream)
        stream_info_box.setVisible(is_stream)
        hk_lbl.setVisible(not is_stream)
        hk_edit.setVisible(not is_stream)
        if is_stream:
            hk_edit.clear()
            if not audio_cb.currentText().strip():
                audio_cb.setEditText(AUDIO_AUTO_LABEL)
        dlg.adjustSize()

    kind_cb.currentIndexChanged.connect(_on_kind_changed)

    btns = QHBoxLayout()
    btns.addStretch()
    cancel_btn = QPushButton("Отмена")
    cancel_btn.setCursor(Qt.PointingHandCursor)
    cancel_btn.clicked.connect(dlg.reject)
    ok_btn = QPushButton("Добавить", objectName="primary")
    ok_btn.setCursor(Qt.PointingHandCursor)
    ok_btn.clicked.connect(dlg.accept)
    btns.addWidget(cancel_btn)
    btns.addWidget(ok_btn)
    lay.addLayout(btns)

    if dlg.exec() != QDialog.Accepted:
        return None

    title = title_edit.text().strip() or ("Стриминг (Beta)" if kind_cb.currentData() == "stream" else "Новый профиль")
    kind = kind_cb.currentData() or "pc"
    audio_icon = "gamepad" if kind == "stream" else ("tv" if kind == "tv" else "soundbar")
    raw_audio = audio_cb.currentText().strip()
    audio_kw = "" if raw_audio == AUDIO_AUTO_LABEL else raw_audio
    return {
        "id": f"p_{uuid.uuid4().hex[:8]}",
        "title": title,
        "short_title": title[:16],
        "kind": kind,
        "audio_icon": audio_icon,
        "display_mode": "simple",
        "simple_display": "external" if kind in ("tv", "stream") else "internal",
        "topology_data": None,
        "audio_keyword": audio_kw,
        "hotkey": "" if kind == "stream" else hk_edit.text().strip().lower(),
        "steam_big_picture": "open" if kind == "stream" else "none",
    }


class MainWindow(QMainWindow):
    widget_requested = Signal()
    theme_requested = Signal(str)
    settings_saved = Signal()
    wizard_requested = Signal()
    language_changed = Signal(str)
    tv_scan_done = Signal(list)
    hdmi_scan_done = Signal(dict)
    adb_dl_progress = Signal(int)
    adb_dl_done = Signal(bool, str, str)

    def __init__(self, cfg: dict, ctrl: Controller, hotkeys: HotkeyManager, bridge: Bridge):
        super().__init__()
        self.cfg, self.ctrl, self.hk, self.bridge = cfg, ctrl, hotkeys, bridge
        self._really_quit = False
        self._tray_hint_shown = False
        self._drag_pos: QPoint | None = None
        self._theme = get_theme(cfg.get("theme"))
        self._topology_cache: dict[str, dict | None] = {}
        self._last_displays: list[dict] = []

        self.setWindowTitle(APP_TITLE)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(900, 620)
        self.setMinimumSize(780, 540)

        self.frame = QFrame(objectName="windowFrame")
        self.setCentralWidget(self.frame)

        root_lay = QVBoxLayout(self.frame)
        root_lay.setContentsMargins(0, 0, 0, 0)
        root_lay.setSpacing(0)

        # ── Верхняя панель (Titlebar 44px) ──
        self.titlebar = QWidget(objectName="titlebar")
        self.titlebar.setFixedHeight(44)
        tb = QHBoxLayout(self.titlebar)
        tb.setContentsMargins(16, 0, 14, 0)
        tb.setSpacing(8)

        self.mac_controls = MacTrafficLights(self.hide_to_tray, self.showMinimized, self._toggle_maximize)
        tb.addWidget(self.mac_controls)

        self.badge_wrap = QFrame()
        b_lay = QHBoxLayout(self.badge_wrap)
        b_lay.setContentsMargins(0, 0, 0, 0)
        b_lay.setSpacing(6)
        self.badge_dot = QLabel()
        self.badge_dot.setFixedSize(8, 8)
        self.badge_lbl = QLabel("Режим не выбран", objectName="badge")
        b_lay.addWidget(self.badge_dot)
        b_lay.addWidget(self.badge_lbl)
        tb.addWidget(self.badge_wrap)

        tb.addStretch()

        self.widget_btn = QPushButton("  Виджет", objectName="topBtn")
        self.widget_btn.setCursor(Qt.PointingHandCursor)
        self.widget_btn.clicked.connect(self.widget_requested.emit)
        tb.addWidget(self.widget_btn)

        self.theme_btn = QPushButton("  Тема", objectName="topBtn")
        self.theme_btn.setCursor(Qt.PointingHandCursor)
        self.theme_btn.clicked.connect(self._open_theme_menu)
        tb.addWidget(self.theme_btn)

        self.win_controls = QWidget()
        wc_lay = QHBoxLayout(self.win_controls)
        wc_lay.setContentsMargins(6, 0, 0, 0)
        wc_lay.setSpacing(2)

        self.win_min_btn = QPushButton(objectName="winBtn")
        self.win_min_btn.setToolTip("Свернуть")
        self.win_min_btn.setCursor(Qt.PointingHandCursor)
        self.win_min_btn.clicked.connect(self.showMinimized)

        self.win_max_btn = QPushButton(objectName="winBtn")
        self.win_max_btn.setToolTip("Развернуть / Восстановить")
        self.win_max_btn.setCursor(Qt.PointingHandCursor)
        self.win_max_btn.clicked.connect(self._toggle_maximize)

        self.win_close_btn = WinCloseButton()
        self.win_close_btn.setToolTip("Скрыть в трей")
        self.win_close_btn.setCursor(Qt.PointingHandCursor)
        self.win_close_btn.clicked.connect(self.hide_to_tray)

        for b in (self.win_min_btn, self.win_max_btn, self.win_close_btn):
            wc_lay.addWidget(b)
        tb.addWidget(self.win_controls)

        root_lay.addWidget(self.titlebar)

        # ── Основная двухколоночная область ──
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        self.sidebar = QFrame(objectName="sidebar")
        self.sidebar.setFixedWidth(210)
        sb = QVBoxLayout(self.sidebar)
        sb.setContentsMargins(14, 18, 14, 16)
        sb.setSpacing(14)

        logo_row = QHBoxLayout()
        logo_row.setSpacing(10)
        self.logo_lbl = QLabel()
        self.logo_lbl.setFixedSize(28, 28)
        logo_row.addWidget(self.logo_lbl)
        logo_row.addWidget(QLabel("SceneShift", objectName="appTitle"))
        logo_row.addStretch()
        sb.addLayout(logo_row)

        self.nav_title_lbl = QLabel(tr(cfg.get("language"), "nav_title"), objectName="navSection")
        sb.addWidget(self.nav_title_lbl)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons: list[tuple[str, QPushButton]] = []
        nav_items = [
            ("tiles", "nav_tiles"),
            ("devices", "nav_devices"),
            ("hotkeys", "nav_hotkeys"),
            ("settings", "nav_settings"),
        ]
        nav_lay = QVBoxLayout()
        nav_lay.setSpacing(5)
        for idx, (icon_name, t_key) in enumerate(nav_items):
            btn = QPushButton(tr(cfg.get("language"), t_key), objectName="navBtn")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            if idx == 0:
                btn.setChecked(True)
            btn.clicked.connect(lambda _=False, i=idx: self._switch_page(i))
            self.nav_group.addButton(btn, idx)
            nav_lay.addWidget(btn)
            self.nav_buttons.append((icon_name, btn))
        sb.addLayout(nav_lay)

        sb.addStretch()

        svv_ok = bool(backend.soundvolumeview_path())
        adb_ok = bool(backend.adb_path())
        self.sb_info = QLabel(
            f"Аудио: {'SoundVolumeView' if svv_ok else 'pycaw'}\n"
            f"ADB: {'найден' if adb_ok else 'не найден'}",
            objectName="sidebarStatus",
        )
        sb.addWidget(self.sb_info)
        body.addWidget(self.sidebar)

        right_wrap = QWidget(objectName="contentArea")
        right_lay = QVBoxLayout(right_wrap)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.setSpacing(0)

        self.wait_banner = QFrame(objectName="card")
        self.wait_banner.setVisible(False)
        wb_lay = QHBoxLayout(self.wait_banner)
        wb_lay.setContentsMargins(18, 10, 18, 10)
        wb_lay.setSpacing(12)
        self.wait_banner_lbl = QLabel(
            "⏳ Ожидание виртуального экрана... Запустите стрим с виртуальным дисплеем на портативке"
        )
        self.wait_banner_lbl.setWordWrap(True)
        self.wait_cancel_btn = QPushButton("Отмена", objectName="primary")
        self.wait_cancel_btn.setCursor(Qt.PointingHandCursor)
        self.wait_cancel_btn.clicked.connect(self.ctrl.return_to_desktop)
        wb_lay.addWidget(self.wait_banner_lbl, 1)
        wb_lay.addWidget(self.wait_cancel_btn)
        wb_wrap = QWidget()
        wb_wrap_lay = QVBoxLayout(wb_wrap)
        wb_wrap_lay.setContentsMargins(24, 14, 24, 0)
        wb_wrap_lay.setSpacing(0)
        wb_wrap_lay.addWidget(self.wait_banner)
        self.wait_banner_wrap = wb_wrap
        self.wait_banner_wrap.setVisible(False)
        right_lay.addWidget(self.wait_banner_wrap)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_tiles_page())
        self.stack.addWidget(self._build_devices_page())
        self.stack.addWidget(self._build_hotkeys_page())
        self.stack.addWidget(self._build_settings_page())
        right_lay.addWidget(self.stack, 1)

        self.footer = QWidget()
        fl = QHBoxLayout(self.footer)
        fl.setContentsMargins(24, 8, 24, 18)
        self.status = QLabel("", objectName="status")
        self.status.setWordWrap(True)
        fl.addWidget(self.status, 1)
        self.save_btn = QPushButton("  Сохранить конфигурацию", objectName="primary")
        self.save_btn.setCursor(Qt.PointingHandCursor)
        self.save_btn.clicked.connect(self.save)
        fl.addWidget(self.save_btn)
        self.footer.setVisible(False)
        right_lay.addWidget(self.footer)

        body.addWidget(right_wrap, 1)
        root_lay.addLayout(body, 1)

        self._tv_wait_pid = ""
        bridge.hotkey_recorded.connect(self.on_recorded)
        bridge.status.connect(self.status.setText)
        bridge.virtual_wait_changed.connect(self._on_virtual_wait_changed)
        bridge.tv_wait_changed.connect(self._on_tv_wait_changed)
        bridge.tv_mac_discovered.connect(
            lambda mac: self.tv_mac_edit.setText(mac) if not self.tv_mac_edit.text().strip() else None
        )
        ctrl.profile_changed.connect(self.on_profile_changed)
        self.tv_scan_done.connect(self._on_tv_scan_done)
        self.hdmi_scan_done.connect(self._on_hdmi_scan_done)
        self.adb_dl_progress.connect(self._on_adb_dl_progress)
        self.adb_dl_done.connect(self._on_adb_dl_done)

        self.load_into_ui()
        self.refresh_devices(silent=True)
        self.apply_theme(cfg.get("theme", "midnight"))
        last = cfg.get("last_profile", "")
        if last and find_profile(cfg, last):
            self.on_profile_changed(last)

    # ── Страницы ──────────────────────────────────────────────────────────
    def _build_tiles_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(16)

        top = QHBoxLayout()
        head = QVBoxLayout()
        head.setSpacing(4)
        self.tiles_title_lbl = QLabel(tr(self.cfg.get("language"), "page_tiles_title"), objectName="pageTitle")
        self.tiles_sub_lbl = QLabel(tr(self.cfg.get("language"), "page_tiles_sub"), objectName="muted")
        head.addWidget(self.tiles_title_lbl)
        head.addWidget(self.tiles_sub_lbl)
        top.addLayout(head, 1)

        self.add_tile_btn = QPushButton(tr(self.cfg.get("language"), "btn_add_tile"), objectName="topBtn")
        self.add_tile_btn.setCursor(Qt.PointingHandCursor)
        self.add_tile_btn.clicked.connect(self._on_add_tile)
        top.addWidget(self.add_tile_btn, alignment=Qt.AlignTop)
        lay.addLayout(top)

        self.tiles_wrap = QWidget()
        self.tiles_wrap.setFocusPolicy(Qt.StrongFocus)
        self.tiles_wrap.installEventFilter(self)
        self.tiles_grid = QGridLayout(self.tiles_wrap)
        self.tiles_grid.setContentsMargins(0, 0, 4, 0)
        self.tiles_grid.setSpacing(14)
        self.tiles: dict[str, ProfileTile] = {}
        self.focused_tile_index = 0
        self._tile_cols = 2
        self._rebuild_tiles()

        self.tiles_scroll = self._wrap_scroll(self.tiles_wrap)
        self.tiles_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        lay.addWidget(self.tiles_scroll, 1)
        return page

    def _rebuild_tiles(self):
        while self.tiles_grid.count():
            item = self.tiles_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.tiles.clear()

        profiles = get_profiles(self.cfg)
        self._tile_cols = 2
        min_h = 152 if len(profiles) <= 4 else 128
        for i, prof in enumerate(profiles):
            pid = prof["id"]
            tile = ProfileTile(pid, prof)
            tile.setMinimumHeight(min_h)
            tile.clicked.connect(self.ctrl.activate)
            tile.hovered.connect(self._on_tile_hovered)
            self.tiles_grid.addWidget(tile, i // self._tile_cols, i % self._tile_cols)
            self.tiles[pid] = tile
        self._sync_tile_focus()

    def _on_tile_hovered(self, pid: str):
        ids = list(self.tiles.keys())
        if pid in ids:
            self.focused_tile_index = ids.index(pid)
            self._sync_tile_focus()

    def _sync_tile_focus(self):
        ids = list(self.tiles.keys())
        for i, pid in enumerate(ids):
            self.tiles[pid].set_focused(i == self.focused_tile_index, self._theme)

    def _focus_tiles_grid(self, prefer_active: bool = True):
        ids = list(self.tiles.keys())
        if not ids:
            self.focused_tile_index = -1
            return
        if prefer_active:
            last = self.cfg.get("last_profile", "")
            self.focused_tile_index = ids.index(last) if last in ids else 0
        elif self.focused_tile_index < 0 or self.focused_tile_index >= len(ids):
            self.focused_tile_index = 0
        self._sync_tile_focus()
        if self.stack.currentIndex() == 0:
            self.tiles_wrap.setFocus(Qt.OtherFocusReason)

    def _handle_tile_key(self, e) -> bool:
        if self.stack.currentIndex() != 0:
            return False
        fw = QApplication.focusWidget()
        if isinstance(fw, (QLineEdit, QComboBox)):
            return False
        ids = list(self.tiles.keys())
        key = e.key()
        if key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
            nxt = next_tile_index(self.focused_tile_index, len(ids), self._tile_cols, key)
            if nxt is not None:
                self.focused_tile_index = nxt
                self._sync_tile_focus()
                self.tiles_scroll.ensureWidgetVisible(self.tiles[ids[nxt]], 10, 16)
                return True
        elif key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            if 0 <= self.focused_tile_index < len(ids):
                self.ctrl.activate(ids[self.focused_tile_index])
                return True
        elif key == Qt.Key_Escape:
            if self.focused_tile_index >= 0:
                self.focused_tile_index = -1
                self._sync_tile_focus()
            else:
                self.hide_to_tray()
            return True
        return False

    def eventFilter(self, obj, e):
        if obj is self.tiles_wrap and e.type() == QEvent.KeyPress:
            if self._handle_tile_key(e):
                return True
        return super().eventFilter(obj, e)

    def keyPressEvent(self, e):
        if self._handle_tile_key(e):
            return
        super().keyPressEvent(e)

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, lambda: self._focus_tiles_grid(prefer_active=True))

    def _wrap_scroll(self, inner: QWidget) -> QScrollArea:
        sa = QScrollArea()
        sa.setFrameShape(QFrame.NoFrame)
        sa.setWidgetResizable(True)
        sa.setStyleSheet("background: transparent;")
        sa.viewport().setStyleSheet("background: transparent;")
        inner.setStyleSheet("background: transparent;")
        sa.setWidget(inner)
        return sa

    def _build_devices_page(self) -> QScrollArea:
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(24, 22, 24, 12)
        lay.setSpacing(14)

        top_row = QHBoxLayout()
        self.devices_title_lbl = QLabel(tr(self.cfg.get("language"), "page_devices_title"), objectName="pageTitle")
        top_row.addWidget(self.devices_title_lbl)
        top_row.addStretch()
        self.refresh_btn = QPushButton(tr(self.cfg.get("language"), "btn_refresh"))
        self.refresh_btn.setCursor(Qt.PointingHandCursor)
        self.refresh_btn.clicked.connect(lambda: self.refresh_devices(silent=False))
        top_row.addWidget(self.refresh_btn)
        lay.addLayout(top_row)

        self.displays_lbl = QLabel("Подключенные экраны: загрузка…", objectName="muted")
        self.displays_lbl.setWordWrap(True)
        lay.addWidget(self.displays_lbl)

        self.editors_box = QVBoxLayout()
        self.editors_box.setSpacing(14)
        lay.addLayout(self.editors_box)

        self.profile_editors: dict[str, dict] = {}
        self._rebuild_profile_editors()

        lay.addStretch()
        return self._wrap_scroll(inner)

    def _rebuild_profile_editors(self):
        while self.editors_box.count():
            item = self.editors_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.profile_editors.clear()

        profiles = get_profiles(self.cfg)
        for prof in profiles:
            pid = prof["id"]
            c = QFrame(objectName="card")
            cl = QVBoxLayout(c)
            cl.setContentsMargins(20, 16, 20, 18)
            cl.setSpacing(12)

            chead = QHBoxLayout()
            chead.setSpacing(8)
            head_lbl = QLabel(get_profile_display_name(prof, self.cfg.get("language")), objectName="h2")
            chead.addWidget(head_lbl, 1)
            beta_badge = make_beta_badge(self._theme)
            beta_badge.setVisible(prof.get("kind") == "stream")
            chead.addWidget(beta_badge)
            if len(profiles) > 1:
                del_btn = QPushButton("✕")
                del_btn.setToolTip("Удалить этот профиль")
                del_btn.setFixedSize(28, 26)
                del_btn.setCursor(Qt.PointingHandCursor)
                del_btn.clicked.connect(lambda _=False, x=pid: self._delete_profile(x))
                chead.addWidget(del_btn)
            cl.addLayout(chead)

            g = QGridLayout()
            g.setHorizontalSpacing(12)
            g.setVerticalSpacing(10)
            g.setColumnStretch(1, 1)
            g.setColumnStretch(3, 1)

            lang = self.cfg.get("language", "ru")
            title_edit = QLineEdit()
            title_edit.setPlaceholderText(tr(lang, "ph_tile_title"))

            audio_cb = NoWheelComboBox()
            audio_cb.setEditable(True)
            audio_cb.setInsertPolicy(QComboBox.NoInsert)
            audio_cb.lineEdit().setPlaceholderText(tr(lang, "ph_audio_kw"))

            disp_mode_cb = NoWheelComboBox()
            disp_mode_cb.addItem(tr(lang, "dm_simple_int"), "simple:internal")
            disp_mode_cb.addItem(tr(lang, "dm_simple_ext"), "simple:external")
            disp_mode_cb.addItem(tr(lang, "dm_topology"), "topology")
            disp_mode_cb.addItem(tr(lang, "dm_none"), "none")

            capture_btn = QPushButton(tr(lang, "btn_save_layout"))
            capture_btn.setCursor(Qt.PointingHandCursor)
            capture_btn.clicked.connect(lambda _=False, x=pid: self._capture_topology_for(x))

            topo_lbl = QLabel("", objectName="muted")

            steam_cb = NoWheelComboBox()
            steam_cb.addItem(tr(lang, "steam_none"), "none")
            steam_cb.addItem(tr(lang, "steam_open"), "open")
            steam_cb.addItem(tr(lang, "steam_close"), "close")

            kind_cb = NoWheelComboBox()
            kind_cb.addItem(tr(lang, "kind_pc"), "pc")
            kind_cb.addItem(tr(lang, "kind_tv"), "tv")
            kind_cb.addItem(tr(lang, "kind_stream"), "stream")

            lbl_name = QLabel(tr(lang, "lbl_prof_name"))
            lbl_audio = QLabel(tr(lang, "lbl_prof_audio"))
            lbl_disp = QLabel(tr(lang, "lbl_prof_displays"))
            lbl_steam = QLabel(tr(lang, "lbl_prof_steam"))
            lbl_type = QLabel(tr(lang, "lbl_prof_type"))

            g.addWidget(lbl_name, 0, 0)
            g.addWidget(title_edit, 0, 1)
            g.addWidget(lbl_audio, 0, 2)
            g.addWidget(audio_cb, 0, 3)

            g.addWidget(lbl_disp, 1, 0)
            disp_row = QHBoxLayout()
            disp_row.setSpacing(8)
            disp_row.addWidget(disp_mode_cb, 1)
            disp_row.addWidget(capture_btn)
            g.addLayout(disp_row, 1, 1, 1, 3)

            g.addWidget(lbl_steam, 2, 0)
            g.addWidget(steam_cb, 2, 1)
            g.addWidget(lbl_type, 2, 2)
            g.addWidget(kind_cb, 2, 3)

            g.addWidget(topo_lbl, 3, 1, 1, 3)

            cl.addLayout(g)

            stream_info_box, stream_info_t, stream_info_dl, stream_info_b = make_stream_info_box(
                self._theme, self.cfg.get("language")
            )
            stream_info_box.setVisible(prof.get("kind") == "stream")
            cl.addWidget(stream_info_box)

            tv_guide_box, tv_guide_t, tv_guide_b = make_tv_guide_box(self._theme, self.cfg.get("language"))
            tv_guide_box.setVisible(prof.get("kind") == "tv")
            cl.addWidget(tv_guide_box)

            def _sync_stream_editor(_idx=0, x=pid):
                ed = self.profile_editors.get(x)
                if not ed:
                    return
                k_val = ed["kind"].currentData()
                is_s = (k_val == "stream")
                is_tv = (k_val == "tv")
                ed["beta_badge"].setVisible(is_s)
                ed["stream_info"].setVisible(is_s)
                ed["tv_guide"].setVisible(is_tv)
                ed["disp_mode"].setEnabled(not is_s)
                ed["capture_btn"].setEnabled(not is_s)
                ed["topo_lbl"].setVisible(not is_s)
                if is_s:
                    ed["disp_mode"].setToolTip("Для режима стриминга виртуальный экран выбирается автоматически")
                else:
                    ed["disp_mode"].setToolTip("")

            kind_cb.currentIndexChanged.connect(_sync_stream_editor)
            self.editors_box.addWidget(c)

            self.profile_editors[pid] = {
                "head_lbl": head_lbl,
                "title": title_edit,
                "audio": audio_cb,
                "disp_mode": disp_mode_cb,
                "capture_btn": capture_btn,
                "topo_lbl": topo_lbl,
                "steam": steam_cb,
                "kind": kind_cb,
                "lbl_name": lbl_name,
                "lbl_audio": lbl_audio,
                "lbl_disp": lbl_disp,
                "lbl_steam": lbl_steam,
                "lbl_type": lbl_type,
                "beta_badge": beta_badge,
                "stream_info": stream_info_box,
                "stream_info_t": stream_info_t,
                "stream_info_dl": stream_info_dl,
                "stream_info_b": stream_info_b,
                "tv_guide": tv_guide_box,
                "tv_guide_t": tv_guide_t,
                "tv_guide_b": tv_guide_b,
            }
            _sync_stream_editor()

    def _build_hotkeys_page(self) -> QScrollArea:
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(24, 22, 24, 12)
        lay.setSpacing(16)

        self.hk_title_lbl = QLabel(tr(self.cfg.get("language"), "page_hotkeys_title"), objectName="pageTitle")
        lay.addWidget(self.hk_title_lbl)

        c, cl = make_card(
            tr(self.cfg.get("language"), "card_hk"),
            tr(self.cfg.get("language"), "card_hk_hint"),
        )
        hk_labels = c.findChildren(QLabel)
        self.hk_card_title = hk_labels[0] if len(hk_labels) > 0 else None
        self.hk_card_hint = hk_labels[1] if len(hk_labels) > 1 else None
        self.hk_grid = QGridLayout()
        self.hk_grid.setHorizontalSpacing(12)
        self.hk_grid.setVerticalSpacing(12)
        self.hk_grid.setColumnStretch(1, 1)
        self.hk_edits: dict[str, QLineEdit] = {}
        self.hk_buttons: dict[str, QPushButton] = {}
        self.hk_labels: dict[str, QLabel] = {}
        self._rebuild_hotkey_rows()
        cl.addLayout(self.hk_grid)

        lay.addWidget(c)
        lay.addStretch()
        return self._wrap_scroll(inner)

    def _rebuild_hotkey_rows(self):
        while self.hk_grid.count():
            item = self.hk_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.hk_edits.clear()
        self.hk_buttons.clear()
        self.hk_labels.clear()
        lang = self.cfg.get("language", "ru")
        row_idx = 0
        for prof in get_profiles(self.cfg):
            if prof.get("kind") == "stream":
                continue
            pid = prof["id"]
            p_lbl = QLabel(get_profile_display_name(prof, lang))
            self.hk_grid.addWidget(p_lbl, row_idx, 0)
            self.hk_labels[pid] = p_lbl
            e = QLineEdit()
            e.setMinimumWidth(175)
            e.setPlaceholderText(tr(self.cfg.get("language"), "ph_hk"))
            self.hk_grid.addWidget(e, row_idx, 1)
            b = QPushButton(tr(self.cfg.get("language"), "btn_record"), objectName="record")
            b.setFixedWidth(124)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, s=pid: self.start_record(s))
            self.hk_grid.addWidget(b, row_idx, 2)
            self.hk_edits[pid] = e
            self.hk_buttons[pid] = b
            row_idx += 1

    def _build_settings_page(self) -> QScrollArea:
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(24, 22, 24, 12)
        lay.setSpacing(16)

        self.settings_title_lbl = QLabel(tr(self.cfg.get("language"), "page_settings_title"), objectName="pageTitle")
        lay.addWidget(self.settings_title_lbl)

        lang = self.cfg.get("language", "ru")
        c1, cl1 = make_card(tr(lang, "card_sys"))
        c1_labels = c1.findChildren(QLabel)
        self.sys_card_title = c1_labels[0] if c1_labels else None
        self.autostart_cb = QCheckBox(tr(lang, "lbl_autostart"))
        self.swap_cb = QCheckBox(tr(lang, "lbl_swap"))
        self.swap_cb.toggled.connect(lambda v: self.cfg.__setitem__("swap_displays", v))
        self.widget_lock_cb = QCheckBox(tr(lang, "lbl_widget_lock"))
        self.widget_hide_cb = QCheckBox(tr(lang, "lbl_widget_hide"))
        self.stream_warn_cb = QCheckBox(tr(lang, "lbl_stream_warn"))

        lang_row = QHBoxLayout()
        self.lang_lbl = QLabel(tr(lang, "lbl_lang"))
        lang_row.addWidget(self.lang_lbl)
        self.lang_cb = NoWheelComboBox()
        self.lang_cb.addItem("Русский", "ru")
        self.lang_cb.addItem("English", "en")
        self.lang_cb.currentIndexChanged.connect(self._on_lang_changed)
        lang_row.addWidget(self.lang_cb, 1)

        wc_row = QHBoxLayout()
        self.win_ctrl_lbl = QLabel(tr(lang, "lbl_win_ctrl"))
        wc_row.addWidget(self.win_ctrl_lbl)
        self.win_controls_cb = NoWheelComboBox()
        self.win_controls_cb.addItem(tr(lang, "wc_right"), "windows")
        self.win_controls_cb.addItem(tr(lang, "wc_left"), "macos")
        self.win_controls_cb.currentIndexChanged.connect(self._on_win_controls_changed)
        wc_row.addWidget(self.win_controls_cb, 1)

        th_row = QHBoxLayout()
        self.theme_lbl = QLabel(tr(lang, "lbl_theme"))
        th_row.addWidget(self.theme_lbl)
        self.theme_cb = NoWheelComboBox()
        for tid, data in THEMES.items():
            self.theme_cb.addItem(data["name"], tid)
        self.theme_cb.currentIndexChanged.connect(self._on_theme_combo_changed)
        th_row.addWidget(self.theme_cb, 1)

        w_row = QHBoxLayout()
        self.widget_mode_lbl = QLabel(tr(lang, "lbl_widget_mode"))
        w_row.addWidget(self.widget_mode_lbl)
        self.widget_mode_cb = NoWheelComboBox()
        self.widget_mode_cb.addItem(tr(lang, "wm_popup"), "popup")
        self.widget_mode_cb.addItem(tr(lang, "wm_desktop"), "desktop")
        self.widget_mode_cb.addItem(tr(lang, "wm_off"), "off")
        w_row.addWidget(self.widget_mode_cb, 1)

        cl1.addWidget(self.autostart_cb)
        cl1.addWidget(self.swap_cb)
        cl1.addWidget(self.stream_warn_cb)
        cl1.addLayout(lang_row)
        cl1.addLayout(th_row)
        cl1.addLayout(wc_row)
        cl1.addLayout(w_row)
        cl1.addWidget(self.widget_lock_cb)
        cl1.addWidget(self.widget_hide_cb)

        self.wizard_btn = QPushButton(tr(lang, "btn_wizard"))
        self.wizard_btn.setCursor(Qt.PointingHandCursor)
        self.wizard_btn.clicked.connect(self.wizard_requested.emit)
        cl1.addWidget(self.wizard_btn, alignment=Qt.AlignLeft)
        lay.addWidget(c1)

        # Карточка ТВ (ADB + WoL + HDMI)
        c2, cl2 = make_card(tr(lang, "card_tv"), tr(lang, "card_tv_hint"))
        c2_labels = c2.findChildren(QLabel)
        self.tv_card_title = c2_labels[0] if len(c2_labels) > 0 else None
        self.tv_card_hint = c2_labels[1] if len(c2_labels) > 1 else None
        g2 = QGridLayout()
        g2.setHorizontalSpacing(10)
        g2.setVerticalSpacing(10)
        g2.setColumnStretch(1, 1)

        self.tv_ip_lbl = QLabel(tr(lang, "lbl_tv_ip"))
        g2.addWidget(self.tv_ip_lbl, 0, 0)
        self.adb_ip_cb = NoWheelComboBox()
        self.adb_ip_cb.setEditable(True)
        self.adb_ip_cb.setInsertPolicy(QComboBox.NoInsert)
        self.adb_ip_cb.setMinimumWidth(160)
        self.adb_ip_cb.lineEdit().setPlaceholderText(tr(lang, "ph_tv_ip"))
        g2.addWidget(self.adb_ip_cb, 0, 1)

        self.scan_tv_btn = QPushButton(tr(lang, "btn_scan_tv"))
        self.scan_tv_btn.setFixedWidth(166)
        self.scan_tv_btn.setCursor(Qt.PointingHandCursor)
        self.scan_tv_btn.clicked.connect(self.scan_tv_network)
        g2.addWidget(self.scan_tv_btn, 0, 2)

        self.tv_mac_lbl = QLabel(tr(lang, "lbl_tv_mac"))
        g2.addWidget(self.tv_mac_lbl, 1, 0)
        self.tv_mac_edit = QLineEdit()
        self.tv_mac_edit.setPlaceholderText(tr(lang, "ph_tv_mac"))
        g2.addWidget(self.tv_mac_edit, 1, 1)

        self.adb_test_btn = QPushButton(tr(lang, "btn_test_adb"))
        self.adb_test_btn.setFixedWidth(166)
        self.adb_test_btn.setCursor(Qt.PointingHandCursor)
        self.adb_test_btn.clicked.connect(self.test_adb)
        g2.addWidget(self.adb_test_btn, 1, 2)

        self.tv_hdmi_lbl = QLabel(tr(lang, "lbl_tv_hdmi"))
        g2.addWidget(self.tv_hdmi_lbl, 2, 0)
        self.hdmi_cb = NoWheelComboBox()
        self.hdmi_cb.setEditable(True)
        self.hdmi_cb.setInsertPolicy(QComboBox.NoInsert)
        self.hdmi_cb.setMinimumWidth(160)
        g2.addWidget(self.hdmi_cb, 2, 1)

        self.scan_hdmi_btn = QPushButton(tr(lang, "btn_scan_hdmi"))
        self.scan_hdmi_btn.setFixedWidth(166)
        self.scan_hdmi_btn.setCursor(Qt.PointingHandCursor)
        self.scan_hdmi_btn.clicked.connect(self.scan_hdmi_ports)
        g2.addWidget(self.scan_hdmi_btn, 2, 2)

        cl2.addLayout(g2)

        self.adb_hdmi1_cb = QCheckBox(tr(lang, "lbl_adb_hdmi1"))
        cl2.addWidget(self.adb_hdmi1_cb)

        self.tv_card_guide, self.tv_card_guide_t, self.tv_card_guide_b = make_tv_guide_box(
            self._theme, lang
        )
        cl2.addWidget(self.tv_card_guide)

        # Сворачиваемая мини-инструкция по ADB
        self.adb_help_btn = QPushButton(tr(lang, "btn_adb_help_closed"), objectName="topBtn")
        self.adb_help_btn.setCursor(Qt.PointingHandCursor)
        self.adb_help_btn.clicked.connect(self._toggle_adb_help)
        cl2.addWidget(self.adb_help_btn, alignment=Qt.AlignLeft)

        self.adb_help_lbl = QLabel(tr(lang, "lbl_adb_help"), objectName="muted")
        self.adb_help_lbl.setWordWrap(True)
        self.adb_help_lbl.setVisible(False)
        cl2.addWidget(self.adb_help_lbl)

        adb_row = QHBoxLayout()
        adb_row.setSpacing(10)
        self.adb_status_lbl = QLabel("", objectName="muted")
        self.adb_status_lbl.setWordWrap(True)
        adb_row.addWidget(self.adb_status_lbl, 1)

        self.dl_adb_btn = QPushButton("⬇  Скачать ADB")
        self.dl_adb_btn.setCursor(Qt.PointingHandCursor)
        self.dl_adb_btn.clicked.connect(lambda: self._start_adb_download(""))
        adb_row.addWidget(self.dl_adb_btn)
        cl2.addLayout(adb_row)
        self._refresh_adb_status()
        lay.addWidget(c2)

        lay.addStretch()
        return self._wrap_scroll(inner)

    # ── Добавление и удаление профилей ────────────────────────────────────
    def _on_add_tile(self):
        new_prof = ask_add_profile(self, self._theme)
        if not new_prof:
            return
        profs = list(get_profiles(self.cfg))
        profs.append(new_prof)
        self.cfg["profiles"] = profs
        save_config(self.cfg)
        self.reload_all_from_config()
        self.settings_saved.emit()
        self.hk.register(get_profiles(self.cfg))
        self.bridge.osd.emit("Профиль добавлен", new_prof["title"], "ok")

    def _delete_profile(self, pid: str):
        profs = list(get_profiles(self.cfg))
        if len(profs) <= 1:
            self.status.setText("Нельзя удалить последний профиль")
            return
        self.cfg["profiles"] = [p for p in profs if p.get("id") != pid]
        if self.cfg.get("last_profile") == pid:
            self.cfg["last_profile"] = ""
        save_config(self.cfg)
        self.reload_all_from_config()
        self.settings_saved.emit()
        self.hk.register(get_profiles(self.cfg))
        self.status.setText("Профиль удалён")

    # ── Навигация и тема ──────────────────────────────────────────────────
    def _switch_page(self, idx: int):
        self.stack.setCurrentIndex(idx)
        self.footer.setVisible(idx != 0)
        t = self._theme
        for icon_name, btn in self.nav_buttons:
            col = t["text"] if btn.isChecked() else t["text_muted"]
            btn.setIcon(get_icon(icon_name, col, 16))
        if idx == 0:
            self._focus_tiles_grid(prefer_active=False)

    def _toggle_adb_help(self):
        lang = self.cfg.get("language", "ru")
        vis = not self.adb_help_lbl.isVisible()
        self.adb_help_lbl.setVisible(vis)
        self.adb_help_btn.setText(tr(lang, "btn_adb_help_open" if vis else "btn_adb_help_closed"))

    def _open_theme_menu(self):
        menu = QMenu(self)
        cur = self.cfg.get("theme", "midnight")
        for tid, data in THEMES.items():
            act = menu.addAction(data["name"])
            act.setCheckable(True)
            act.setChecked(tid == cur)
            act.triggered.connect(lambda _=False, t=tid: self.theme_requested.emit(t))
        pos = self.theme_btn.mapToGlobal(QPoint(0, self.theme_btn.height() + 4))
        menu.exec(pos)

    def _on_theme_combo_changed(self):
        tid = self.theme_cb.currentData()
        if tid and tid != self.cfg.get("theme"):
            self.theme_requested.emit(tid)

    def apply_theme(self, theme_id: str):
        t = get_theme(theme_id)
        self._theme = t
        if hasattr(self, "theme_cb"):
            resolved = next((k for k, v in THEMES.items() if v is t), "midnight")
            t_idx = self.theme_cb.findData(resolved)
            if t_idx >= 0:
                self.theme_cb.blockSignals(True)
                self.theme_cb.setCurrentIndex(t_idx)
                self.theme_cb.blockSignals(False)
        self.setWindowIcon(make_tray_icon("pc", t))
        self.logo_lbl.setPixmap(make_logo_pixmap(t, 28))

        self.widget_btn.setIcon(get_icon("widget", t["text"], 15))
        self.theme_btn.setIcon(get_icon("theme", t["text"], 15))
        self.win_min_btn.setIcon(get_icon("win_min", t["text"], 14))
        self.win_max_btn.setIcon(get_icon("win_max", t["text"], 14))
        self.win_close_btn.set_icon_color(t["text"])
        self.refresh_btn.setIcon(get_icon("refresh", t["text"], 15))
        self.scan_tv_btn.setIcon(get_icon("search", t["text"], 15))
        self.adb_test_btn.setIcon(get_icon("adb", t["text"], 15))
        self.scan_hdmi_btn.setIcon(get_icon("hdmi", t["text"], 15))
        self.wizard_btn.setIcon(get_icon("settings", t["text"], 15))
        self.save_btn.setIcon(get_icon("save", "#FFFFFF", 15))

        for icon_name, btn in self.nav_buttons:
            col = t["text"] if btn.isChecked() else t["text_muted"]
            btn.setIcon(get_icon(icon_name, col, 16))
        for b in self.hk_buttons.values():
            b.setIcon(get_icon("record", "#FFFFFF" if b.property("recording") else t["error"], 14))

        self._refresh_tiles()
        self._update_badge(self.cfg.get("last_profile", ""))

    def _refresh_tiles(self):
        last = self.cfg.get("last_profile", "")
        lang = self.cfg.get("language", "ru")
        wait_lbl = tr(lang, "tv_wait_banner")
        for prof in get_profiles(self.cfg):
            pid = prof["id"]
            if pid in self.tiles:
                wt = wait_lbl if (self._tv_wait_pid and pid == self._tv_wait_pid) else ""
                self.tiles[pid].update_visual(prof, active=(pid == last), theme=self._theme, waiting_text=wt, lang=lang)

    def _on_virtual_wait_changed(self, active: bool, text: str):
        if text:
            self.wait_banner_lbl.setText(text)
        show = active or bool(self._tv_wait_pid)
        self.wait_banner.setVisible(show)
        self.wait_banner_wrap.setVisible(show)

    def _on_tv_wait_changed(self, active: bool, pid: str, text: str):
        self._tv_wait_pid = pid if active else ""
        if active and text:
            self.wait_banner_lbl.setText(text)
        show = active or bool(self.ctrl.waiting_for_virtual_display)
        self.wait_banner.setVisible(show)
        self.wait_banner_wrap.setVisible(show)
        self.status.setText(text if active else "")
        self._refresh_tiles()

    def _update_badge(self, pid: str):
        prof = find_profile(self.cfg, pid)
        lang = self.cfg.get("language", "ru")
        if prof:
            col = self._theme["accent_alt"] if prof.get("kind") in ("tv", "stream") else self._theme["accent"]
            self.badge_lbl.setText(get_profile_display_name(prof, lang))
        else:
            col = self._theme["text_muted"]
            self.badge_lbl.setText(tr(lang, "badge_none"))
        self.badge_dot.setStyleSheet(f"background: {col}; border-radius: 4px;")

    # ── Данные и раскладки ────────────────────────────────────────────────
    def _capture_topology_for(self, pid: str):
        lang = self.cfg.get("language", "ru")
        try:
            topo = backend.capture_current_topology()
        except Exception as e:  # noqa: BLE001
            self.status.setText(f"Ошибка чтения раскладки экранов: {e}")
            return
        self._topology_cache[pid] = topo
        ed = self.profile_editors.get(pid)
        if ed:
            ed["topo_lbl"].setText(f"{tr(lang, 'lbl_layout_prefix')}{topo['label']}")
            idx = ed["disp_mode"].findData("topology")
            if idx >= 0:
                ed["disp_mode"].setCurrentIndex(idx)
        self.status.setText(tr(lang, "status_layout_saved").format(label=topo["label"]))

    def reload_all_from_config(self):
        self._rebuild_tiles()
        self._rebuild_profile_editors()
        self._rebuild_hotkey_rows()
        self.load_into_ui()
        self.refresh_devices(silent=True)
        self.apply_theme(self.cfg.get("theme", "midnight"))

    def load_into_ui(self):
        lang_cur = self.cfg.get("language", "ru")
        for prof in get_profiles(self.cfg):
            pid = prof["id"]
            ed = self.profile_editors.get(pid)
            if not ed:
                continue
            disp_name = get_profile_display_name(prof, lang_cur)
            ed["head_lbl"].setText(disp_name)
            ed["title"].setText(disp_name)
            ak = prof.get("audio_keyword", "")
            ed["audio"].setEditText(tr(lang_cur, "audio_auto") if (not ak and prof.get("kind") == "stream") else ak)
            self._topology_cache[pid] = prof.get("topology_data")
            topo = prof.get("topology_data")
            lang = self.cfg.get("language", "ru")
            ed["topo_lbl"].setText(
                f"{tr(lang, 'lbl_layout_prefix')}{topo['label']}" if isinstance(topo, dict) else tr(lang, "lbl_no_layout")
            )

            dm = prof.get("display_mode", "simple")
            if dm == "none":
                d_idx = ed["disp_mode"].findData("none")
            elif dm == "topology":
                d_idx = ed["disp_mode"].findData("topology")
            else:
                d_idx = ed["disp_mode"].findData(f"simple:{prof.get('simple_display', 'internal')}")
            ed["disp_mode"].setCurrentIndex(d_idx if d_idx >= 0 else 0)

            s_idx = ed["steam"].findData(prof.get("steam_big_picture", "none"))
            ed["steam"].setCurrentIndex(s_idx if s_idx >= 0 else 0)

            k_idx = ed["kind"].findData(prof.get("kind", "pc"))
            ed["kind"].setCurrentIndex(k_idx if k_idx >= 0 else 0)

            if pid in self.hk_edits:
                self.hk_edits[pid].setText(prof.get("hotkey", ""))

        self.stream_warn_cb.setChecked(not bool(self.cfg.get("skip_stream_warning", False)))

        lang = self.cfg.get("language", "ru")
        l_idx = self.lang_cb.findData(lang)
        self.lang_cb.blockSignals(True)
        self.lang_cb.setCurrentIndex(l_idx if l_idx >= 0 else 0)
        self.lang_cb.blockSignals(False)
        self.retranslate_ui()

        self.autostart_cb.setChecked(is_autostart(bool(self.cfg.get("autostart"))))
        self.adb_ip_cb.setEditText(self.cfg.get("adb_ip", ""))
        self.tv_mac_edit.setText(self.cfg.get("tv_mac", ""))
        self.adb_hdmi1_cb.setChecked(bool(self.cfg.get("adb_hdmi1", True)))
        self._populate_hdmi_combo()

        self.swap_cb.setChecked(bool(self.cfg.get("swap_displays", True)))
        w_mode = self.cfg.get("widget_mode", "popup")
        idx = self.widget_mode_cb.findData(w_mode)
        self.widget_mode_cb.setCurrentIndex(idx if idx >= 0 else 0)
        self.widget_lock_cb.setChecked(bool(self.cfg.get("widget_locked", False)))
        self.widget_hide_cb.setChecked(bool(self.cfg.get("widget_auto_hide", False)))

        wc_mode = self.cfg.get("window_controls", "windows")
        wc_idx = self.win_controls_cb.findData(wc_mode)
        self.win_controls_cb.blockSignals(True)
        self.win_controls_cb.setCurrentIndex(wc_idx if wc_idx >= 0 else 0)
        self.win_controls_cb.blockSignals(False)
        self._apply_window_controls(wc_mode)

    def _populate_hdmi_combo(self):
        inputs: dict = self.cfg.get("adb_hdmi_inputs") or {}
        cur_uri = self.cfg.get("adb_hdmi_uri", "")
        cur_port = int(self.cfg.get("adb_hdmi_port") or 1)

        self.hdmi_cb.blockSignals(True)
        self.hdmi_cb.clear()
        if inputs:
            for label, uri in inputs.items():
                port_num = 1
                digits = "".join(ch for ch in label if ch.isdigit())
                if digits:
                    port_num = int(digits)
                self.hdmi_cb.addItem(f"{label} (ADB URI)", (uri, port_num))
        lang = self.cfg.get("language", "ru")
        for n in range(1, 5):
            self.hdmi_cb.addItem(tr(lang, "hdmi_universal").format(n=n), ("", n))

        # Выбираем активный
        selected = -1
        for i in range(self.hdmi_cb.count()):
            data = self.hdmi_cb.itemData(i)
            if cur_uri and data and data[0] == cur_uri:
                selected = i
                break
            if not cur_uri and data and not data[0] and data[1] == cur_port:
                selected = i
                break
        if selected >= 0:
            self.hdmi_cb.setCurrentIndex(selected)
        elif cur_uri:
            self.hdmi_cb.setEditText(cur_uri)
        self.hdmi_cb.blockSignals(False)

    def _on_lang_changed(self):
        lang = self.lang_cb.currentData() or "ru"
        self.cfg["language"] = lang
        try:
            save_config(self.cfg)
        except Exception:  # noqa: BLE001
            pass
        self.retranslate_ui()
        self.language_changed.emit(lang)

    def retranslate_ui(self):
        lang = self.cfg.get("language", "ru")
        self.nav_title_lbl.setText(tr(lang, "nav_title"))
        for (_, btn), key in zip(self.nav_buttons, ("nav_tiles", "nav_devices", "nav_hotkeys", "nav_settings")):
            btn.setText(tr(lang, key))
        self.widget_btn.setText(tr(lang, "btn_widget"))
        self.theme_btn.setText(tr(lang, "btn_theme"))
        self.add_tile_btn.setText(tr(lang, "btn_add_tile"))
        self.save_btn.setText(tr(lang, "btn_save"))
        self.refresh_btn.setText(tr(lang, "btn_refresh"))
        self.wizard_btn.setText(tr(lang, "btn_wizard"))
        self.scan_tv_btn.setText(tr(lang, "btn_scan_tv"))
        self.adb_test_btn.setText(tr(lang, "btn_test_adb"))
        self.scan_hdmi_btn.setText(tr(lang, "btn_scan_hdmi"))
        self.dl_adb_btn.setText(tr(lang, "btn_dl_adb"))

        self.tiles_title_lbl.setText(tr(lang, "page_tiles_title"))
        self.tiles_sub_lbl.setText(tr(lang, "page_tiles_sub"))
        self.devices_title_lbl.setText(tr(lang, "page_devices_title"))
        self.hk_title_lbl.setText(tr(lang, "page_hotkeys_title"))
        self.settings_title_lbl.setText(tr(lang, "page_settings_title"))

        self.autostart_cb.setText(tr(lang, "lbl_autostart"))
        self.swap_cb.setText(tr(lang, "lbl_swap"))
        self.stream_warn_cb.setText(tr(lang, "lbl_stream_warn"))
        self.lang_lbl.setText(tr(lang, "lbl_lang"))
        self.win_ctrl_lbl.setText(tr(lang, "lbl_win_ctrl"))
        self.widget_mode_lbl.setText(tr(lang, "lbl_widget_mode"))
        self.widget_lock_cb.setText(tr(lang, "lbl_widget_lock"))
        self.widget_hide_cb.setText(tr(lang, "lbl_widget_hide"))
        for b in self.hk_buttons.values():
            if not b.property("recording"):
                b.setText(tr(lang, "btn_record"))
        if hasattr(self, "tv_card_guide_t"):
            self.tv_card_guide_t.setText(f"<b>{tr(lang, 'tv_guide_title')}</b>")
            self.tv_card_guide_b.setText(tr(lang, "tv_guide_body"))
        if getattr(self, "hk_card_title", None):
            self.hk_card_title.setText(tr(lang, "card_hk"))
        if getattr(self, "hk_card_hint", None):
            self.hk_card_hint.setText(tr(lang, "card_hk_hint"))
        for e in self.hk_edits.values():
            e.setPlaceholderText(tr(lang, "ph_hk"))

        if getattr(self, "sys_card_title", None):
            self.sys_card_title.setText(tr(lang, "card_sys"))
        self.theme_lbl.setText(tr(lang, "lbl_theme"))
        self.win_controls_cb.setItemText(0, tr(lang, "wc_right"))
        self.win_controls_cb.setItemText(1, tr(lang, "wc_left"))
        self.widget_mode_cb.setItemText(0, tr(lang, "wm_popup"))
        self.widget_mode_cb.setItemText(1, tr(lang, "wm_desktop"))
        self.widget_mode_cb.setItemText(2, tr(lang, "wm_off"))

        if getattr(self, "tv_card_title", None):
            self.tv_card_title.setText(tr(lang, "card_tv"))
        if getattr(self, "tv_card_hint", None):
            self.tv_card_hint.setText(tr(lang, "card_tv_hint"))
        self.tv_ip_lbl.setText(tr(lang, "lbl_tv_ip"))
        self.adb_ip_cb.lineEdit().setPlaceholderText(tr(lang, "ph_tv_ip"))
        self.tv_mac_lbl.setText(tr(lang, "lbl_tv_mac"))
        self.tv_mac_edit.setPlaceholderText(tr(lang, "ph_tv_mac"))
        self.tv_hdmi_lbl.setText(tr(lang, "lbl_tv_hdmi"))
        self.adb_hdmi1_cb.setText(tr(lang, "lbl_adb_hdmi1"))
        self.adb_help_btn.setText(tr(lang, "btn_adb_help_open" if self.adb_help_lbl.isVisible() else "btn_adb_help_closed"))
        self.adb_help_lbl.setText(tr(lang, "lbl_adb_help"))
        self._populate_hdmi_combo()

        auto_lbl = tr(lang, "audio_auto")
        for pid, ed in self.profile_editors.items():
            prof = find_profile(self.cfg, pid)
            if prof:
                disp_name = get_profile_display_name(prof, lang)
                ed["head_lbl"].setText(disp_name)
                cur_t = ed["title"].text().strip()
                if cur_t in (
                    get_profile_display_name(prof, "ru"),
                    get_profile_display_name(prof, "en"),
                    prof.get("title", ""),
                ):
                    ed["title"].setText(disp_name)
            if pid in self.hk_labels and prof:
                self.hk_labels[pid].setText(get_profile_display_name(prof, lang))
            ed["lbl_name"].setText(tr(lang, "lbl_prof_name"))
            ed["lbl_audio"].setText(tr(lang, "lbl_prof_audio"))
            ed["lbl_disp"].setText(tr(lang, "lbl_prof_displays"))
            ed["lbl_steam"].setText(tr(lang, "lbl_prof_steam"))
            ed["lbl_type"].setText(tr(lang, "lbl_prof_type"))
            ed["capture_btn"].setText(tr(lang, "btn_save_layout"))
            ed["title"].setPlaceholderText(tr(lang, "ph_tile_title"))
            ed["audio"].lineEdit().setPlaceholderText(tr(lang, "ph_audio_kw"))
            cur_a = ed["audio"].currentText().strip()
            if ed["audio"].count() > 0:
                ed["audio"].setItemText(0, auto_lbl)
            if cur_a in (AUDIO_AUTO_LABEL, tr("en", "audio_auto")):
                ed["audio"].setEditText(auto_lbl)
            topo = self._topology_cache.get(pid)
            ed["topo_lbl"].setText(
                f"{tr(lang, 'lbl_layout_prefix')}{topo['label']}" if isinstance(topo, dict) else tr(lang, "lbl_no_layout")
            )
            for i, k in enumerate(("dm_simple_int", "dm_simple_ext", "dm_topology", "dm_none")):
                ed["disp_mode"].setItemText(i, tr(lang, k))
            for i, k in enumerate(("steam_none", "steam_open", "steam_close")):
                ed["steam"].setItemText(i, tr(lang, k))
            for i, k in enumerate(("kind_pc", "kind_tv", "kind_stream")):
                ed["kind"].setItemText(i, tr(lang, k))
            if "stream_info_t" in ed:
                ed["stream_info_t"].setText(f"<b>{tr(lang, 'stream_info_title')}</b>")
                ed["stream_info_dl"].setText(tr(lang, "stream_info_dl"))
                ed["stream_info_b"].setText(tr(lang, "stream_info_body"))
            if "tv_guide_t" in ed:
                ed["tv_guide_t"].setText(f"<b>{tr(lang, 'tv_guide_title')}</b>")
                ed["tv_guide_b"].setText(tr(lang, "tv_guide_body"))
        self._update_displays_label()
        self._refresh_adb_status()
        self._refresh_tiles()
        self._update_badge(self.cfg.get("last_profile", ""))

    def _on_win_controls_changed(self):
        mode = self.win_controls_cb.currentData() or "windows"
        self.cfg["window_controls"] = mode
        self._apply_window_controls(mode)
        try:
            save_config(self.cfg)
        except Exception:  # noqa: BLE001
            pass

    def _apply_window_controls(self, mode: str):
        is_mac = (mode == "macos")
        self.mac_controls.setVisible(is_mac)
        self.win_controls.setVisible(not is_mac)

    def sync_widget_lock(self, locked: bool):
        self.widget_lock_cb.setChecked(locked)

    def refresh_devices(self, silent: bool = False):
        try:
            names = [n for n, _ in backend.list_active_outputs()]
        except Exception as e:  # noqa: BLE001
            self.status.setText(f"Ошибка чтения аудиоустройств: {e}")
            return

        auto_lbl = tr(self.cfg.get("language", "ru"), "audio_auto")
        for ed in self.profile_editors.values():
            cb = ed["audio"]
            cur = cb.currentText()
            cb.blockSignals(True)
            cb.clear()
            cb.addItem(auto_lbl)
            cb.addItems(names)
            cb.setEditText(cur)
            cb.blockSignals(False)

        displays = backend.list_connected_displays()
        self._last_displays = displays
        self._update_displays_label()

        if not silent:
            self.status.setText(f"Найдено экранов: {len(displays)}, аудиоустройств: {len(names)}")

    def _update_displays_label(self):
        lang = self.cfg.get("language", "ru")
        displays = self._last_displays
        if displays:
            parts = []
            for d in displays:
                st = tr(lang, "lbl_disp_active") if d["active"] else tr(lang, "lbl_disp_off")
                pr = f", {tr(lang, 'lbl_disp_primary')}" if d["primary"] else ""
                parts.append(f"{d['index']}. {d['name']} ({d['resolution']}, {st}{pr})")
            self.displays_lbl.setText(tr(lang, "lbl_displays_prefix") + "  |  ".join(parts))
        else:
            self.displays_lbl.setText(tr(lang, "lbl_displays_none"))

    def save(self):
        for prof in get_profiles(self.cfg):
            pid = prof["id"]
            ed = self.profile_editors.get(pid)
            if ed:
                new_title = ed["title"].text().strip()
                if new_title:
                    prof["title"] = new_title
                    prof["short_title"] = new_title
                raw_audio = ed["audio"].currentText().strip()
                prof["audio_keyword"] = "" if raw_audio in (AUDIO_AUTO_LABEL, tr("en", "audio_auto")) else raw_audio
                raw_dm = ed["disp_mode"].currentData() or "simple:internal"
                if raw_dm.startswith("simple:"):
                    prof["display_mode"] = "simple"
                    prof["simple_display"] = raw_dm.split(":", 1)[1]
                else:
                    prof["display_mode"] = raw_dm
                prof["topology_data"] = self._topology_cache.get(pid)
                prof["steam_big_picture"] = ed["steam"].currentData() or "none"
                prof["kind"] = ed["kind"].currentData() or "pc"
            if prof["kind"] == "stream":
                prof["hotkey"] = ""
            elif pid in self.hk_edits:
                prof["hotkey"] = self.hk_edits[pid].text().strip().lower()

        self.cfg["skip_stream_warning"] = not self.stream_warn_cb.isChecked()

        self.cfg["adb_ip"] = self.adb_ip_cb.currentText().strip()
        self.cfg["tv_mac"] = self.tv_mac_edit.text().strip()
        self.cfg["adb_hdmi1"] = self.adb_hdmi1_cb.isChecked()

        h_data = self.hdmi_cb.currentData()
        if isinstance(h_data, tuple):
            self.cfg["adb_hdmi_uri"] = h_data[0]
            self.cfg["adb_hdmi_port"] = h_data[1]
        else:
            txt = self.hdmi_cb.currentText().strip()
            self.cfg["adb_hdmi_uri"] = txt if txt.startswith("content://") else ""
            self.cfg["adb_hdmi_port"] = 1

        self.cfg["autostart"] = self.autostart_cb.isChecked()
        self.cfg["window_controls"] = self.win_controls_cb.currentData() or "windows"
        self.cfg["widget_mode"] = self.widget_mode_cb.currentData() or "popup"
        self.cfg["widget_locked"] = self.widget_lock_cb.isChecked()
        self.cfg["widget_auto_hide"] = self.widget_hide_cb.isChecked()
        try:
            set_autostart(self.cfg["autostart"])
        except Exception:  # noqa: BLE001
            pass
        save_config(self.cfg)
        self._refresh_tiles()
        self.settings_saved.emit()

        errors = self.hk.register(get_profiles(self.cfg))
        lang = self.cfg.get("language", "ru")
        if errors:
            self.status.setText("Сохранено, но ошибки хоткеев: " + "; ".join(errors))
        else:
            self.status.setText(tr(lang, "status_saved_at").format(time=time.strftime("%H:%M:%S")))
        self.bridge.osd.emit(tr(lang, "saved_ok"), "", "ok")

    # ── Загрузка и статус ADB ─────────────────────────────────────────────
    def _refresh_adb_status(self):
        lang = self.cfg.get("language", "ru")
        adb_found = backend.adb_path()
        if adb_found:
            self.adb_status_lbl.setText(f"adb.exe: {adb_found}")
            self.dl_adb_btn.setVisible(False)
        else:
            self.adb_status_lbl.setText(tr(lang, "adb_not_found"))
            self.dl_adb_btn.setVisible(True)
        svv_ok = bool(backend.soundvolumeview_path())
        self.sb_info.setText(
            f"{tr(lang, 'sb_audio')}: {'SoundVolumeView' if svv_ok else 'pycaw'}\n"
            f"{tr(lang, 'sb_adb')}: {tr(lang, 'sb_found') if adb_found else tr(lang, 'sb_not_found')}"
        )

    def _ensure_adb_or_download(self, next_action: str) -> bool:
        if backend.adb_path():
            return True
        if not ask_download_adb(self, self._theme):
            return False
        self._start_adb_download(next_action)
        return False

    def _start_adb_download(self, next_action: str):
        self.dl_adb_btn.setEnabled(False)
        self.scan_tv_btn.setEnabled(False)
        self.adb_test_btn.setEnabled(False)
        self.scan_hdmi_btn.setEnabled(False)
        self.status.setText("Скачивание ADB с сервера Google…")
        self.bridge.osd.emit("Загрузка ADB", "Скачивание Android Platform-Tools (~6 МБ)…", "wait")

        def run():
            ok, msg = backend.download_adb(progress_cb=self.adb_dl_progress.emit)
            self.adb_dl_done.emit(ok, msg, next_action)

        threading.Thread(target=run, daemon=True, name="adb-download").start()

    def _on_adb_dl_progress(self, pct: int):
        self.status.setText(f"Скачивание ADB… {pct}%")

    def _on_adb_dl_done(self, ok: bool, msg: str, next_action: str):
        self.dl_adb_btn.setEnabled(True)
        self.scan_tv_btn.setEnabled(True)
        self.adb_test_btn.setEnabled(True)
        self.scan_hdmi_btn.setEnabled(True)
        self._refresh_adb_status()

        if not ok:
            self.status.setText(f"Ошибка загрузки ADB: {msg}")
            self.bridge.osd.emit("Ошибка загрузки ADB", msg, "error")
            return

        self.status.setText("ADB успешно скачан и установлен")
        self.bridge.osd.emit("ADB установлен", "Модуль готов к работе", "ok")
        if next_action == "scan_tv":
            self.scan_tv_network()
        elif next_action == "scan_hdmi":
            self.scan_hdmi_ports()
        elif next_action == "test_adb":
            self.test_adb()

    # ── Сканеры ТВ / HDMI и тест ADB ──────────────────────────────────────
    def scan_tv_network(self):
        if not self._ensure_adb_or_download("scan_tv"):
            return
        self.scan_tv_btn.setEnabled(False)
        self.status.setText("Поиск устройств с ADB (порт 5555) в локальной сети…")
        threading.Thread(
            target=lambda: self.tv_scan_done.emit(backend.scan_adb_devices()),
            daemon=True,
            name="scan-tv",
        ).start()

    def _on_tv_scan_done(self, ips: list[str]):
        self.scan_tv_btn.setEnabled(True)
        cur = self.adb_ip_cb.currentText().strip()
        self.adb_ip_cb.blockSignals(True)
        self.adb_ip_cb.clear()
        self.adb_ip_cb.addItems(ips)
        if cur:
            self.adb_ip_cb.setEditText(cur)
        elif ips:
            self.adb_ip_cb.setEditText(ips[0])
        self.adb_ip_cb.blockSignals(False)
        if ips:
            self.status.setText(f"Найдены устройства ADB: {', '.join(ips)}")
        else:
            self.status.setText("Устройства с открытым портом 5555 в локальной сети не найдены")

    def scan_hdmi_ports(self):
        if not self._ensure_adb_or_download("scan_hdmi"):
            return
        ip = self.adb_ip_cb.currentText().strip()
        if not ip:
            self.status.setText("Сначала введите или найдите IP-адрес ТВ")
            return
        self.scan_hdmi_btn.setEnabled(False)
        self.status.setText(f"Чтение входов HDMI с {ip}…")
        threading.Thread(
            target=lambda: self.hdmi_scan_done.emit(backend.adb_discover_hdmi_inputs(ip)),
            daemon=True,
            name="scan-hdmi",
        ).start()

    def _on_hdmi_scan_done(self, inputs: dict):
        self.scan_hdmi_btn.setEnabled(True)
        if inputs:
            self.cfg["adb_hdmi_inputs"] = inputs
            self._populate_hdmi_combo()
            self.status.setText(f"Найдены входы ТВ: {', '.join(inputs.keys())}")
        else:
            self.status.setText("Не удалось получить входы HDMI (проверь подключение ADB и VPN)")

    def test_adb(self):
        if not self._ensure_adb_or_download("test_adb"):
            return
        ip = self.adb_ip_cb.currentText().strip()
        if not ip:
            self.status.setText("Введите IP-адрес Android TV для теста ADB")
            return
        hdmi = self.adb_hdmi1_cb.isChecked()
        h_data = self.hdmi_cb.currentData()
        uri = h_data[0] if isinstance(h_data, tuple) else ""
        port = h_data[1] if isinstance(h_data, tuple) else 1
        self.status.setText(f"Проверка ADB ({ip})…")

        def run():
            ok, msg = backend.adb_wake(ip, switch_hdmi=hdmi, hdmi_uri=uri, hdmi_port=port)
            self.bridge.status.emit(f"ADB {'✓' if ok else '✗'}: {msg}")
            self.bridge.osd.emit("Тест ADB", f"{'✓ ' if ok else '✗ '}{msg}", "ok" if ok else "error")

        threading.Thread(target=run, daemon=True, name="adb-test").start()

    # ── Запись хоткеев ────────────────────────────────────────────────────
    def start_record(self, pid: str):
        b = self.hk_buttons.get(pid)
        if not b or b.property("recording"):
            return
        self.hk.unregister()
        b.setProperty("recording", True)
        b.setText("Нажмите…")
        b.setIcon(get_icon("record", "#FFFFFF", 14))
        b.style().unpolish(b)
        b.style().polish(b)
        self.status.setText("Нажмите комбинацию клавиш и отпустите…")
        self.hk.record(pid)

    def on_recorded(self, pid: str, combo: str):
        b = self.hk_buttons.get(pid)
        edit = self.hk_edits.get(pid)
        if b:
            b.setProperty("recording", False)
            b.setText("  Записать")
            b.setIcon(get_icon("record", self._theme["error"], 14))
            b.style().unpolish(b)
            b.style().polish(b)
        if combo and edit:
            edit.setText(combo)
            self.status.setText(f"Записано: {format_hotkey(combo)} — нажмите «Сохранить»")
        self.hk.register(get_profiles(self.cfg))

    def on_profile_changed(self, pid: str):
        self._update_badge(pid)
        self._refresh_tiles()

    # ── Управление окном ──────────────────────────────────────────────────
    def _toggle_maximize(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def show_normal(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def hide_to_tray(self):
        self.hide()
        if not self._tray_hint_shown and QSystemTrayIcon.isSystemTrayAvailable():
            self._tray_hint_shown = True
            tray = QApplication.instance().property("tray")
            if tray:
                tray.showMessage(APP_TITLE, "Приложение работает в трее", make_tray_icon("pc", self._theme), 2500)

    def closeEvent(self, e):
        if self._really_quit:
            e.accept()
            return
        e.ignore()
        self.hide_to_tray()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and e.position().y() <= 46 and not self.isMaximized():
            self._drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            e.accept()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag_pos is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag_pos)
            e.accept()
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._drag_pos = None
        super().mouseReleaseEvent(e)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton and e.position().y() <= 46:
            self._toggle_maximize()
        super().mouseDoubleClickEvent(e)
