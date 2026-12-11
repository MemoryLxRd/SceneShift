# -*- coding: utf-8 -*-
"""
Контроллер переключения динамических профилей, мост потоков → GUI и менеджер хоткеев.
"""
from __future__ import annotations

import copy
import logging
import threading
import time

import keyboard
from PySide6.QtCore import QObject, QTimer, Signal

import backend
from config import find_profile, get_profiles, profile_subtitle, save_config
from ui.i18n import get_profile_display_name, tr

log = logging.getLogger("SceneShift")


class Bridge(QObject):
    osd = Signal(str, str, str)            # title, subtitle, state (wait|ok|error|info)
    hotkey = Signal(str)                   # profile id
    confirm_stream = Signal(str)           # запрос подтверждения перед отключением монитора
    virtual_wait_changed = Signal(bool, str)  # (active, text) индикатор ожидания виртуального экрана
    tv_wait_changed = Signal(bool, str, str)  # (active, pid, text) индикатор ожидания включения ТВ
    tv_mac_discovered = Signal(str)        # автоопределённый MAC-адрес ТВ
    schedule_bp_close = Signal()           # отложенное закрытие Steam Big Picture (1.2 с)
    hotkey_recorded = Signal(str, str)     # profile id (or '__return__'), combo
    status = Signal(str)


class Controller(QObject):
    profile_changed = Signal(str)

    def __init__(self, bridge: Bridge, cfg: dict):
        super().__init__()
        self.bridge = bridge
        self.cfg = cfg
        self._cancel: threading.Event | None = None
        self._lock = threading.Lock()
        self._task_id = 0
        self.waiting_for_virtual_display = False
        self.tv_waiting = False
        self._tv_wait_pid = ""
        self.stream_active = False
        self._steam_bp_active_by_us = False
        self.bridge.schedule_bp_close.connect(self._schedule_bp_close_on_main)

    def _schedule_bp_close_on_main(self) -> None:
        QTimer.singleShot(
            1200,
            lambda: threading.Thread(
                target=backend.close_steam_big_picture,
                daemon=True,
                name="steam-bp-close",
            ).start(),
        )

    def detect_active_profile(self) -> str:
        """Определить активный профиль по текущему дефолтному аудиоустройству Windows."""
        cur_audio = backend.get_default_output_name().lower()
        profs = get_profiles(self.cfg)
        if cur_audio:
            last_id = self.cfg.get("last_profile", "")
            matches = [
                p for p in profs
                if (p.get("audio_keyword") or "").strip().lower() in cur_audio
                and (p.get("audio_keyword") or "").strip()
            ]
            if matches:
                # Если последний профиль среди совпадений — отдаём ему приоритет
                for m in matches:
                    if m["id"] == last_id:
                        return last_id
                return matches[0]["id"]
        last_id = self.cfg.get("last_profile", "")
        if last_id and find_profile(self.cfg, last_id):
            return last_id
        return ""

    def _resolve_steam_action(self, prof: dict, prev_prof: dict | None) -> str:
        """Определяет безопасное действие со Steam Big Picture для перехода prev_prof -> prof."""
        raw = prof.get("steam_big_picture") or "none"
        if raw == "open":
            self._steam_bp_active_by_us = True
            return "open"
        came_from_bp = bool(
            self._steam_bp_active_by_us
            or (
                prev_prof is not None
                and prev_prof.get("id") != prof.get("id")
                and prev_prof.get("steam_big_picture") == "open"
            )
        )
        self._steam_bp_active_by_us = False
        if came_from_bp and (prof.get("kind") == "pc" or raw == "close"):
            return "close"
        return "none"

    def _is_stale(self, task_id: int, cancel: threading.Event) -> bool:
        """Возвращает True, если задача отменена или заменена более новой."""
        return cancel.is_set() or (self._task_id != task_id)

    def activate(self, pid: str, from_hotkey: bool = False, skip_confirm: bool = False) -> None:
        prof = find_profile(self.cfg, pid)
        if not prof:
            log.warning("Профиль %r не найден", pid)
            return

        is_stream = prof.get("kind") == "stream"

        # Toggle-режим: повторное нажатие хоткея активного или ожидающего стриминга возвращает на рабочий стол
        if from_hotkey and is_stream and (self.waiting_for_virtual_display or self.cfg.get("last_profile") == pid):
            log.info("Toggle стриминга %r → возврат на рабочий стол", pid)
            self.return_to_desktop()
            return

        virt_now = backend.find_active_virtual_display() if is_stream else None

        # Если виртуальный дисплей уже активен — спрашиваем подтверждение перед гашением физических мониторов
        if (is_stream
                and virt_now is not None
                and not skip_confirm
                and not self.cfg.get("skip_stream_warning", False)):
            self.bridge.confirm_stream.emit(pid)
            return

        keyword = (prof.get("audio_keyword") or "").strip()
        lang = self.cfg.get("language", "ru")
        title = get_profile_display_name(prof, lang)
        log.info("=== Профиль: %s (аудио: %r, режим: %s, kind: %s)", title, keyword, prof.get("display_mode"), prof.get("kind"))

        with self._lock:
            self._task_id += 1
            task_id = self._task_id
            if self._cancel:
                self._cancel.set()
            cancel = threading.Event()
            self._cancel = cancel
        self.stream_active = False
        self.tv_waiting = False
        self._tv_wait_pid = ""
        self.bridge.tv_wait_changed.emit(False, "", "")

        prev_pid = self.cfg.get("last_profile", "")
        prev_prof = find_profile(self.cfg, prev_pid) if prev_pid else None
        steam_action = self._resolve_steam_action(prof, prev_prof)

        if prof.get("kind") == "pc":
            self.cfg["last_desktop_profile"] = pid
        self.cfg["last_profile"] = pid
        try:
            save_config(self.cfg)
        except Exception:  # noqa: BLE001
            pass
        self.profile_changed.emit(pid)

        if is_stream and virt_now is None:
            self.waiting_for_virtual_display = True
            wait_msg = "⏳ Ожидание виртуального экрана... Запустите стрим с виртуальным дисплеем на портативке"
            self.bridge.virtual_wait_changed.emit(True, wait_msg)
            self.bridge.osd.emit("⏳ Ожидание виртуального экрана...", "Запустите стрим с виртуальным дисплеем на портативке", "wait")
        else:
            self.waiting_for_virtual_display = False
            self.bridge.virtual_wait_changed.emit(False, "")
            disp_label = profile_subtitle(prof)
            if prof.get("kind") == "tv":
                sub = "Проверка готовности ТВ…"
                self.bridge.osd.emit(f"{title} ({disp_label})", sub, "info")
            else:
                sub = f"Ожидание аудио: {keyword}…" if keyword else "Переключение экрана…"
                self.bridge.osd.emit(f"{title} ({disp_label})", sub, "wait" if keyword else "info")

        threading.Thread(
            target=self._worker,
            args=(copy.deepcopy(prof), cancel, virt_now, steam_action, task_id),
            daemon=True,
            name=f"profile-{pid}",
        ).start()

    def return_to_desktop(self) -> None:
        """Сбросить ожидание виртуального экрана/ТВ, вернуть физический монитор (kind=='pc') и звук."""
        prev_pid = self.cfg.get("last_profile", "")
        prev_prof = find_profile(self.cfg, prev_pid) if prev_pid else None
        should_close_bp = bool(
            self.stream_active
            or self._steam_bp_active_by_us
            or (prev_prof is not None and prev_prof.get("steam_big_picture") == "open")
        )

        self.stream_active = False
        self._steam_bp_active_by_us = False
        with self._lock:
            self._task_id += 1
            if self._cancel:
                self._cancel.set()
                self._cancel = None
        self.waiting_for_virtual_display = False
        self.tv_waiting = False
        self._tv_wait_pid = ""
        self.bridge.virtual_wait_changed.emit(False, "")
        self.bridge.tv_wait_changed.emit(False, "", "")

        # 1. Сначала восстанавливаем физический монитор и переключаем аудиовыход
        target = self.cfg.get("last_desktop_profile") or ""
        prof = find_profile(self.cfg, target) if target else None
        if not prof or prof.get("kind") != "pc":
            profs = get_profiles(self.cfg)
            prof = next((p for p in profs if p.get("kind") == "pc"), profs[0] if profs else None)
        if prof and prof.get("kind") != "stream":
            self.activate(prof["id"], skip_confirm=True)
        else:
            backend.display_switch("internal")
            self.bridge.osd.emit("Рабочий стол", "✓ Физический монитор восстановлен", "ok")

        # 2. Через 1.2 секунды после переключения монитора штатно закрываем Big Picture
        if should_close_bp:
            self.bridge.schedule_bp_close.emit()

    def _switch_audio_once(self, keyword: str) -> tuple[bool, str]:
        with backend.ComThread():
            found = backend.find_active_output(keyword)
            if not found:
                return False, ""
            name, dev_id = found
            ok, how = backend.set_default_output(dev_id, name)
            if ok:
                log.info("Аудио → %s (%s)", name, how)
            else:
                log.error("Не удалось переключить звук на %s", name)
            return ok, name

    def _worker_stream(self, prof: dict, cancel: threading.Event, virt_now: dict | None, steam_action: str = "none") -> None:
        pid = prof.get("id", "")
        title = get_profile_display_name(prof, self.cfg.get("language", "ru"))
        keyword = (prof.get("audio_keyword") or "").strip()

        # 1. Опционально переключаем звук и запускаем Steam Big Picture
        audio_switched_name = ""
        if keyword:
            try:
                ok_a, audio_switched_name = self._switch_audio_once(keyword)
                if not ok_a:
                    audio_switched_name = ""
            except Exception as e:  # noqa: BLE001
                log.warning("stream audio switch error: %s", e)

        if steam_action in ("open", "close"):
            threading.Thread(
                target=backend.apply_steam_big_picture,
                args=(steam_action,),
                daemon=True,
                name="steam-bp",
            ).start()

        # 2. Если виртуальный дисплей ещё не найден — бессрочное ожидание (раз в 1 с)
        virt = virt_now
        if virt is None:
            while not cancel.is_set():
                virt = backend.find_active_virtual_display()
                if virt is not None:
                    break
                cancel.wait(1.0)
            if cancel.is_set() or virt is None:
                return

            self.waiting_for_virtual_display = False
            self.bridge.virtual_wait_changed.emit(False, "")

            # Повторно пробуем переключить звук, если аудиоустройство появилось вместе с виртуальным экраном
            if keyword and not audio_switched_name:
                try:
                    ok_a, audio_switched_name = self._switch_audio_once(keyword)
                    if not ok_a:
                        audio_switched_name = ""
                except Exception:  # noqa: BLE001
                    pass

            # Если предупреждение не отключено — показываем его перед гашением физических мониторов
            if not self.cfg.get("skip_stream_warning", False):
                self.bridge.confirm_stream.emit(pid)
                return

        if cancel.is_set():
            return

        # 3. Переводим вывод на виртуальный экран (Primary 0, 0) и отключаем все физические мониторы
        ok_v, info_v = backend.switch_to_virtual_display_only(virt)
        if cancel.is_set():
            return
        if ok_v:
            msg = f"✓ Виртуальный экран: {info_v}"
            if audio_switched_name:
                msg += f" · Звук: {audio_switched_name}"
            self.bridge.osd.emit(title, msg, "ok")
            self.stream_active = True
            while not cancel.is_set() and self.stream_active:
                cancel.wait(1.2)
                if cancel.is_set() or not self.stream_active:
                    break
                if backend.find_active_virtual_display() is None:
                    log.info("Виртуальный дисплей отключён → автовозврат на рабочий стол")
                    self.stream_active = False
                    self.return_to_desktop()
                    return
        else:
            self.bridge.osd.emit(title, f"Ошибка виртуального экрана: {info_v}", "error")

    def _try_switch_output(self, title: str, keyword: str, cancel: threading.Event) -> bool:
        """Пытается найти и переключить аудиоустройство по keyword. Возвращает True, если устройство найдено."""
        ok, name = self._switch_output_silent(keyword)
        if not name:
            return False
        if cancel.is_set():
            return True
        if ok:
            self.bridge.osd.emit(title, f"✓ Готово: звук переведён на {name}", "ok")
        else:
            self.bridge.osd.emit("Ошибка переключения звука", name, "error")
        return True

    def _watch_tv_hdmi_audio(
        self,
        title: str,
        keyword: str,
        cancel: threading.Event,
        duration: float = 8.0,
        interval: float = 1.5,
    ) -> None:
        """Фоновый повторный захват HDMI-аудио ТВ (8 сек с шагом 1.5 сек) без блокировки UI."""
        deadline = time.monotonic() + duration
        with backend.ComThread():
            if cancel.is_set():
                return
            if self._try_switch_output(title, keyword, cancel):
                return
            self.bridge.osd.emit(title, f"Ожидание HDMI-аудио: {keyword}…", "wait")
            while not cancel.is_set() and time.monotonic() < deadline:
                if cancel.wait(interval):
                    return
                if self._try_switch_output(title, keyword, cancel):
                    return
        if not cancel.is_set():
            log.warning("Таймаут: HDMI-устройство %r не появилось за %s с", keyword, int(duration))
            self.bridge.osd.emit(
                "Аудиоустройство не найдено",
                f"«{keyword}» не появилось за {int(duration)} с",
                "error",
            )

    def _apply_display(self, prof: dict, title: str, cancel: threading.Event) -> bool:
        """Применяет конфигурацию экрана для профилей pc/tv."""
        dm = prof.get("display_mode", "simple")
        if dm == "none":
            return True
        if dm == "topology" and isinstance(prof.get("topology_data"), dict):
            ok_disp, info_disp = backend.apply_topology(prof["topology_data"])
            if not ok_disp and not cancel.is_set():
                self.bridge.osd.emit(title, f"Ошибка раскладки: {info_disp}", "error")
            return ok_disp
        mode = prof.get("simple_display") or ("external" if prof.get("kind") == "tv" else "internal")
        if self.cfg.get("swap_displays"):
            mode = "external" if mode == "internal" else "internal"
        return backend.display_switch(mode)

    def _switch_output_silent(self, keyword: str) -> tuple[bool, str]:
        """Пробует найти и переключить аудиовыход по keyword без отправки OSD."""
        try:
            found = backend.find_active_output(keyword)
        except Exception as e:  # noqa: BLE001
            log.warning("enum error: %s", e)
            return False, ""
        if not found:
            return False, ""
        name, dev_id = found
        ok, how = backend.set_default_output(dev_id, name)
        if ok:
            log.info("Аудио → %s (%s)", name, how)
        else:
            log.error("Не удалось переключить звук на %s", name)
        return ok, name

    def _maybe_capture_tv_mac(self, adb_ip: str) -> str:
        """Если MAC-адрес ТВ ещё не задан, определяет его (arp / adb) и сохраняет в config.json."""
        if not adb_ip or (self.cfg.get("tv_mac") or "").strip():
            return ""
        mac = backend.discover_tv_mac(adb_ip)
        if not mac:
            return ""
        self.cfg["tv_mac"] = mac
        try:
            save_config(self.cfg)
        except Exception:  # noqa: BLE001
            pass
        log.info("Автоматически определён MAC-адрес ТВ: %s", mac)
        self.bridge.tv_mac_discovered.emit(mac)
        return mac

    def _wait_and_switch_tv_audio(
        self,
        keyword: str,
        cancel: threading.Event,
        task_id: int,
        duration: float = 8.0,
        interval: float = 0.8,
    ) -> tuple[bool, str]:
        """Ожидает появления HDMI-аудио до duration сек с шагом interval и проверкой отмены."""
        if not keyword:
            return True, ""
        deadline = time.monotonic() + duration
        with backend.ComThread():
            while not self._is_stale(task_id, cancel):
                ok_a, audio_name = self._switch_output_silent(keyword)
                if ok_a:
                    return True, audio_name
                if time.monotonic() >= deadline:
                    break
                if cancel.wait(interval) or self._is_stale(task_id, cancel):
                    return False, ""
        return False, ""

    def _worker_tv(self, prof: dict, cancel: threading.Event, steam_action: str, task_id: int) -> None:
        """Фоновый сценарий для ТВ: мгновенная попытка + неблокирующее ожидание до 5 минут (2.0 с)."""
        TV_WAIT_TIMEOUT = 300.0
        TV_POLL_INTERVAL = 2.0
        EDID_STABILIZE_SEC = 0.8

        pid = prof.get("id", "")
        title = get_profile_display_name(prof, self.cfg.get("language", "ru"))
        keyword = (prof.get("audio_keyword") or "").strip()
        tv_mac = (self.cfg.get("tv_mac") or "").strip()
        adb_ip = (self.cfg.get("adb_ip") or "").strip()
        switch_hdmi = bool(self.cfg.get("adb_hdmi1", True))
        hdmi_port = int(self.cfg.get("adb_hdmi_port") or 1)
        hdmi_uri = (self.cfg.get("adb_hdmi_uri") or "").strip()
        if not hdmi_uri:
            hdmi_inputs = self.cfg.get("adb_hdmi_inputs") or {}
            if isinstance(hdmi_inputs, dict):
                hdmi_uri = (hdmi_inputs.get(f"HDMI {hdmi_port}") or "").strip()
        is_en = (self.cfg.get("language") == "en")

        def _launch_steam_if_needed() -> None:
            if steam_action == "open" and not self._is_stale(task_id, cancel):
                threading.Thread(
                    target=backend.apply_steam_big_picture,
                    args=("open",),
                    daemon=True,
                    name="steam-bp",
                ).start()

        # Шаг 1. Мгновенные действия: Wake-on-LAN и первичная проверка готовности ТВ
        if tv_mac:
            threading.Thread(target=backend.send_wol, args=(tv_mac,), daemon=True, name="wol").start()

        if self._is_stale(task_id, cancel):
            return

        phys_init = backend.list_physical_displays()
        adb_ok = backend.adb_probe(adb_ip) if adb_ip else None
        audio_now = None
        if keyword:
            with backend.ComThread():
                try:
                    audio_now = backend.find_active_output(keyword)
                except Exception:  # noqa: BLE001
                    audio_now = None

        tv_likely_on = bool(audio_now) or (adb_ok is True) or (not adb_ip and len(phys_init) >= 2)
        if tv_likely_on and not self._is_stale(task_id, cancel):
            ok_disp = self._apply_display(prof, title, cancel)
            if cancel.wait(EDID_STABILIZE_SEC) or self._is_stale(task_id, cancel):
                return
            audio_ok, audio_name = self._wait_and_switch_tv_audio(
                keyword, cancel, task_id, duration=8.0, interval=0.8
            )
            adb_done = True
            if adb_ip and not self._is_stale(task_id, cancel):
                adb_done, _ = backend.adb_switch_hdmi_quick(
                    adb_ip, switch_hdmi, hdmi_uri, hdmi_port, cancel=cancel, retries=3, interval=1.0
                )
            if self._is_stale(task_id, cancel):
                return
            if adb_ip and not tv_mac:
                self._maybe_capture_tv_mac(adb_ip)
            if ok_disp and audio_ok and adb_done:
                _launch_steam_if_needed()
                done_msg = (
                    f"✓ TV profile active · {audio_name}" if (is_en and audio_name)
                    else ("✓ TV profile activated" if is_en
                          else (f"✓ Профиль ТВ активирован · {audio_name}" if audio_name
                                else "✓ Профиль ТВ активирован"))
                )
                self.bridge.osd.emit(title, done_msg, "ok")
                return

        if self._is_stale(task_id, cancel):
            return

        # Шаг 2. Переход в неблокирующий режим ожидания ТВ (раз в 2.0 с, таймаут 5 минут)
        phys_base = phys_init if phys_init else backend.list_physical_displays()
        base_total = len(phys_base)
        base_active = sum(1 for d in phys_base if d.get("active"))

        self.tv_waiting = True
        self._tv_wait_pid = pid
        wait_msg = tr(self.cfg.get("language"), "tv_wait_banner")
        self.bridge.tv_wait_changed.emit(True, pid, wait_msg)
        self.bridge.osd.emit(title, wait_msg, "wait")

        deadline = time.monotonic() + TV_WAIT_TIMEOUT
        try:
            while not self._is_stale(task_id, cancel) and time.monotonic() < deadline:
                if cancel.wait(TV_POLL_INTERVAL) or self._is_stale(task_id, cancel):
                    return

                adb_ready = backend.adb_probe(adb_ip) if adb_ip else False
                audio_ready = False
                if keyword:
                    with backend.ComThread():
                        try:
                            audio_ready = bool(backend.find_active_output(keyword))
                        except Exception:  # noqa: BLE001
                            audio_ready = False

                phys_now = backend.list_physical_displays()
                now_total = len(phys_now)
                now_active = sum(1 for d in phys_now if d.get("active"))
                disp_ready = (now_total > base_total) or (now_active >= 2 and now_active > base_active)

                if not (adb_ready or audio_ready or disp_ready):
                    continue

                log.info("ТВ обнаружен в системе → активация профиля %s", title)
                if self._is_stale(task_id, cancel):
                    return

                # 1. Применяем топологию/экран ТВ
                self._apply_display(prof, title, cancel)

                # 2. Пауза 0.8 с для стабилизации EDID и ожидание/переключение HDMI-аудио (до 8 с с шагом 0.8 с)
                if cancel.wait(EDID_STABILIZE_SEC) or self._is_stale(task_id, cancel):
                    return

                _, audio_name = self._wait_and_switch_tv_audio(
                    keyword, cancel, task_id, duration=8.0, interval=0.8
                )
                if self._is_stale(task_id, cancel):
                    return

                # 3. Переключение HDMI-входа по ADB (с 3 короткими повторами раз в 1.0 с)
                if adb_ip and not self._is_stale(task_id, cancel):
                    backend.adb_switch_hdmi_quick(
                        adb_ip, switch_hdmi, hdmi_uri, hdmi_port, cancel=cancel, retries=3, interval=1.0
                    )
                    if not tv_mac and not self._is_stale(task_id, cancel):
                        self._maybe_capture_tv_mac(adb_ip)

                if self._is_stale(task_id, cancel):
                    return

                _launch_steam_if_needed()
                self.tv_waiting = False
                self._tv_wait_pid = ""
                self.bridge.tv_wait_changed.emit(False, "", "")
                ok_msg = (
                    f"✓ TV profile activated · {audio_name}" if (is_en and audio_name)
                    else ("✓ TV profile activated" if is_en
                          else (f"✓ Профиль ТВ активирован · {audio_name}" if audio_name
                                else "✓ Профиль ТВ активирован"))
                )
                self.bridge.osd.emit(title, ok_msg, "ok")
                return

            if not self._is_stale(task_id, cancel):
                log.warning("Таймаут ожидания включения ТВ (%s с): %s", int(TV_WAIT_TIMEOUT), title)
                self.bridge.osd.emit(
                    title,
                    "TV did not turn on within 5 min" if is_en else "ТВ не включился за 5 мин",
                    "error",
                )
        finally:
            if self._task_id == task_id and self.tv_waiting:
                self.tv_waiting = False
                self._tv_wait_pid = ""
                self.bridge.tv_wait_changed.emit(False, "", "")

    def _worker(
        self,
        prof: dict,
        cancel: threading.Event,
        virt_now: dict | None = None,
        steam_action: str = "none",
        task_id: int | None = None,
    ) -> None:
        if task_id is None:
            task_id = self._task_id
        if prof.get("kind") == "stream":
            self._worker_stream(prof, cancel, virt_now, steam_action)
            return
        if prof.get("kind") == "tv":
            self._worker_tv(prof, cancel, steam_action, task_id)
            return

        title = get_profile_display_name(prof, self.cfg.get("language", "ru"))
        keyword = (prof.get("audio_keyword") or "").strip()
        timeout = float(self.cfg.get("wait_timeout", 45))

        # 2. Переключение экранов (topology, simple или none; DisplaySwitch только для pc)
        self._apply_display(prof, title, cancel)

        # 3. Steam Big Picture (запуск сразу или отложенное закрытие через 1.2 с)
        if steam_action == "open":
            threading.Thread(
                target=backend.apply_steam_big_picture,
                args=("open",),
                daemon=True,
                name="steam-bp",
            ).start()
        elif steam_action == "close" and not cancel.is_set():
            self.bridge.schedule_bp_close.emit()

        if cancel.is_set() or not keyword:
            if not keyword and not cancel.is_set():
                self.bridge.osd.emit(title, "✓ Готово: экран переключён", "ok")
            return

        # 4. Асинхронное ожидание аудиоустройства
        deadline = time.monotonic() + timeout
        with backend.ComThread():
            while not cancel.is_set() and time.monotonic() < deadline:
                if self._try_switch_output(title, keyword, cancel):
                    return
                cancel.wait(0.5)
        if not cancel.is_set():
            log.warning("Таймаут: устройство %r не появилось", keyword)
            self.bridge.osd.emit(
                "Аудиоустройство не найдено",
                f"«{keyword}» не появилось за {int(timeout)} с",
                "error",
            )


class HotkeyManager:
    def __init__(self, bridge: Bridge):
        self.bridge = bridge
        self._handles: list = []

    def register(self, profiles: list[dict]) -> list[str]:
        self.unregister()
        errors = []
        for prof in profiles:
            pid = prof.get("id") or ""
            combo = (prof.get("hotkey") or "").strip()
            if not pid or not combo:
                continue
            try:
                h = keyboard.add_hotkey(
                    combo, lambda s=pid: self.bridge.hotkey.emit(s),
                    suppress=False, trigger_on_release=False,
                )
                self._handles.append(h)
                log.info("Хоткей %s → %s", combo, pid)
            except Exception as e:  # noqa: BLE001
                errors.append(f"{combo}: {e}")
                log.error("Хоткей %r не зарегистрирован: %s", combo, e)

        return errors

    def unregister(self):
        for h in self._handles:
            try:
                keyboard.remove_hotkey(h)
            except Exception:  # noqa: BLE001
                pass
        self._handles.clear()

    def record(self, slot: str):
        def run():
            try:
                combo = keyboard.read_hotkey(suppress=False)
            except Exception as e:  # noqa: BLE001
                log.error("read_hotkey: %s", e)
                combo = ""
            self.bridge.hotkey_recorded.emit(slot, combo)

        threading.Thread(target=run, daemon=True, name="hotkey-record").start()
