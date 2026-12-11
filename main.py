# -*- coding: utf-8 -*-
"""
SceneShift — точка входа, single-instance, системный трей и координация окон.

Запуск:  pythonw main.py          (главное окно)
         pythonw main.py --tray   (сразу в трей, используется для автозапуска)
"""
from __future__ import annotations

import logging
import os
import sys
import threading
from logging.handlers import RotatingFileHandler

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from config import (APP_NAME, APP_TITLE, CONFIG_PATH, LOG_PATH, find_profile,
                    get_profiles, load_config, save_config)
from core.controller import Bridge, Controller, HotkeyManager
from ui.i18n import get_profile_display_name, tr
from ui.icons import get_icon, make_tray_icon
from ui.main_window import MainWindow, ask_stream_warning
from ui.osd import OsdOverlay
from ui.setup_wizard import SetupWizard
from ui.themes import build_qss, get_theme
from ui.widget_window import WidgetWindow

log = logging.getLogger("SceneShift")
log.setLevel(logging.INFO)
_fh = RotatingFileHandler(LOG_PATH, maxBytes=512_000, backupCount=1, encoding="utf-8")
_fh.setFormatter(logging.Formatter("%(asctime)s  %(levelname)-7s %(message)s", "%H:%M:%S"))
log.addHandler(_fh)
if sys.stdout:
    log.addHandler(logging.StreamHandler(sys.stdout))


def _excepthook(tp, val, tb):
    log.critical("Unhandled exception", exc_info=(tp, val, tb))


sys.excepthook = _excepthook
threading.excepthook = lambda a: log.critical(
    "Thread exception", exc_info=(a.exc_type, a.exc_value, a.exc_traceback)
)


class Tray(QSystemTrayIcon):
    def __init__(self, win: MainWindow, widget_win: WidgetWindow, ctrl: Controller, app: QApplication):
        self._theme = get_theme(ctrl.cfg.get("theme"))
        super().__init__(make_tray_icon("idle", self._theme))
        self.win = win
        self.widget_win = widget_win
        self.ctrl = ctrl
        self.app = app
        self.setToolTip(APP_TITLE)

        self._menu = QMenu()
        self.actions: dict[str, QAction] = {}
        self.act_widget: QAction | None = None
        self.act_settings: QAction | None = None
        self.act_quit: QAction | None = None
        self.rebuild_menu()

        self.setContextMenu(self._menu)
        self.activated.connect(self.on_activated)
        ctrl.profile_changed.connect(self.on_profile)
        self.apply_theme(ctrl.cfg.get("theme", "midnight"))

        last = ctrl.cfg.get("last_profile", "")
        if last and find_profile(ctrl.cfg, last):
            self.on_profile(last)

    def rebuild_menu(self):
        self._menu.clear()
        self.actions.clear()
        last = self.ctrl.cfg.get("last_profile", "")
        lang = self.ctrl.cfg.get("language", "ru")
        profiles = get_profiles(self.ctrl.cfg)
        for idx, p in enumerate(profiles):
            pid = p["id"]
            a = QAction(get_profile_display_name(p, lang), self._menu, checkable=True)
            a.setChecked(pid == last)
            a.triggered.connect(lambda _=False, x=pid: self.ctrl.activate(x))
            self._menu.addAction(a)
            self.actions[pid] = a
            if idx == 1 and len(profiles) > 2:
                self._menu.addSeparator()

        lang = self.ctrl.cfg.get("language", "ru")
        self._menu.addSeparator()
        self.act_widget = self._menu.addAction(tr(lang, "tray_widget"), self.open_widget)
        self.act_widget.setEnabled(self.ctrl.cfg.get("widget_mode", "popup") != "off")
        self.act_settings = self._menu.addAction(tr(lang, "tray_main"), self.open_main)
        self._menu.addSeparator()
        self.act_quit = self._menu.addAction(tr(lang, "tray_quit"), self.quit)
        self.apply_theme(self.ctrl.cfg.get("theme", "midnight"))

    def apply_theme(self, theme_id: str):
        self._theme = get_theme(theme_id)
        for pid, a in self.actions.items():
            prof = find_profile(self.ctrl.cfg, pid) or {}
            kind = prof.get("kind", "pc")
            is_alt = kind in ("tv", "stream")
            col = self._theme["accent_alt"] if is_alt else self._theme["accent"]
            ico = "gamepad" if kind == "stream" else ("tv" if kind == "tv" else "monitor")
            a.setIcon(get_icon(ico, col, 15))
        if self.act_widget:
            self.act_widget.setIcon(get_icon("widget", self._theme["text"], 15))
        if self.act_settings:
            self.act_settings.setIcon(get_icon("settings", self._theme["text"], 15))
        last = self.ctrl.cfg.get("last_profile", "")
        prof = find_profile(self.ctrl.cfg, last)
        kind = prof.get("kind", "idle") if prof else "idle"
        self.setIcon(make_tray_icon(kind, self._theme))
        self._menu.setStyleSheet(build_qss(theme_id))

    def open_widget(self):
        if self.ctrl.cfg.get("widget_mode") == "off":
            return
        self.win.hide()
        self.widget_win.show_popup()

    def open_main(self):
        if self.ctrl.cfg.get("widget_mode") != "desktop":
            self.widget_win.force_hide()
        self.win.show_normal()

    def on_activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            if self.win.isVisible() and not self.win.isMinimized():
                self.win.hide()
            else:
                self.open_main()

    def on_profile(self, pid: str):
        for k, a in self.actions.items():
            a.setChecked(k == pid)
        prof = find_profile(self.ctrl.cfg, pid)
        if prof:
            lang = self.ctrl.cfg.get("language", "ru")
            self.setIcon(make_tray_icon(prof.get("kind", "pc"), self._theme))
            self.setToolTip(f"{APP_TITLE}\n{get_profile_display_name(prof, lang)}")

    def quit(self):
        self.win._really_quit = True
        self.widget_win.prepare_quit()
        self.hide()
        self.app.quit()


def main():
    start_tray = "--tray" in sys.argv
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)

    sock = QLocalSocket()
    sock.connectToServer(APP_NAME)
    if sock.waitForConnected(300):
        sock.write(b"show")
        sock.flush()
        sock.waitForBytesWritten(300)
        return 0
    QLocalServer.removeServer(APP_NAME)
    server = QLocalServer()
    server.listen(APP_NAME)

    log.info("──────── запуск (%s) ────────", "tray" if start_tray else "window")
    cfg = load_config()
    theme_id = cfg.get("theme", "midnight")
    app.setStyleSheet(build_qss(theme_id))

    bridge = Bridge()
    ctrl = Controller(bridge, cfg)
    hk = HotkeyManager(bridge)
    osd = OsdOverlay(theme_id)
    osd.apply_theme(get_theme(theme_id))

    win = MainWindow(cfg, ctrl, hk, bridge)
    widget_win = WidgetWindow(cfg, ctrl)
    tray = Tray(win, widget_win, ctrl, app)
    app.setProperty("tray", tray)
    tray.show()

    def on_confirm_stream(pid: str):
        parent = win if win.isVisible() else None
        if ask_stream_warning(parent, cfg, get_theme(cfg.get("theme")), pid):
            win.stream_warn_cb.setChecked(not cfg.get("skip_stream_warning", False))
            ctrl.activate(pid, skip_confirm=True)
        elif cfg.get("last_profile") == pid:
            ctrl.return_to_desktop()

    bridge.osd.connect(osd.show_message)
    bridge.hotkey.connect(lambda pid: ctrl.activate(pid, from_hotkey=True))
    bridge.confirm_stream.connect(on_confirm_stream)

    def switch_theme(new_theme: str):
        cfg["theme"] = new_theme
        save_config(cfg)
        app.setStyleSheet(build_qss(new_theme))
        win.apply_theme(new_theme)
        widget_win.apply_theme(new_theme)
        osd.apply_theme(get_theme(new_theme))
        tray.apply_theme(new_theme)

    def sync_widget_ui():
        widget_win.apply_settings()
        tray.rebuild_menu()
        mode = cfg.get("widget_mode", "popup")
        win.widget_btn.setEnabled(mode != "off")

    def open_wizard():
        wiz = SetupWizard(cfg, parent=win if win.isVisible() else None)
        wiz.exec()
        win.reload_all_from_config()
        sync_widget_ui()
        errors = hk.register(get_profiles(cfg))
        if errors:
            win.status.setText("Ошибки хоткеев: " + "; ".join(errors))

    win.theme_requested.connect(switch_theme)
    win.widget_requested.connect(tray.open_widget)
    win.settings_saved.connect(sync_widget_ui)
    win.wizard_requested.connect(open_wizard)
    win.language_changed.connect(
        lambda _lang: (
            tray.rebuild_menu(),
            tray.on_profile(cfg.get("last_profile", "")),
            widget_win.apply_theme(cfg.get("theme", "midnight")),
            widget_win.refresh_hotkeys(),
            widget_win.on_profile_changed(cfg.get("last_profile", "")),
        )
    )
    widget_win.expand_requested.connect(tray.open_main)
    widget_win.lock_toggled.connect(win.sync_widget_lock)
    server.newConnection.connect(lambda: (server.nextPendingConnection(), tray.open_main()))
    sync_widget_ui()

    # Автоопределение активного профиля по текущему аудиоустройству
    detected = ctrl.detect_active_profile()
    if detected:
        cfg["last_profile"] = detected
        win.on_profile_changed(detected)
        widget_win.on_profile_changed(detected)
        tray.on_profile(detected)

    errors = hk.register(get_profiles(cfg))
    if errors:
        win.status.setText("Ошибки хоткеев: " + "; ".join(errors))

    need_wizard = (not os.path.exists(CONFIG_PATH)) or (not cfg.get("setup_completed", False))
    if need_wizard:
        open_wizard()

    if not start_tray:
        win.show()

    code = app.exec()
    hk.unregister()
    log.info("выход")
    return code


if __name__ == "__main__":
    sys.exit(main())
