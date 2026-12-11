# -*- coding: utf-8 -*-
"""
Компактный режим мини-виджета (~420×232px) с плитками 2×2.
Поддерживает режимы: 'popup' (всплывающий), 'desktop' (стационарный на рабочем столе) и 'off'.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QGridLayout,
                               QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
                               QWidget)

from config import find_profile, format_hotkey, get_profiles, save_config
from core.controller import Controller
from ui import next_tile_index
from ui.i18n import get_profile_display_name, tr
from ui.icons import draw_vector, get_icon
from ui.themes import get_theme


class MiniTile(QFrame):
    clicked = Signal(str)
    hovered = Signal(str)

    def __init__(self, pid: str, prof: dict):
        super().__init__(objectName="miniTileTv" if prof.get("kind") == "tv" else "miniTilePc")
        self.pid = pid
        self.prof = prof
        self.setCursor(Qt.PointingHandCursor)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(10)

        self.icon_lbl = QLabel()
        self.icon_lbl.setFixedSize(26, 26)
        self.icon_lbl.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.icon_lbl)

        tbox = QVBoxLayout()
        tbox.setSpacing(1)
        self.title_lbl = QLabel(prof.get("short_title") or prof.get("title", ""), objectName="miniTitle")
        self.hk_lbl = QLabel("", objectName="miniHotkey")
        tbox.addWidget(self.title_lbl)
        tbox.addWidget(self.hk_lbl)
        lay.addLayout(tbox, 1)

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
            glow.setBlurRadius(20 if focused else 16)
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

    def set_active(self, active: bool, theme: dict):
        self.setProperty("active", active)
        self.style().unpolish(self)
        self.style().polish(self)
        is_alt = self.prof.get("kind") in ("tv", "stream")
        if active and theme.get("is_light"):
            color = "#FFFFFF"
            self.title_lbl.setStyleSheet("color: #FFFFFF; background: transparent;")
            self.hk_lbl.setStyleSheet("color: #CBD5E1; background: transparent;")
        else:
            color = (theme["accent_alt"] if is_alt else theme["accent"]) if active else theme["text"]
            self.title_lbl.setStyleSheet("")
            self.hk_lbl.setStyleSheet("")
        icon_name = "gamepad" if self.prof.get("kind") == "stream" else self.prof.get("audio_icon", "tv" if is_alt else "monitor")
        self.icon_lbl.setPixmap(draw_vector(icon_name, color, 22))
        self._apply_console_glow(active, bool(self.property("focused")), theme)


class WidgetWindow(QWidget):
    expand_requested = Signal()
    lock_toggled = Signal(bool)

    def __init__(self, cfg: dict, ctrl: Controller):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Window)
        self.cfg = cfg
        self.ctrl = ctrl
        self._drag_pos: QPoint | None = None
        self._theme = get_theme(cfg.get("theme"))
        self._user_hidden = False
        self._force_closing = False
        self._current_mode: str | None = None

        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(420, 232)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.frame = QFrame(objectName="widgetFrame")
        outer.addWidget(self.frame)

        root = QVBoxLayout(self.frame)
        root.setContentsMargins(14, 10, 14, 14)
        root.setSpacing(10)

        # Шапка виджета
        self.header = QWidget(objectName="titlebar")
        self.header.setFixedHeight(32)
        hlay = QHBoxLayout(self.header)
        hlay.setContentsMargins(4, 0, 0, 4)
        hlay.setSpacing(6)

        self.dot = QLabel()
        self.dot.setFixedSize(8, 8)
        hlay.addWidget(self.dot)

        self.status_lbl = QLabel(tr(cfg.get("language"), "widget_ready"), objectName="muted")
        hlay.addWidget(self.status_lbl, 1)

        self.lock_btn = QPushButton(objectName="topBtn")
        self.lock_btn.setToolTip("Закрепить позицию виджета")
        self.lock_btn.setFixedSize(28, 24)
        self.lock_btn.setCursor(Qt.PointingHandCursor)
        self.lock_btn.clicked.connect(self._toggle_lock)
        hlay.addWidget(self.lock_btn)

        self.expand_btn = QPushButton(objectName="topBtn")
        self.expand_btn.setToolTip("Открыть главное окно")
        self.expand_btn.setFixedSize(28, 24)
        self.expand_btn.setCursor(Qt.PointingHandCursor)
        self.expand_btn.clicked.connect(self.expand_requested.emit)
        hlay.addWidget(self.expand_btn)

        self.hide_btn = QPushButton(objectName="topBtn")
        self.hide_btn.setToolTip("Скрыть виджет")
        self.hide_btn.setFixedSize(28, 24)
        self.hide_btn.setCursor(Qt.PointingHandCursor)
        self.hide_btn.clicked.connect(self.force_hide)
        hlay.addWidget(self.hide_btn)

        root.addWidget(self.header)

        # Сетка 2x2
        self.grid_wrap = QWidget()
        self.grid_wrap.setFocusPolicy(Qt.StrongFocus)
        self.grid_wrap.installEventFilter(self)
        self.grid = QGridLayout(self.grid_wrap)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(10)
        root.addWidget(self.grid_wrap, 1)
        self.tiles: dict[str, MiniTile] = {}
        self.focused_tile_index = 0
        self._tile_cols = 2
        self.rebuild_tiles()

        ctrl.profile_changed.connect(self.on_profile_changed)
        app = QGuiApplication.instance()
        app.primaryScreenChanged.connect(lambda *_: self.restore_position())
        app.screenAdded.connect(lambda *_: QTimer.singleShot(300, self.restore_position))

        self.apply_theme(cfg.get("theme", "midnight"))
        self.apply_settings(initial=True)

    def rebuild_tiles(self):
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.tiles.clear()

        profiles = get_profiles(self.cfg)
        self._tile_cols = 2
        for i, prof in enumerate(profiles):
            pid = prof["id"]
            tile = MiniTile(pid, prof)
            tile.clicked.connect(self._on_tile_clicked)
            tile.hovered.connect(self._on_tile_hovered)
            self.grid.addWidget(tile, i // self._tile_cols, i % self._tile_cols)
            self.tiles[pid] = tile
        rows = max(1, (len(profiles) + 1) // 2)
        new_h = max(232, 56 + rows * 78 + max(0, rows - 1) * 10)
        self.setFixedSize(420, new_h)
        self.refresh_hotkeys()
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
        self.grid_wrap.setFocus(Qt.OtherFocusReason)

    def _handle_tile_key(self, e) -> bool:
        ids = list(self.tiles.keys())
        key = e.key()
        if key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
            nxt = next_tile_index(self.focused_tile_index, len(ids), self._tile_cols, key)
            if nxt is not None:
                self.focused_tile_index = nxt
                self._sync_tile_focus()
                return True
        elif key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            if 0 <= self.focused_tile_index < len(ids):
                self._on_tile_clicked(ids[self.focused_tile_index])
                return True
        elif key == Qt.Key_Escape:
            self.force_hide()
            return True
        return False

    def eventFilter(self, obj, e):
        if obj is self.grid_wrap and e.type() == QEvent.KeyPress:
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

    def apply_settings(self, initial: bool = False):
        mode = self.cfg.get("widget_mode", "popup")
        if mode not in ("popup", "desktop", "off"):
            mode = "popup"

        self._update_lock_icon()
        mode_changed = (mode != self._current_mode)
        self._current_mode = mode

        if mode_changed:
            flags = (Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnBottomHint) if mode == "desktop" else (
                Qt.FramelessWindowHint | Qt.Window
            )
            self.setWindowFlags(flags)
            self.setAttribute(Qt.WA_TranslucentBackground, True)

        self.rebuild_tiles()
        self.restore_position()
        last = self.cfg.get("last_profile", "")
        for k, tile in self.tiles.items():
            tile.set_active(k == last, self._theme)

        if mode == "desktop":
            self._user_hidden = False
            if not self.isVisible():
                self.showNormal()
        elif mode == "off":
            self._user_hidden = True
            self.hide()
        elif not initial and mode_changed:
            self._user_hidden = True
            self.hide()

    def show_popup(self):
        self._user_hidden = False
        self.refresh_hotkeys()
        self.restore_position()
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self._focus_tiles_grid(prefer_active=True)

    def force_hide(self):
        self._user_hidden = True
        self.hide()

    def prepare_quit(self):
        self._force_closing = True
        self._user_hidden = True
        self.hide()

    def _toggle_lock(self):
        locked = not bool(self.cfg.get("widget_locked", False))
        self.cfg["widget_locked"] = locked
        try:
            save_config(self.cfg)
        except Exception:  # noqa: BLE001
            pass
        self._update_lock_icon()
        self.lock_toggled.emit(locked)

    def _update_lock_icon(self):
        locked = bool(self.cfg.get("widget_locked", False))
        icon_name = "lock" if locked else "unlock"
        color = self._theme["accent"] if locked else self._theme["text"]
        self.lock_btn.setIcon(get_icon(icon_name, color, 14))
        self.lock_btn.setToolTip("Позиция закреплена (нажмите, чтобы разблокировать)" if locked
                                 else "Закрепить позицию виджета")

    def restore_position(self):
        scr = QGuiApplication.primaryScreen()
        if not scr:
            return
        geo = scr.availableGeometry()
        pos = self.cfg.get("widget_pos")
        if isinstance(pos, list) and len(pos) == 2:
            x, y = int(pos[0]), int(pos[1])
            if (geo.left() - 40 <= x <= geo.right() - self.width() + 40
                    and geo.top() - 20 <= y <= geo.bottom() - self.height() + 20):
                x = max(geo.left(), min(x, geo.right() - self.width()))
                y = max(geo.top(), min(y, geo.bottom() - self.height()))
                self.move(x, y)
                return
        self.move(geo.right() - self.width() - 24, geo.bottom() - self.height() - 24)

    def _restore_desktop(self):
        if (not self._force_closing
                and not self._user_hidden
                and self.cfg.get("widget_mode") == "desktop"):
            self.showNormal()

    def changeEvent(self, e):
        if (e.type() == QEvent.WindowStateChange
                and self.cfg.get("widget_mode") == "desktop"
                and not self._user_hidden
                and not self._force_closing
                and self.isMinimized()):
            QTimer.singleShot(50, self._restore_desktop)
        super().changeEvent(e)

    def hideEvent(self, e):
        if (self.cfg.get("widget_mode") == "desktop"
                and not self._user_hidden
                and not self._force_closing):
            QTimer.singleShot(50, self._restore_desktop)
        super().hideEvent(e)

    def _on_tile_clicked(self, pid: str):
        self.ctrl.activate(pid)
        if self.cfg.get("widget_mode", "popup") == "popup" and self.cfg.get("widget_auto_hide"):
            self.force_hide()

    def refresh_hotkeys(self):
        lang = self.cfg.get("language", "ru")
        for pid, tile in self.tiles.items():
            prof = find_profile(self.cfg, pid)
            tile.title_lbl.setText(get_profile_display_name(prof, lang, short=True) if prof else "")
            if prof and prof.get("kind") == "stream":
                tile.hk_lbl.setVisible(False)
            else:
                tile.hk_lbl.setVisible(True)
                tile.hk_lbl.setText(format_hotkey(prof.get("hotkey", "") if prof else ""))

    def on_profile_changed(self, pid: str):
        lang = self.cfg.get("language", "ru")
        prof = find_profile(self.cfg, pid)
        if prof:
            self.status_lbl.setText(get_profile_display_name(prof, lang))
        else:
            self.status_lbl.setText(tr(lang, "widget_ready"))
        self._update_dot(pid)
        for k, tile in self.tiles.items():
            tile.set_active(k == pid, self._theme)

    def _update_dot(self, pid: str):
        prof = find_profile(self.cfg, pid)
        if prof:
            col = self._theme["accent_alt"] if prof.get("kind") in ("tv", "stream") else self._theme["accent"]
        else:
            col = self._theme["text_muted"]
        self.dot.setStyleSheet(f"background: {col}; border-radius: 4px;")

    def apply_theme(self, theme_id: str):
        self._theme = get_theme(theme_id)
        self._update_lock_icon()
        self.expand_btn.setIcon(get_icon("expand", self._theme["text"], 14))
        self.hide_btn.setIcon(get_icon("hide", self._theme["text"], 14))
        last = self.cfg.get("last_profile", "")
        if not last or not find_profile(self.cfg, last):
            self.status_lbl.setText(tr(self.cfg.get("language"), "widget_ready"))
        self._update_dot(last)
        for k, tile in self.tiles.items():
            tile.set_active(k == last, self._theme)

    def mousePressEvent(self, e):
        if (e.button() == Qt.LeftButton
                and e.position().y() <= 46
                and not self.cfg.get("widget_locked", False)):
            self._drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            e.accept()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag_pos is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag_pos)
            e.accept()
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._drag_pos is not None:
            self._drag_pos = None
            p = self.pos()
            self.cfg["widget_pos"] = [p.x(), p.y()]
            try:
                save_config(self.cfg)
            except Exception:  # noqa: BLE001
                pass
        super().mouseReleaseEvent(e)
