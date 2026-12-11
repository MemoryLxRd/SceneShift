# -*- coding: utf-8 -*-
"""
3-шаговый Мастер первичной настройки (Setup Wizard) для SceneShift.
"""
from __future__ import annotations

import copy
import threading

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QScrollArea, QStackedWidget, QVBoxLayout, QWidget)

import backend
from config import is_autostart, save_config, set_autostart
from ui.i18n import tr
from ui.icons import draw_vector, get_icon, make_logo_pixmap
from ui.main_window import NoWheelComboBox, WinCloseButton, ask_download_adb, make_card
from ui.themes import get_theme


class TemplateCard(QFrame):
    clicked = Signal(str)

    def __init__(self, key: str, icon_name: str, title: str, desc: str):
        super().__init__(objectName="tplCard")
        self.key = key
        self.icon_name = icon_name
        self.setCursor(Qt.PointingHandCursor)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 10, 16, 10)
        lay.setSpacing(14)

        self.icon_lbl = QLabel()
        self.icon_lbl.setFixedSize(36, 36)
        self.icon_lbl.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.icon_lbl)

        tbox = QVBoxLayout()
        tbox.setSpacing(3)
        t_lbl = QLabel(title, objectName="h2")
        d_lbl = QLabel(desc, objectName="muted")
        d_lbl.setWordWrap(True)
        tbox.addWidget(t_lbl)
        tbox.addWidget(d_lbl)
        lay.addLayout(tbox, 1)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit(self.key)
        super().mousePressEvent(e)

    def set_selected(self, selected: bool, theme: dict):
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)
        col = theme["accent"] if selected else theme["text_muted"]
        self.icon_lbl.setPixmap(draw_vector(self.icon_name, col, 28))


class SetupWizard(QDialog):
    tv_scan_done = Signal(list)
    hdmi_scan_done = Signal(dict)
    adb_dl_progress = Signal(int)
    adb_dl_done = Signal(bool, str, str)

    def __init__(self, cfg: dict, parent=None):
        super().__init__(parent, Qt.FramelessWindowHint | Qt.Dialog)
        self.cfg = cfg
        self._theme = get_theme(cfg.get("theme"))
        self._drag_pos: QPoint | None = None
        self._template_key = "console"
        self._desktop_topology: dict | None = None
        self._display_name_edits: list[tuple[dict, QLineEdit]] = []
        self._audio_rows: list[tuple[dict, NoWheelComboBox]] = []
        self._draft_profiles: list[dict] = []

        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)
        self.resize(700, 610)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.frame = QFrame(objectName="windowFrame")
        outer.addWidget(self.frame)

        root = QVBoxLayout(self.frame)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Шапка (перетаскивание) ──
        header = QWidget(objectName="titlebar")
        header.setFixedHeight(48)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(18, 0, 12, 0)
        hl.setSpacing(10)

        logo = QLabel()
        logo.setPixmap(make_logo_pixmap(self._theme, 24))
        logo.setFixedSize(24, 24)
        hl.addWidget(logo)
        lang = self.cfg.get("language", "ru")
        hl.addWidget(QLabel(tr(lang, "wiz_title"), objectName="appTitle"))
        hl.addStretch()

        self.close_btn = WinCloseButton()
        self.close_btn.set_icon_color(self._theme["text"])
        self.close_btn.setToolTip("Пропустить настройку")
        self.close_btn.setCursor(Qt.PointingHandCursor)
        self.close_btn.clicked.connect(self._skip)
        hl.addWidget(self.close_btn)
        root.addWidget(header)

        # ── Индикатор прогресса (3 шага) ──
        prog_bar = QWidget()
        pl = QHBoxLayout(prog_bar)
        pl.setContentsMargins(24, 14, 24, 6)
        pl.setSpacing(8)
        self.step_pills: list[QLabel] = []
        for idx, key in enumerate(("wiz_step1", "wiz_step2", "wiz_step3")):
            lbl = QLabel(tr(lang, key), objectName="stepPill")
            lbl.setAlignment(Qt.AlignCenter)
            pl.addWidget(lbl)
            self.step_pills.append(lbl)
            if idx < 2:
                sep = QLabel("—", objectName="muted")
                sep.setAlignment(Qt.AlignCenter)
                pl.addWidget(sep)
        pl.addStretch()
        root.addWidget(prog_bar)

        # ── Стек шагов ──
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_step1())
        self.stack.addWidget(self._build_step2())
        self.stack.addWidget(self._build_step3())
        root.addWidget(self.stack, 1)

        # ── Нижняя панель кнопок ──
        footer = QWidget()
        fl = QHBoxLayout(footer)
        fl.setContentsMargins(24, 10, 24, 18)
        fl.setSpacing(10)

        self.skip_btn = QPushButton(tr(lang, "wiz_skip"))
        self.skip_btn.setCursor(Qt.PointingHandCursor)
        self.skip_btn.clicked.connect(self._skip)
        fl.addWidget(self.skip_btn)

        self.status_lbl = QLabel("", objectName="muted")
        fl.addWidget(self.status_lbl, 1)

        self.back_btn = QPushButton(tr(lang, "wiz_back"))
        self.back_btn.setCursor(Qt.PointingHandCursor)
        self.back_btn.clicked.connect(self._go_back)
        fl.addWidget(self.back_btn)

        self.next_btn = QPushButton(tr(lang, "wiz_next"), objectName="primary")
        self.next_btn.setCursor(Qt.PointingHandCursor)
        self.next_btn.clicked.connect(self._go_next)
        fl.addWidget(self.next_btn)

        self.finish_btn = QPushButton(tr(lang, "wiz_finish"), objectName="primary")
        self.finish_btn.setIcon(get_icon("save", "#FFFFFF", 15))
        self.finish_btn.setCursor(Qt.PointingHandCursor)
        self.finish_btn.clicked.connect(self._finish)
        fl.addWidget(self.finish_btn)

        root.addWidget(footer)

        self.tv_scan_done.connect(self._on_tv_scan_done)
        self.hdmi_scan_done.connect(self._on_hdmi_scan_done)
        self.adb_dl_progress.connect(lambda pct: self.status_lbl.setText(f"Скачивание ADB… {pct}%"))
        self.adb_dl_done.connect(self._on_adb_dl_done)

        self._select_template("console")
        self._set_step(0)

    def _wrap_scroll(self, w: QWidget) -> QScrollArea:
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setWidget(w)
        return sa

    # ── Шаг 1: Выбор сценария ─────────────────────────────────────────────
    def _build_step1(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(24, 12, 24, 12)
        lay.setSpacing(12)

        lay.addWidget(QLabel("Как вы планируете использовать приложение?", objectName="h2"))
        lay.addWidget(QLabel(
            "Выберите готовый шаблон — все профили можно будет отредактировать позже.",
            objectName="muted",
        ))

        self.tpl_cards: dict[str, TemplateCard] = {}
        templates = [
            (
                "console",
                "tv",
                "Консольный режим (ПК + ТВ для игр)",
                "4 профиля: Монитор + Колонки, Монитор + Наушники, ТВ + Звук ТВ, ТВ + Беспроводные наушники. "
                "Автозапуск Steam Big Picture при переключении на ТВ.",
            ),
            (
                "multimonitor",
                "monitor",
                "Мультимонитор (2–3 экрана + ТВ)",
                "2 базовых профиля: Рабочий стол (все мониторы) и Кино / Игры (только ТВ) "
                "с сохранением точной раскладки экранов Windows.",
            ),
            (
                "audio_only",
                "headphones",
                "Только переключение звука",
                "3 профиля без изменения конфигурации экранов: Колонки / Саундбар, "
                "Проводные наушники, Bluetooth-гарнитура / AirPods.",
            ),
        ]
        for key, icon, title, desc in templates:
            card = TemplateCard(key, icon, title, desc)
            card.clicked.connect(self._select_template)
            lay.addWidget(card)
            self.tpl_cards[key] = card

        stream_row = QHBoxLayout()
        stream_row.setSpacing(8)
        self.add_stream_cb = QCheckBox("Добавить плитку стриминга на портативку (Steam Deck / ROG Ally)")
        self.add_stream_cb.setToolTip(
            "Добавит дополнительную плитку «Стриминг (Beta)» поверх выбранного шаблона. "
            "Монитор ПК автоматически вернётся при отключении виртуального дисплея."
        )
        beta_badge = QLabel("BETA")
        beta_badge.setStyleSheet(
            f"background: {self._theme['accent_soft']}; border: 1px solid {self._theme['accent_alt']}; "
            f"color: {self._theme['accent_alt']}; font-weight: 700; font-size: 7.5pt; "
            f"padding: 2px 7px; border-radius: 6px; letter-spacing: 0.6px;"
        )
        stream_row.addWidget(self.add_stream_cb)
        stream_row.addWidget(beta_badge)
        stream_row.addStretch()
        lay.addLayout(stream_row)

        lay.addStretch()
        return self._wrap_scroll(w)

    def _select_template(self, key: str):
        self._template_key = key
        for k, card in self.tpl_cards.items():
            card.set_selected(k == key, self._theme)

    # ── Шаг 2: Экраны и Smart TV ──────────────────────────────────────────
    def _build_step2(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(24, 12, 24, 12)
        lay.setSpacing(12)

        # Заглушка для audio_only
        self.audio_only_card, aol = make_card(
            "Переключение экранов отключено",
            "В сценарии «Только переключение звука» конфигурация мониторов не меняется. Нажмите «Далее →» для привязки аудиоустройств.",
        )
        lay.addWidget(self.audio_only_card)

        # Блок экранов
        self.displays_card, dl = make_card(
            "Обнаруженные экраны Windows",
            "Задайте понятные названия вашим экранам (используются в плитках профилей).",
        )
        self.displays_grid = QGridLayout()
        self.displays_grid.setSpacing(8)
        self.displays_grid.setColumnStretch(1, 1)
        dl.addLayout(self.displays_grid)

        topo_row = QHBoxLayout()
        self.capture_topo_btn = QPushButton("Запомнить текущую раскладку экранов для рабочего стола")
        self.capture_topo_btn.setCursor(Qt.PointingHandCursor)
        self.capture_topo_btn.clicked.connect(self._capture_desktop_topo)
        self.topo_status_lbl = QLabel("", objectName="muted")
        topo_row.addWidget(self.capture_topo_btn)
        topo_row.addWidget(self.topo_status_lbl, 1)
        dl.addLayout(topo_row)
        lay.addWidget(self.displays_card)

        # Блок Smart TV (ADB / WoL)
        self.tv_card, tvl = make_card(
            "Управление Smart TV (ADB и Wake-on-LAN, опционально)",
            "Нужно только если хотите автоматически переводить ТВ на HDMI и будить его по сети.",
        )
        g = QGridLayout()
        g.setHorizontalSpacing(10)
        g.setVerticalSpacing(8)
        g.setColumnStretch(1, 1)

        g.addWidget(QLabel("IP-адрес ТВ:"), 0, 0)
        self.wiz_adb_ip = NoWheelComboBox()
        self.wiz_adb_ip.setEditable(True)
        self.wiz_adb_ip.setInsertPolicy(QComboBox.NoInsert)
        self.wiz_adb_ip.setEditText(self.cfg.get("adb_ip", ""))
        self.wiz_adb_ip.lineEdit().setPlaceholderText("например 192.168.1.50")
        g.addWidget(self.wiz_adb_ip, 0, 1)

        self.wiz_scan_tv_btn = QPushButton("  Найти ТВ в сети")
        self.wiz_scan_tv_btn.setIcon(get_icon("search", self._theme["text"], 14))
        self.wiz_scan_tv_btn.setFixedWidth(156)
        self.wiz_scan_tv_btn.setCursor(Qt.PointingHandCursor)
        self.wiz_scan_tv_btn.clicked.connect(self._scan_tv)
        g.addWidget(self.wiz_scan_tv_btn, 0, 2)

        g.addWidget(QLabel("MAC-адрес (WoL):"), 1, 0)
        self.wiz_tv_mac = QLineEdit(self.cfg.get("tv_mac", ""))
        self.wiz_tv_mac.setPlaceholderText("опционально, напр. AA:BB:CC:DD:EE:FF")
        g.addWidget(self.wiz_tv_mac, 1, 1, 1, 2)

        g.addWidget(QLabel("Вход HDMI:"), 2, 0)
        self.wiz_hdmi_cb = NoWheelComboBox()
        self.wiz_hdmi_cb.setEditable(True)
        for n in range(1, 5):
            self.wiz_hdmi_cb.addItem(f"HDMI {n} (универсальный keycode)", ("", n))
        g.addWidget(self.wiz_hdmi_cb, 2, 1)

        self.wiz_scan_hdmi_btn = QPushButton("  Найти HDMI")
        self.wiz_scan_hdmi_btn.setIcon(get_icon("hdmi", self._theme["text"], 14))
        self.wiz_scan_hdmi_btn.setFixedWidth(156)
        self.wiz_scan_hdmi_btn.setCursor(Qt.PointingHandCursor)
        self.wiz_scan_hdmi_btn.clicked.connect(self._scan_hdmi)
        g.addWidget(self.wiz_scan_hdmi_btn, 2, 2)
        tvl.addLayout(g)

        self.wiz_help_btn = QPushButton("Как включить отладку по сети на Android TV ▸", objectName="topBtn")
        self.wiz_help_btn.setCursor(Qt.PointingHandCursor)
        self.wiz_help_btn.clicked.connect(self._toggle_help)
        tvl.addWidget(self.wiz_help_btn, alignment=Qt.AlignLeft)

        self.wiz_help_lbl = QLabel(
            "1. Узнайте IP телевизора в «Настройки → Сеть и интернет».\n"
            "2. В «Об устройстве» нажмите 7 раз на «Сборка».\n"
            "3. В «Для разработчиков» включите «Отладка по USB / по сети».",
            objectName="muted",
        )
        self.wiz_help_lbl.setWordWrap(True)
        self.wiz_help_lbl.setVisible(False)
        tvl.addWidget(self.wiz_help_lbl)
        lay.addWidget(self.tv_card)

        lay.addStretch()
        return self._wrap_scroll(w)

    def _populate_step2(self):
        is_audio_only = (self._template_key == "audio_only")
        self.audio_only_card.setVisible(is_audio_only)
        self.displays_card.setVisible(not is_audio_only)
        self.tv_card.setVisible(not is_audio_only)
        if is_audio_only:
            return

        is_multi = (self._template_key == "multimonitor")
        self.capture_topo_btn.setVisible(is_multi)
        self.topo_status_lbl.setVisible(is_multi)

        while self.displays_grid.count():
            item = self.displays_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._display_name_edits.clear()

        displays = backend.list_connected_displays()
        if not displays:
            self.displays_grid.addWidget(QLabel("Экраны не обнаружены", objectName="muted"), 0, 0)
            return

        is_en = (self.cfg.get("language") == "en")
        for i, d in enumerate(displays):
            st = "active" if (is_en and d["active"]) else ("off" if is_en else ("активен" if d["active"] else "выкл"))
            info = QLabel(f"{d['name']} ({d['resolution']}, {st})")
            default_alias = ("Primary Monitor" if is_en else "Основной монитор") if d["primary"] or i == 0 else (
                ("TV" if is_en else "ТВ") if "tv" in d["name"].lower() else (f"Monitor {i + 1}" if is_en else f"Монитор {i + 1}")
            )
            edit = QLineEdit(default_alias)
            self.displays_grid.addWidget(info, i, 0)
            self.displays_grid.addWidget(edit, i, 1)
            self._display_name_edits.append((d, edit))

    def _capture_desktop_topo(self):
        try:
            self._desktop_topology = backend.capture_current_topology()
            self.topo_status_lbl.setText(f"✓ {self._desktop_topology['label']}")
        except Exception as e:  # noqa: BLE001
            self.topo_status_lbl.setText(f"Ошибка: {e}")

    def _toggle_help(self):
        vis = not self.wiz_help_lbl.isVisible()
        self.wiz_help_lbl.setVisible(vis)
        self.wiz_help_btn.setText(
            "Как включить отладку по сети на Android TV ▾" if vis else "Как включить отладку по сети на Android TV ▸"
        )

    def _ensure_adb(self, next_action: str) -> bool:
        if backend.adb_path():
            return True
        if not ask_download_adb(self, self._theme):
            return False
        self.wiz_scan_tv_btn.setEnabled(False)
        self.wiz_scan_hdmi_btn.setEnabled(False)
        self.status_lbl.setText("Скачивание ADB с сервера Google…")
        threading.Thread(
            target=lambda: self.adb_dl_done.emit(*backend.download_adb(self.adb_dl_progress.emit), next_action),
            daemon=True,
        ).start()
        return False

    def _on_adb_dl_done(self, ok: bool, msg: str, next_action: str):
        self.wiz_scan_tv_btn.setEnabled(True)
        self.wiz_scan_hdmi_btn.setEnabled(True)
        if not ok:
            self.status_lbl.setText(f"Ошибка загрузки ADB: {msg}")
            return
        self.status_lbl.setText("ADB установлен")
        if next_action == "scan_tv":
            self._scan_tv()
        elif next_action == "scan_hdmi":
            self._scan_hdmi()

    def _scan_tv(self):
        if not self._ensure_adb("scan_tv"):
            return
        self.wiz_scan_tv_btn.setEnabled(False)
        self.status_lbl.setText("Поиск ТВ в локальной сети…")
        threading.Thread(
            target=lambda: self.tv_scan_done.emit(backend.scan_adb_devices()),
            daemon=True,
        ).start()

    def _on_tv_scan_done(self, ips: list[str]):
        self.wiz_scan_tv_btn.setEnabled(True)
        self.wiz_adb_ip.blockSignals(True)
        cur = self.wiz_adb_ip.currentText().strip()
        self.wiz_adb_ip.clear()
        self.wiz_adb_ip.addItems(ips)
        self.wiz_adb_ip.setEditText(cur or (ips[0] if ips else ""))
        self.wiz_adb_ip.blockSignals(False)
        self.status_lbl.setText(f"Найдено: {', '.join(ips)}" if ips else "Устройства с ADB (5555) не найдены")

    def _scan_hdmi(self):
        if not self._ensure_adb("scan_hdmi"):
            return
        ip = self.wiz_adb_ip.currentText().strip()
        if not ip:
            self.status_lbl.setText("Сначала введите или найдите IP телевизора")
            return
        self.wiz_scan_hdmi_btn.setEnabled(False)
        self.status_lbl.setText(f"Чтение входов HDMI с {ip}…")
        threading.Thread(
            target=lambda: self.hdmi_scan_done.emit(backend.adb_discover_hdmi_inputs(ip)),
            daemon=True,
        ).start()

    def _on_hdmi_scan_done(self, inputs: dict):
        self.wiz_scan_hdmi_btn.setEnabled(True)
        if not inputs:
            self.status_lbl.setText("Не удалось получить входы HDMI (проверьте ADB и VPN)")
            return
        self.cfg["adb_hdmi_inputs"] = inputs
        self.wiz_hdmi_cb.clear()
        for label, uri in inputs.items():
            digits = "".join(ch for ch in label if ch.isdigit())
            port_num = int(digits) if digits else 1
            self.wiz_hdmi_cb.addItem(f"{label} (ADB URI)", (uri, port_num))
        for n in range(1, 5):
            self.wiz_hdmi_cb.addItem(f"HDMI {n} (универсальный keycode)", ("", n))
        self.status_lbl.setText(f"Найдены входы: {', '.join(inputs.keys())}")

    # ── Шаг 3: Звук и опции ───────────────────────────────────────────────
    def _build_step3(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(24, 12, 24, 12)
        lay.setSpacing(12)

        c1, cl1 = make_card(
            "Привязка аудиоустройств",
            "Выберите устройство вывода для каждого профиля (или впишите часть имени вручную).",
        )
        self.audio_grid = QGridLayout()
        self.audio_grid.setSpacing(10)
        self.audio_grid.setColumnStretch(1, 1)
        cl1.addLayout(self.audio_grid)

        self.wiz_ref_audio_btn = QPushButton("  Обновить список аудиоустройств")
        self.wiz_ref_audio_btn.setIcon(get_icon("refresh", self._theme["text"], 14))
        self.wiz_ref_audio_btn.setCursor(Qt.PointingHandCursor)
        self.wiz_ref_audio_btn.clicked.connect(self._refresh_audio_combos)
        cl1.addWidget(self.wiz_ref_audio_btn, alignment=Qt.AlignLeft)
        lay.addWidget(c1)

        c2, cl2 = make_card("Игровые и системные опции")
        self.wiz_steam_cb = QCheckBox("Запускать Steam Big Picture при переключении на ТВ (и закрывать на ПК)")
        self.wiz_widget_cb = QCheckBox("Показать компактный виджет на рабочем столе")
        self.wiz_autostart_cb = QCheckBox("Запускать приложение вместе с Windows")
        self.wiz_autostart_cb.setChecked(is_autostart(bool(self.cfg.get("autostart"))))

        apply_row = QHBoxLayout()
        apply_row.addWidget(QLabel("Режим сохранения:"))
        self.wiz_apply_cb = NoWheelComboBox()
        self.wiz_apply_cb.addItem("Добавить новые плитки к текущим", "append")
        self.wiz_apply_cb.addItem("Создать конфигурацию с нуля (заменить текущие)", "replace")
        apply_row.addWidget(self.wiz_apply_cb, 1)
        self.wiz_apply_wrap = QWidget()
        self.wiz_apply_wrap.setLayout(apply_row)
        apply_row.setContentsMargins(0, 4, 0, 0)

        cl2.addWidget(self.wiz_steam_cb)
        cl2.addWidget(self.wiz_widget_cb)
        cl2.addWidget(self.wiz_autostart_cb)
        cl2.addWidget(self.wiz_apply_wrap)
        lay.addWidget(c2)

        lay.addStretch()
        return self._wrap_scroll(w)

    def _build_draft_profiles(self) -> list[dict]:
        is_en = (self.cfg.get("language") == "en")
        mon_name = "Primary Monitor" if is_en else "Монитор"
        tv_name = "TV" if is_en else "ТВ"
        if self._display_name_edits:
            mon_name = self._display_name_edits[0][1].text().strip() or mon_name
            if len(self._display_name_edits) > 1:
                tv_name = self._display_name_edits[1][1].text().strip() or tv_name

        if self._template_key == "console":
            profs = [
                {
                    "id": "pc_soundbar",
                    "title": f"{mon_name} + Speakers" if is_en else f"{mon_name} + Колонки",
                    "short_title": "Speakers" if is_en else "Колонки",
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
                    "title": f"{mon_name} + Headphones" if is_en else f"{mon_name} + Наушники",
                    "short_title": "Headphones" if is_en else "Наушники",
                    "kind": "pc",
                    "audio_icon": "headphones",
                    "display_mode": "simple",
                    "simple_display": "internal",
                    "topology_data": None,
                    "audio_keyword": "Realtek",
                    "hotkey": "ctrl+alt+page down",
                    "steam_big_picture": "none",
                },
                {
                    "id": "tv_audio",
                    "title": f"{tv_name} + TV Audio" if is_en else f"{tv_name} + Звук ТВ",
                    "short_title": "TV Audio" if is_en else "Звук ТВ",
                    "kind": "tv",
                    "audio_icon": "tv",
                    "display_mode": "simple",
                    "simple_display": "external",
                    "topology_data": None,
                    "audio_keyword": "HDMI",
                    "hotkey": "ctrl+page up",
                    "steam_big_picture": "open",
                },
                {
                    "id": "tv_airpods",
                    "title": f"{tv_name} + Wireless Headphones" if is_en else f"{tv_name} + Беспроводные наушники",
                    "short_title": "BT Audio" if is_en else "BT Наушники",
                    "kind": "tv",
                    "audio_icon": "airpods",
                    "display_mode": "simple",
                    "simple_display": "external",
                    "topology_data": None,
                    "audio_keyword": "AirPods",
                    "hotkey": "ctrl+alt+page up",
                    "steam_big_picture": "open",
                },
            ]
        elif self._template_key == "multimonitor":
            topo = self._desktop_topology
            if topo is None:
                try:
                    topo = backend.capture_current_topology()
                except Exception:  # noqa: BLE001
                    topo = None
            profs = [
                {
                    "id": "desktop_all",
                    "title": "Рабочий стол (все мониторы)",
                    "short_title": "Рабочий стол",
                    "kind": "pc",
                    "audio_icon": "soundbar",
                    "display_mode": "topology" if topo else "simple",
                    "simple_display": "internal",
                    "topology_data": topo,
                    "audio_keyword": "Realtek",
                    "hotkey": "ctrl+page down",
                    "steam_big_picture": "none",
                },
                {
                    "id": "tv_cinema",
                    "title": f"Кино / Игры ({tv_name})",
                    "short_title": tv_name,
                    "kind": "tv",
                    "audio_icon": "tv",
                    "display_mode": "simple",
                    "simple_display": "external",
                    "topology_data": None,
                    "audio_keyword": "HDMI",
                    "hotkey": "ctrl+page up",
                    "steam_big_picture": "none",
                },
            ]
        else:
            # audio_only
            profs = [
                {
                    "id": "audio_speakers",
                    "title": "Колонки / Саундбар",
                    "short_title": "Колонки",
                    "kind": "pc",
                    "audio_icon": "soundbar",
                    "display_mode": "none",
                    "simple_display": "internal",
                    "topology_data": None,
                    "audio_keyword": "Redmi",
                    "hotkey": "ctrl+1",
                    "steam_big_picture": "none",
                },
                {
                    "id": "audio_wired",
                    "title": "Проводные наушники",
                    "short_title": "Наушники",
                    "kind": "pc",
                    "audio_icon": "headphones",
                    "display_mode": "none",
                    "simple_display": "internal",
                    "topology_data": None,
                    "audio_keyword": "Realtek",
                    "hotkey": "ctrl+2",
                    "steam_big_picture": "none",
                },
                {
                    "id": "audio_bt",
                    "title": "Bluetooth-гарнитура / AirPods",
                    "short_title": "Bluetooth",
                    "kind": "pc",
                    "audio_icon": "airpods",
                    "display_mode": "none",
                    "simple_display": "internal",
                    "topology_data": None,
                    "audio_keyword": "AirPods",
                    "hotkey": "ctrl+3",
                    "steam_big_picture": "none",
                },
            ]

        if self.add_stream_cb.isChecked():
            profs.append({
                "id": "stream_deck",
                "title": "Streaming (Beta)" if is_en else "Стриминг (Beta)",
                "short_title": "Streaming" if is_en else "Стриминг",
                "kind": "stream",
                "audio_icon": "gamepad",
                "display_mode": "simple",
                "simple_display": "external",
                "topology_data": None,
                "audio_keyword": "",
                "hotkey": "",
                "steam_big_picture": "open",
            })
        return profs

    def _populate_step3(self):
        self._draft_profiles = self._build_draft_profiles()
        while self.audio_grid.count():
            item = self.audio_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._audio_rows.clear()

        for i, prof in enumerate(self._draft_profiles):
            cb = NoWheelComboBox()
            cb.setEditable(True)
            cb.setInsertPolicy(QComboBox.NoInsert)
            ak = prof.get("audio_keyword", "")
            cb.setEditText("Не менять (авто)" if (not ak and prof.get("kind") == "stream") else ak)
            self.audio_grid.addWidget(QLabel(prof["title"]), i, 0)
            self.audio_grid.addWidget(cb, i, 1)
            self._audio_rows.append((prof, cb))

        self._refresh_audio_combos()
        self.wiz_steam_cb.setVisible(self._template_key != "audio_only" or self.add_stream_cb.isChecked())
        self.wiz_steam_cb.setChecked(self._template_key == "console" or self.add_stream_cb.isChecked())
        has_existing = bool(self.cfg.get("setup_completed")) and bool(self.cfg.get("profiles"))
        self.wiz_apply_wrap.setVisible(has_existing)
        self.wiz_apply_cb.setCurrentIndex(0 if has_existing else 1)

    def _refresh_audio_combos(self):
        try:
            names = [n for n, _ in backend.list_active_outputs()]
        except Exception:  # noqa: BLE001
            names = []
        for _, cb in self._audio_rows:
            cur = cb.currentText()
            cb.blockSignals(True)
            cb.clear()
            cb.addItem("Не менять (авто)")
            cb.addItems(names)
            cb.setEditText(cur)
            cb.blockSignals(False)

    # ── Навигация шагов ───────────────────────────────────────────────────
    def _set_step(self, idx: int):
        self.stack.setCurrentIndex(idx)
        for i, pill in enumerate(self.step_pills):
            state = "active" if i == idx else ("done" if i < idx else "pending")
            pill.setProperty("state", state)
            pill.style().unpolish(pill)
            pill.style().polish(pill)

        self.skip_btn.setVisible(idx == 0)
        self.back_btn.setVisible(idx > 0)
        self.next_btn.setVisible(idx < 2)
        self.finish_btn.setVisible(idx == 2)
        self.status_lbl.setText("")

    def _go_next(self):
        cur = self.stack.currentIndex()
        if cur == 0:
            self._populate_step2()
            self._set_step(1)
        elif cur == 1:
            self._populate_step3()
            self._set_step(2)

    def _go_back(self):
        cur = self.stack.currentIndex()
        if cur > 0:
            self._set_step(cur - 1)

    def _skip(self):
        self.cfg["setup_completed"] = True
        try:
            save_config(self.cfg)
        except Exception:  # noqa: BLE001
            pass
        self.accept()

    def _finish(self):
        steam_enabled = self.wiz_steam_cb.isChecked() and (self._template_key != "audio_only" or self.add_stream_cb.isChecked())
        for prof, cb in self._audio_rows:
            raw_ak = cb.currentText().strip()
            prof["audio_keyword"] = "" if raw_ak == "Не менять (авто)" else raw_ak
            if prof["kind"] in ("tv", "stream"):
                prof["steam_big_picture"] = "open" if steam_enabled else "none"
            else:
                prof["steam_big_picture"] = "none"

        mode = self.wiz_apply_cb.currentData() if self.wiz_apply_wrap.isVisible() else "replace"
        if mode == "append":
            existing = list(self.cfg.get("profiles") or [])
            existing_ids = {p.get("id") for p in existing}
            for p in copy.deepcopy(self._draft_profiles):
                if p["id"] in existing_ids:
                    # Не перезаписываем существующие, но если добавлен новый стрим/профиль — дописываем с уникальным id
                    continue
                existing.append(p)
                existing_ids.add(p["id"])
            self.cfg["profiles"] = existing
        else:
            self.cfg["profiles"] = copy.deepcopy(self._draft_profiles)
        if self._template_key != "audio_only":
            self.cfg["adb_ip"] = self.wiz_adb_ip.currentText().strip()
            self.cfg["tv_mac"] = self.wiz_tv_mac.text().strip()
            h_data = self.wiz_hdmi_cb.currentData()
            if isinstance(h_data, tuple):
                self.cfg["adb_hdmi_uri"] = h_data[0]
                self.cfg["adb_hdmi_port"] = h_data[1]
            self.cfg["adb_hdmi1"] = bool(self.cfg["adb_ip"])

        if self.wiz_widget_cb.isChecked():
            self.cfg["widget_mode"] = "desktop"
        elif self.cfg.get("widget_mode") == "desktop":
            self.cfg["widget_mode"] = "popup"

        self.cfg["autostart"] = self.wiz_autostart_cb.isChecked()
        try:
            set_autostart(self.cfg["autostart"])
        except Exception:  # noqa: BLE001
            pass

        self.cfg["setup_completed"] = True
        self.cfg["last_profile"] = ""
        save_config(self.cfg)
        self.accept()

    # ── Перетаскивание за шапку ───────────────────────────────────────────
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and e.position().y() <= 48:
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
