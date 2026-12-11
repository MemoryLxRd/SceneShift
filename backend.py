# -*- coding: utf-8 -*-
"""
Работа со звуком, экранами (DisplaySwitch + WinAPI CCD), локальной сетью (ADB/WoL) и Steam.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import ctypes
from ctypes import wintypes
import logging
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time

import comtypes
import psutil
from pycaw.pycaw import AudioUtilities

try:
    from pycaw.constants import DEVICE_STATE, EDataFlow, ERole
except ImportError:  # pragma: no cover
    from pycaw.pycaw import DEVICE_STATE, EDataFlow, ERole  # type: ignore

log = logging.getLogger("SceneShift")

FROZEN = getattr(sys, "frozen", False)
APP_DIR = os.path.dirname(os.path.abspath(sys.executable if FROZEN else __file__))
RES_DIR = getattr(sys, "_MEIPASS", APP_DIR)
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)


# ─────────────────────────────── COM helper ──────────────────────────────

class ComThread:
    """Контекст-менеджер: инициализация COM в фоновом потоке."""

    def __enter__(self):
        try:
            comtypes.CoInitialize()
            self._ok = True
        except OSError:
            self._ok = False
        return self

    def __exit__(self, *exc):
        if self._ok:
            try:
                comtypes.CoUninitialize()
            except OSError:
                pass


# ─────────────────────────────── WinAPI CCD (Мультимонитор) ──────────────

_QDC_ALL_PATHS = 0x00000001
_QDC_ONLY_ACTIVE_PATHS = 0x00000002
_DISPLAYCONFIG_PATH_ACTIVE = 0x00000001
_DISPLAYCONFIG_PATH_MODE_IDX_INVALID = 0xFFFFFFFF
_DISPLAYCONFIG_MODE_INFO_TYPE_SOURCE = 1
_DISPLAYCONFIG_DEVICE_INFO_GET_SOURCE_NAME = 1
_DISPLAYCONFIG_DEVICE_INFO_GET_TARGET_NAME = 2

_SDC_APPLY = 0x00000080
_SDC_USE_SUPPLIED_DISPLAY_CONFIG = 0x00000020
_SDC_ALLOW_CHANGES = 0x00000400
_SDC_SAVE_TO_DATABASE = 0x00000200


class _LUID(ctypes.Structure):
    _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]


class _DISPLAYCONFIG_RATIONAL(ctypes.Structure):
    _fields_ = [("Numerator", wintypes.UINT), ("Denominator", wintypes.UINT)]


class _DISPLAYCONFIG_PATH_SOURCE_INFO(ctypes.Structure):
    _fields_ = [
        ("adapterId", _LUID),
        ("id", wintypes.UINT),
        ("modeInfoIdx", wintypes.UINT),
        ("statusFlags", wintypes.UINT),
    ]


class _DISPLAYCONFIG_PATH_TARGET_INFO(ctypes.Structure):
    _fields_ = [
        ("adapterId", _LUID),
        ("id", wintypes.UINT),
        ("modeInfoIdx", wintypes.UINT),
        ("outputTechnology", wintypes.UINT),
        ("rotation", wintypes.UINT),
        ("scaling", wintypes.UINT),
        ("refreshRate", _DISPLAYCONFIG_RATIONAL),
        ("scanLineOrdering", wintypes.UINT),
        ("targetAvailable", wintypes.BOOL),
        ("statusFlags", wintypes.UINT),
    ]


class _DISPLAYCONFIG_PATH_INFO(ctypes.Structure):
    _fields_ = [
        ("sourceInfo", _DISPLAYCONFIG_PATH_SOURCE_INFO),
        ("targetInfo", _DISPLAYCONFIG_PATH_TARGET_INFO),
        ("flags", wintypes.UINT),
    ]


class _POINTL(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class _DISPLAYCONFIG_SOURCE_MODE(ctypes.Structure):
    _fields_ = [
        ("width", wintypes.UINT),
        ("height", wintypes.UINT),
        ("pixelFormat", wintypes.UINT),
        ("position", _POINTL),
    ]


class _DISPLAYCONFIG_MODE_INFO_UNION(ctypes.Union):
    _fields_ = [
        ("sourceMode", _DISPLAYCONFIG_SOURCE_MODE),
        ("raw", ctypes.c_byte * 48),
    ]


class _DISPLAYCONFIG_MODE_INFO(ctypes.Structure):
    _fields_ = [
        ("infoType", wintypes.UINT),
        ("id", wintypes.UINT),
        ("adapterId", _LUID),
        ("u", _DISPLAYCONFIG_MODE_INFO_UNION),
    ]


class _DISPLAYCONFIG_DEVICE_INFO_HEADER(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.UINT),
        ("size", wintypes.UINT),
        ("adapterId", _LUID),
        ("id", wintypes.UINT),
    ]


class _DISPLAYCONFIG_SOURCE_DEVICE_NAME(ctypes.Structure):
    _fields_ = [
        ("header", _DISPLAYCONFIG_DEVICE_INFO_HEADER),
        ("viewGdiDeviceName", wintypes.WCHAR * 32),
    ]


class _DISPLAYCONFIG_TARGET_DEVICE_NAME(ctypes.Structure):
    _fields_ = [
        ("header", _DISPLAYCONFIG_DEVICE_INFO_HEADER),
        ("flags", wintypes.UINT),
        ("outputTechnology", wintypes.UINT),
        ("edidManufactureId", wintypes.USHORT),
        ("edidProductCodeId", wintypes.USHORT),
        ("connectorInstance", wintypes.UINT),
        ("monitorFriendlyDeviceName", wintypes.WCHAR * 64),
        ("monitorDevicePath", wintypes.WCHAR * 128),
    ]


def _query_display_config(qdc_flag: int):
    user32 = ctypes.windll.user32
    num_paths = wintypes.UINT()
    num_modes = wintypes.UINT()
    res = user32.GetDisplayConfigBufferSizes(qdc_flag, ctypes.byref(num_paths), ctypes.byref(num_modes))
    if res != 0:
        raise OSError(f"GetDisplayConfigBufferSizes error {res}")
    paths = (_DISPLAYCONFIG_PATH_INFO * num_paths.value)()
    modes = (_DISPLAYCONFIG_MODE_INFO * num_modes.value)()
    res = user32.QueryDisplayConfig(
        qdc_flag, ctypes.byref(num_paths), paths, ctypes.byref(num_modes), modes, None
    )
    if res != 0:
        raise OSError(f"QueryDisplayConfig error {res}")
    return paths, num_paths.value, modes, num_modes.value


def _get_target_info(adapter_id: _LUID, target_id: int) -> tuple[str, str]:
    info = _DISPLAYCONFIG_TARGET_DEVICE_NAME()
    info.header.type = _DISPLAYCONFIG_DEVICE_INFO_GET_TARGET_NAME
    info.header.size = ctypes.sizeof(info)
    info.header.adapterId = adapter_id
    info.header.id = target_id
    if ctypes.windll.user32.DisplayConfigGetDeviceInfo(ctypes.byref(info)) == 0:
        return (
            (info.monitorFriendlyDeviceName or "").strip(),
            (info.monitorDevicePath or "").strip(),
        )
    return "", ""


def _get_target_name(adapter_id: _LUID, target_id: int) -> str:
    return _get_target_info(adapter_id, target_id)[0]


def _get_source_name(adapter_id: _LUID, source_id: int) -> str:
    info = _DISPLAYCONFIG_SOURCE_DEVICE_NAME()
    info.header.type = _DISPLAYCONFIG_DEVICE_INFO_GET_SOURCE_NAME
    info.header.size = ctypes.sizeof(info)
    info.header.adapterId = adapter_id
    info.header.id = source_id
    if ctypes.windll.user32.DisplayConfigGetDeviceInfo(ctypes.byref(info)) == 0:
        return (info.viewGdiDeviceName or "").strip()
    return ""


def list_connected_displays() -> list[dict]:
    """Возвращает список подключенных экранов: index, name, device_name, resolution, active, primary."""
    try:
        all_paths, all_cnt, _, _ = _query_display_config(_QDC_ALL_PATHS)
        act_paths, act_cnt, act_modes, act_mcnt = _query_display_config(_QDC_ONLY_ACTIVE_PATHS)
    except Exception as e:  # noqa: BLE001
        log.warning("list_connected_displays failed: %s", e)
        return []

    active_map: dict[tuple[int, int, int], dict] = {}
    for i in range(act_cnt):
        p = act_paths[i]
        key = (p.targetInfo.adapterId.LowPart, p.targetInfo.adapterId.HighPart, p.targetInfo.id)
        res_str = "—"
        is_primary = False
        s_idx = p.sourceInfo.modeInfoIdx
        if s_idx < act_mcnt and act_modes[s_idx].infoType == _DISPLAYCONFIG_MODE_INFO_TYPE_SOURCE:
            sm = act_modes[s_idx].u.sourceMode
            res_str = f"{sm.width}×{sm.height}"
            is_primary = (sm.position.x == 0 and sm.position.y == 0)
        dev_name = _get_source_name(p.sourceInfo.adapterId, p.sourceInfo.id)
        active_map[key] = {"resolution": res_str, "primary": is_primary, "device_name": dev_name}

    seen: dict[tuple[int, int, int], dict] = {}
    for i in range(all_cnt):
        p = all_paths[i]
        if not p.targetInfo.targetAvailable:
            continue
        key = (p.targetInfo.adapterId.LowPart, p.targetInfo.adapterId.HighPart, p.targetInfo.id)
        is_active = key in active_map
        if key in seen:
            continue
        name = _get_target_name(p.targetInfo.adapterId, p.targetInfo.id) or f"Display #{p.targetInfo.id}"
        info = active_map.get(key, {})
        seen[key] = {
            "index": len(seen) + 1,
            "name": name,
            "device_name": info.get("device_name", ""),
            "resolution": info.get("resolution", "—"),
            "active": is_active,
            "primary": info.get("primary", False),
            "target_id": p.targetInfo.id,
        }
    return list(seen.values())


def capture_current_topology() -> dict:
    """Сохранить текущую раскладку активных мониторов Windows."""
    act_paths, act_cnt, act_modes, act_mcnt = _query_display_config(_QDC_ONLY_ACTIVE_PATHS)
    targets: list[dict] = []
    names: list[str] = []
    for i in range(act_cnt):
        p = act_paths[i]
        name = _get_target_name(p.targetInfo.adapterId, p.targetInfo.id) or f"Display #{p.targetInfo.id}"
        dev_name = _get_source_name(p.sourceInfo.adapterId, p.sourceInfo.id)
        width, height, pos_x, pos_y = 0, 0, 0, 0
        s_idx = p.sourceInfo.modeInfoIdx
        if s_idx < act_mcnt and act_modes[s_idx].infoType == _DISPLAYCONFIG_MODE_INFO_TYPE_SOURCE:
            sm = act_modes[s_idx].u.sourceMode
            width, height = int(sm.width), int(sm.height)
            pos_x, pos_y = int(sm.position.x), int(sm.position.y)
        targets.append({
            "name": name,
            "device_name": dev_name,
            "source_id": int(p.sourceInfo.id),
            "target_id": int(p.targetInfo.id),
            "width": width,
            "height": height,
            "pos_x": pos_x,
            "pos_y": pos_y,
        })
        names.append(f"{name} ({width}×{height})" if width else name)

    label = " + ".join(names) if names else "Нет активных экранов"
    return {"label": label, "targets": targets}


def apply_topology(data: dict) -> tuple[bool, str]:
    """Восстановить сохранённую раскладку мониторов через SetDisplayConfig."""
    targets = (data or {}).get("targets") or []
    if not targets:
        return False, "Раскладка экранов не сохранена"

    try:
        all_paths, all_cnt, _, _ = _query_display_config(_QDC_ALL_PATHS)
    except Exception as e:  # noqa: BLE001
        return False, f"QueryDisplayConfig error: {e}"

    # Кэшируем имена доступных целей
    target_names: dict[tuple[int, int, int], str] = {}
    avail_paths: list[_DISPLAYCONFIG_PATH_INFO] = []
    for i in range(all_cnt):
        p = all_paths[i]
        if not p.targetInfo.targetAvailable:
            continue
        key = (p.targetInfo.adapterId.LowPart, p.targetInfo.adapterId.HighPart, p.targetInfo.id)
        if key not in target_names:
            target_names[key] = _get_target_name(p.targetInfo.adapterId, p.targetInfo.id)
        avail_paths.append(p)

    selected_paths: list[_DISPLAYCONFIG_PATH_INFO] = []
    used_sources: set[tuple[int, int, int]] = set()

    for saved in targets:
        want_name = (saved.get("name") or "").lower()
        want_tid = saved.get("target_id")
        want_sid = saved.get("source_id")

        best = None
        for p in avail_paths:
            key = (p.targetInfo.adapterId.LowPart, p.targetInfo.adapterId.HighPart, p.targetInfo.id)
            t_name = (target_names.get(key) or "").lower()
            s_key = (p.sourceInfo.adapterId.LowPart, p.sourceInfo.adapterId.HighPart, p.sourceInfo.id)
            if s_key in used_sources:
                continue
            if p.targetInfo.id == want_tid and p.sourceInfo.id == want_sid:
                best = p
                break
            if want_name and t_name == want_name and p.sourceInfo.id == want_sid:
                best = p
            elif want_name and t_name == want_name and best is None:
                best = p

        if best is not None:
            s_key = (best.sourceInfo.adapterId.LowPart, best.sourceInfo.adapterId.HighPart, best.sourceInfo.id)
            used_sources.add(s_key)
            np = _DISPLAYCONFIG_PATH_INFO()
            ctypes.memmove(ctypes.byref(np), ctypes.byref(best), ctypes.sizeof(np))
            np.flags = _DISPLAYCONFIG_PATH_ACTIVE
            np.sourceInfo.modeInfoIdx = _DISPLAYCONFIG_PATH_MODE_IDX_INVALID
            np.targetInfo.modeInfoIdx = _DISPLAYCONFIG_PATH_MODE_IDX_INVALID
            selected_paths.append(np)

    if not selected_paths:
        return False, "Нужные экраны сейчас не подключены"

    path_arr = (_DISPLAYCONFIG_PATH_INFO * len(selected_paths))(*selected_paths)
    flags = _SDC_APPLY | _SDC_USE_SUPPLIED_DISPLAY_CONFIG | _SDC_ALLOW_CHANGES | _SDC_SAVE_TO_DATABASE
    res = ctypes.windll.user32.SetDisplayConfig(len(selected_paths), path_arr, 0, None, flags)
    if res == 0:
        log.info("SetDisplayConfig topology applied: %s", data.get("label"))
        return True, data.get("label", "Раскладка применена")
    log.error("SetDisplayConfig failed with code %s", res)
    return False, f"SetDisplayConfig ошибка {res}"


def display_switch(mode: str) -> bool:
    """mode: 'internal' (только основной монитор) | 'external' (только второй экран)."""
    exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "DisplaySwitch.exe")
    if not os.path.isfile(exe):
        exe = "DisplaySwitch.exe"
    try:
        subprocess.run([exe, f"/{mode}"], creationflags=NO_WINDOW, timeout=15)
        log.info("DisplaySwitch /%s", mode)
        return True
    except Exception as e:  # noqa: BLE001
        log.exception("DisplaySwitch failed: %s", e)
        return False


class _DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("DeviceName", wintypes.WCHAR * 32),
        ("DeviceString", wintypes.WCHAR * 128),
        ("StateFlags", wintypes.DWORD),
        ("DeviceID", wintypes.WCHAR * 128),
        ("DeviceKey", wintypes.WCHAR * 128),
    ]


_VIRTUAL_DISPLAY_KEYWORDS = (
    "sudomaker",
    "apollo",
    "mttvdd",
    "virtual display driver",
    "iddsampledriver",
    "parsec virtual display",
)


def _is_virtual_display_text(text: str) -> bool:
    low = (text or "").lower()
    return any(k in low for k in _VIRTUAL_DISPLAY_KEYWORDS)


def _enum_virtual_gdi_devices() -> dict[str, str]:
    """Возвращает {gdi_device_name: label} для виртуальных адаптеров/мониторов через EnumDisplayDevicesW."""
    user32 = ctypes.windll.user32
    found: dict[str, str] = {}
    i = 0
    while True:
        dd = _DISPLAY_DEVICEW()
        dd.cb = ctypes.sizeof(dd)
        if not user32.EnumDisplayDevicesW(None, i, ctypes.byref(dd), 0):
            break
        i += 1
        dev_name = (dd.DeviceName or "").strip()
        if not dev_name:
            continue
        if _is_virtual_display_text(dd.DeviceString) or _is_virtual_display_text(dd.DeviceID):
            found[dev_name] = (dd.DeviceString or dev_name).strip()
            continue
        j = 0
        while True:
            mon = _DISPLAY_DEVICEW()
            mon.cb = ctypes.sizeof(mon)
            if not user32.EnumDisplayDevicesW(dd.DeviceName, j, ctypes.byref(mon), 0):
                break
            j += 1
            if _is_virtual_display_text(mon.DeviceString) or _is_virtual_display_text(mon.DeviceID):
                found[dev_name] = (mon.DeviceString or dd.DeviceString or dev_name).strip()
                break
    return found


def find_active_virtual_display() -> dict | None:
    """Ищет подключённый виртуальный дисплей (SudoMaker, Apollo, MttVDD, VDD, IddSampleDriver, Parsec)."""
    try:
        all_paths, all_cnt, _, _ = _query_display_config(_QDC_ALL_PATHS)
        act_paths, act_cnt, act_modes, act_mcnt = _query_display_config(_QDC_ONLY_ACTIVE_PATHS)
    except Exception as e:  # noqa: BLE001
        log.warning("find_active_virtual_display failed: %s", e)
        return None

    virtual_gdi = _enum_virtual_gdi_devices()
    active_map: dict[tuple[int, int, int], tuple[int, str, bool]] = {}
    for i in range(act_cnt):
        p = act_paths[i]
        key = (p.targetInfo.adapterId.LowPart, p.targetInfo.adapterId.HighPart, p.targetInfo.id)
        is_primary = False
        s_idx = p.sourceInfo.modeInfoIdx
        if s_idx < act_mcnt and act_modes[s_idx].infoType == _DISPLAYCONFIG_MODE_INFO_TYPE_SOURCE:
            sm = act_modes[s_idx].u.sourceMode
            is_primary = (sm.position.x == 0 and sm.position.y == 0)
        src_name = _get_source_name(p.sourceInfo.adapterId, p.sourceInfo.id)
        active_map[key] = (int(p.sourceInfo.id), src_name, is_primary)

    for i in range(all_cnt):
        p = all_paths[i]
        if not p.targetInfo.targetAvailable:
            continue
        key = (p.targetInfo.adapterId.LowPart, p.targetInfo.adapterId.HighPart, p.targetInfo.id)
        target_name, device_path = _get_target_info(p.targetInfo.adapterId, p.targetInfo.id)
        src_name = _get_source_name(p.sourceInfo.adapterId, p.sourceInfo.id)
        is_virtual = (
            _is_virtual_display_text(target_name)
            or _is_virtual_display_text(device_path)
            or (src_name in virtual_gdi)
        )
        if not is_virtual:
            continue
        is_active = key in active_map
        act_sid, act_sname, is_primary = active_map.get(key, (int(p.sourceInfo.id), src_name, False))
        return {
            "name": target_name or virtual_gdi.get(src_name) or f"Virtual Display #{p.targetInfo.id}",
            "device_name": act_sname or src_name,
            "adapter_low": int(p.targetInfo.adapterId.LowPart),
            "adapter_high": int(p.targetInfo.adapterId.HighPart),
            "target_id": int(p.targetInfo.id),
            "source_id": act_sid,
            "active": is_active,
            "primary": is_primary,
        }
    return None


def switch_to_virtual_display_only(virt: dict | None = None) -> tuple[bool, str]:
    """Делает виртуальный дисплей единственным основным (0, 0) и отключает все физические мониторы."""
    if virt is None:
        virt = find_active_virtual_display()
    if not virt:
        return False, "Виртуальный дисплей не обнаружен"

    try:
        all_paths, all_cnt, _, _ = _query_display_config(_QDC_ALL_PATHS)
    except Exception as e:  # noqa: BLE001
        return False, f"QueryDisplayConfig error: {e}"

    chosen = None
    for i in range(all_cnt):
        p = all_paths[i]
        if not p.targetInfo.targetAvailable:
            continue
        if (
            int(p.targetInfo.adapterId.LowPart) == virt["adapter_low"]
            and int(p.targetInfo.adapterId.HighPart) == virt["adapter_high"]
            and int(p.targetInfo.id) == virt["target_id"]
        ):
            if int(p.sourceInfo.id) == virt["source_id"]:
                chosen = p
                break
            if chosen is None:
                chosen = p

    if chosen is None:
        return False, "Путь виртуального дисплея не найден"

    np = _DISPLAYCONFIG_PATH_INFO()
    ctypes.memmove(ctypes.byref(np), ctypes.byref(chosen), ctypes.sizeof(np))
    np.flags = _DISPLAYCONFIG_PATH_ACTIVE
    np.sourceInfo.modeInfoIdx = _DISPLAYCONFIG_PATH_MODE_IDX_INVALID
    np.targetInfo.modeInfoIdx = _DISPLAYCONFIG_PATH_MODE_IDX_INVALID

    path_arr = (_DISPLAYCONFIG_PATH_INFO * 1)(np)
    flags = _SDC_APPLY | _SDC_USE_SUPPLIED_DISPLAY_CONFIG | _SDC_ALLOW_CHANGES | _SDC_SAVE_TO_DATABASE
    res = ctypes.windll.user32.SetDisplayConfig(1, path_arr, 0, None, flags)
    if res == 0:
        log.info("SetDisplayConfig: виртуальный дисплей %s установлен единственным основным (0, 0)", virt["name"])
        return True, virt["name"]
    log.error("SetDisplayConfig virtual-only failed with code %s", res)
    return False, f"SetDisplayConfig ошибка {res}"


def list_physical_displays() -> list[dict]:
    """Возвращает список подключённых физических дисплеев (без виртуальных экранов)."""
    return [d for d in list_connected_displays() if not _is_virtual_display_text(d.get("name", ""))]


# ─────────────────────────────── Audio ───────────────────────────────────

def get_default_output_name() -> str:
    """Имя текущего аудиоустройства вывода по умолчанию в Windows."""
    try:
        dev = AudioUtilities.GetSpeakers()
        return (dev.FriendlyName or "").strip() if dev else ""
    except Exception:  # noqa: BLE001
        return ""


def list_active_outputs() -> list[tuple[str, str]]:
    """[(FriendlyName, EndpointId), ...] — только активные устройства воспроизведения."""
    result: list[tuple[str, str]] = []
    enumerator = AudioUtilities.GetDeviceEnumerator()
    collection = enumerator.EnumAudioEndpoints(EDataFlow.eRender.value, DEVICE_STATE.ACTIVE.value)
    for i in range(collection.GetCount()):
        try:
            dev = AudioUtilities.CreateDevice(collection.Item(i))
            if dev.FriendlyName:
                result.append((dev.FriendlyName, dev.id))
        except Exception as e:  # noqa: BLE001
            log.debug("skip device %s: %s", i, e)
    return result


def find_active_output(keyword: str) -> tuple[str, str] | None:
    kw = keyword.strip().lower()
    if not kw:
        return None
    devices = list_active_outputs()
    for name, dev_id in devices:
        if name.lower() == kw:
            return name, dev_id
    for name, dev_id in devices:
        if kw in name.lower():
            return name, dev_id
    if kw == "hdmi":
        exclude = ("динамик", "speaker", "наушник", "headphone", "realtek", "soundbar", "саундбар", "airpods", "bluetooth")
        hdmi_hints = ("hdmi", "high definition audio", "display audio", "nvidia", "amd", "intel(r) display", "tv")
        for name, dev_id in devices:
            low = name.lower()
            if any(ex in low for ex in exclude):
                continue
            if any(h in low for h in hdmi_hints):
                return name, dev_id
    return None


def soundvolumeview_path() -> str | None:
    for name in ("SoundVolumeView.exe", "soundvolumeview.exe"):
        p = os.path.join(APP_DIR, name)
        if os.path.isfile(p):
            return p
    return None


def _set_default_svv(exe: str, dev_id: str, name: str) -> bool:
    for target in (dev_id, name):
        try:
            r = subprocess.run([exe, "/SetDefault", target, "all"],
                               creationflags=NO_WINDOW, timeout=10)
            if r.returncode == 0:
                return True
        except Exception as e:  # noqa: BLE001
            log.warning("SoundVolumeView error: %s", e)
    return False


def _set_default_pycaw(dev_id: str) -> bool:
    AudioUtilities.SetDefaultDevice(dev_id, roles=[ERole.eConsole, ERole.eMultimedia])
    return True


def set_default_output(dev_id: str, name: str) -> tuple[bool, str]:
    """Переключить вывод. Возвращает (успех, способ)."""
    exe = soundvolumeview_path()
    if exe and _set_default_svv(exe, dev_id, name):
        return True, "SoundVolumeView"
    try:
        if _set_default_pycaw(dev_id):
            return True, "pycaw"
    except Exception as e:  # noqa: BLE001
        log.exception("pycaw SetDefaultEndpoint failed: %s", e)
    return False, "—"


# ─────────────────────────────── Network / WoL / ADB ─────────────────────

def _local_ipv4() -> str:
    try:
        ip = socket.gethostbyname(socket.gethostname())
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return ""


def scan_adb_devices(timeout: float = 0.35) -> list[str]:
    """Быстрый скан подсети текущего ПК на открытый порт 5555 (ADB)."""
    local_ip = _local_ipv4()
    if not local_ip or local_ip.count(".") != 3:
        return []
    prefix = local_ip.rsplit(".", 1)[0]

    def check(host: str) -> str | None:
        try:
            with socket.create_connection((host, 5555), timeout=timeout):
                return host
        except OSError:
            return None

    found: list[str] = []
    hosts = [f"{prefix}.{i}" for i in range(1, 255) if f"{prefix}.{i}" != local_ip]
    with ThreadPoolExecutor(max_workers=64) as pool:
        futs = [pool.submit(check, h) for h in hosts]
        for fut in as_completed(futs):
            res = fut.result()
            if res:
                found.append(res)
    found.sort(key=lambda ip: int(ip.rsplit(".", 1)[1]))
    log.info("ADB scan (%s.0/24) → %s", prefix, found)
    return found


def send_wol(mac_address: str) -> tuple[bool, str]:
    """Отправить Wake-on-LAN Magic Packet на UDP порт 9."""
    clean = re.sub(r"[^0-9a-fA-F]", "", mac_address or "")
    if len(clean) != 12:
        return False, "Неверный формат MAC-адреса"
    try:
        mac_bytes = bytes.fromhex(clean)
        packet = b"\xff" * 6 + mac_bytes * 16
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.sendto(packet, ("255.255.255.255", 9))
            lip = _local_ipv4()
            if lip and lip.count(".") == 3:
                bcast = lip.rsplit(".", 1)[0] + ".255"
                s.sendto(packet, (bcast, 9))
        log.info("WoL Magic Packet sent to %s", clean)
        return True, f"WoL отправлен на {mac_address}"
    except Exception as e:  # noqa: BLE001
        log.warning("WoL error: %s", e)
        return False, str(e)


def adb_path() -> str | None:
    """
    Поиск adb.exe в порядке приоритета:
    1. APP_DIR (рядом с exe/скриптом и в platform-tools/)
    2. RES_DIR (sys._MEIPASS — вшитый внутрь onefile-exe)
    3. Системный PATH
    """
    dirs = [APP_DIR]
    if RES_DIR != APP_DIR:
        dirs.append(RES_DIR)
    for base in dirs:
        for rel in ("adb.exe", os.path.join("platform-tools", "adb.exe")):
            p = os.path.join(base, rel)
            if os.path.isfile(p):
                return p
    return shutil.which("adb")


def download_adb(progress_cb=None) -> tuple[bool, str]:
    """
    Скачать официальный Android Platform-Tools и извлечь только
    adb.exe, AdbWinApi.dll, AdbWinUsbApi.dll в APP_DIR/platform-tools.
    """
    import tempfile
    import urllib.request
    import zipfile

    url = "https://dl.google.com/android/repository/platform-tools-latest-windows.zip"
    needed = {"adb.exe", "AdbWinApi.dll", "AdbWinUsbApi.dll"}
    target_dir = os.path.join(APP_DIR, "platform-tools")
    tmp_path = ""

    try:
        os.makedirs(target_dir, exist_ok=True)
        with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tf:
            tmp_path = tf.name

        req = urllib.request.Request(url, headers={"User-Agent": "SceneShift/1.0"})
        with urllib.request.urlopen(req, timeout=30) as resp, open(tmp_path, "wb") as out:
            total = int(resp.headers.get("Content-Length") or 0)
            downloaded = 0
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                out.write(chunk)
                downloaded += len(chunk)
                if progress_cb and total > 0:
                    progress_cb(min(99, int(downloaded * 100 / total)))

        extracted = 0
        with zipfile.ZipFile(tmp_path, "r") as zf:
            for member in zf.infolist():
                base_name = os.path.basename(member.filename)
                if base_name in needed and not member.is_dir():
                    dest = os.path.join(target_dir, base_name)
                    with zf.open(member, "r") as src, open(dest, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    extracted += 1

        adb_exe = os.path.join(target_dir, "adb.exe")
        if extracted == 0 or not os.path.isfile(adb_exe):
            return False, "Не удалось извлечь adb.exe из архива"
        if progress_cb:
            progress_cb(100)
        log.info("ADB downloaded and extracted to %s", adb_exe)
        return True, adb_exe
    except Exception as e:  # noqa: BLE001
        log.warning("download_adb error: %s", e)
        return False, str(e)
    finally:
        if tmp_path and os.path.isfile(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def _parse_host_port(ip: str) -> tuple[str, int]:
    ip = ip.strip()
    if ":" in ip:
        h, p = ip.rsplit(":", 1)
        try:
            return h.strip(), int(p.strip())
        except ValueError:
            pass
    return ip, 5555


def adb_discover_hdmi_inputs(ip: str) -> dict[str, str]:
    """Парсит dumpsys tv_input и возвращает {'HDMI 1': 'content://...', ...}."""
    ip = (ip or "").strip()
    adb = adb_path()
    if not ip or not adb:
        return {}
    host, port = _parse_host_port(ip)
    target = f"{host}:{port}"

    try:
        with socket.create_connection((host, port), timeout=2.5):
            pass
        subprocess.run([adb, "start-server"], creationflags=NO_WINDOW, timeout=15, capture_output=True)
        subprocess.run([adb, "disconnect", target], creationflags=NO_WINDOW, timeout=5, capture_output=True)
        subprocess.run([adb, "connect", target], creationflags=NO_WINDOW, timeout=10, capture_output=True)
        res = subprocess.run(
            [adb, "-s", target, "shell", "dumpsys", "tv_input"],
            creationflags=NO_WINDOW, timeout=12, capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        text = res.stdout or ""
    except Exception as e:  # noqa: BLE001
        log.warning("adb_discover_hdmi_inputs error: %s", e)
        return {}

    # 1. Ищем связку id=..., hdmi_port=N -> inputId
    port_by_dev: dict[str, int] = {}
    for m in re.finditer(r"TvInputHardwareInfo\s*\{[^}]*id=(\d+)[^}]*hdmi_port=(\d+)", text):
        port_by_dev[m.group(1)] = int(m.group(2))

    inputs: dict[str, str] = {}
    # 2. Ищем все inputId с hdmi в имени сервиса
    seen_ids: list[str] = []
    for m in re.finditer(r"([A-Za-z0-9_.]+/\.?[A-Za-z0-9_.$]*hdmi[A-Za-z0-9_.$]*/HW(\d+))", text, re.IGNORECASE):
        full_id, hw_num = m.group(1), m.group(2)
        if full_id in seen_ids:
            continue
        seen_ids.append(full_id)
        port_idx = port_by_dev.get(hw_num)
        label = f"HDMI {port_idx + 1}" if port_idx is not None else f"HDMI {len(inputs) + 1}"
        encoded = full_id.replace("/", "%2F")
        inputs[label] = f"content://android.media.tv/passthrough/{encoded}"

    log.info("ADB HDMI inputs for %s: %s", target, list(inputs.keys()))
    return inputs


def _adb_run_wake_and_hdmi(adb: str, target: str, switch_hdmi: bool,
                           hdmi_uri: str = "", hdmi_port: int = 1) -> tuple[bool, str]:
    try:
        subprocess.run([adb, "start-server"], creationflags=NO_WINDOW, timeout=15, capture_output=True)
        subprocess.run([adb, "disconnect", target], creationflags=NO_WINDOW, timeout=5, capture_output=True)
        c_res = subprocess.run(
            [adb, "connect", target], creationflags=NO_WINDOW,
            timeout=12, capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        c_out = (c_res.stdout or c_res.stderr or "").strip()
        c_low = c_out.lower()
        if (c_res.returncode != 0
                or "unable to connect" in c_low
                or "failed to connect" in c_low
                or "cannot connect" in c_low
                or "offline" in c_low):
            log.warning("ADB connect %s: %s", target, c_out or f"exit {c_res.returncode}")
            return False, c_out or f"ADB connect error (код {c_res.returncode})"

        r_res = subprocess.run(
            [adb, "-s", target, "shell", "input", "keyevent", "KEYCODE_WAKEUP"],
            creationflags=NO_WINDOW, timeout=10, capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        r_out = (r_res.stdout or r_res.stderr or "").strip()
        if r_res.returncode != 0:
            msg = f"Разрешите отладку ADB на экране ТВ ({target})" if "unauthorized" in r_out.lower() else (r_out or f"Ошибка ADB (код {r_res.returncode})")
            log.warning("ADB wake %s failed: %s", target, msg)
            return False, msg

        if switch_hdmi:
            time.sleep(0.5)
            switched_via_uri = False
            if hdmi_uri:
                h_res = subprocess.run(
                    [adb, "-s", target, "shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", hdmi_uri],
                    creationflags=NO_WINDOW, timeout=10, capture_output=True, text=True, encoding="utf-8", errors="replace",
                )
                h_out = (h_res.stdout or h_res.stderr or "").strip()
                switched_via_uri = (h_res.returncode == 0 and "error:" not in h_out.lower())
            if not switched_via_uri:
                kc = f"KEYCODE_TV_INPUT_HDMI_{max(1, min(4, int(hdmi_port or 1)))}"
                k_res = subprocess.run(
                    [adb, "-s", target, "shell", "input", "keyevent", kc],
                    creationflags=NO_WINDOW, timeout=10, capture_output=True, text=True, encoding="utf-8", errors="replace",
                )
                if k_res.returncode != 0:
                    k_out = (k_res.stdout or k_res.stderr or "").strip()
                    msg = k_out or f"Ошибка ADB HDMI (код {k_res.returncode})"
                    log.warning("ADB HDMI keyevent %s failed: %s", target, msg)
                    return False, msg
            log.info("ADB wake + HDMI %s sent to %s", hdmi_port, target)
            return True, f"ТВ разбужен и переведён на HDMI {hdmi_port} ({target})"

        log.info("ADB wake sent to %s", target)
        return True, f"Команда пробуждения отправлена на {target}"
    except Exception as e:  # noqa: BLE001
        log.warning("ADB error: %s", e)
        return False, str(e)


def _adb_wake_and_hdmi_with_retries(
    adb: str,
    target: str,
    switch_hdmi: bool,
    hdmi_uri: str = "",
    hdmi_port: int = 1,
    cancel=None,
    retries: int = 6,
    interval: float = 1.0,
    check_tcp_host_port: tuple[str, int] | None = None,
) -> tuple[bool, str]:
    """Пробует подключиться по ADB и отправить WAKEUP (+ HDMI), повторяя до retries раз с интервалом interval."""
    def _attempt() -> tuple[bool, str]:
        if check_tcp_host_port is not None:
            try:
                with socket.create_connection(check_tcp_host_port, timeout=1.5):
                    pass
            except OSError as e:
                return False, f"ТВ {target} не отвечает по сети ({e})"
        return _adb_run_wake_and_hdmi(adb, target, switch_hdmi, hdmi_uri, hdmi_port)

    ok, msg = _attempt()
    if ok or "unauthorized" in msg.lower() or "разрешите отладку" in msg.lower():
        return ok, msg

    for attempt_idx in range(1, retries + 1):
        if cancel is not None:
            if cancel.wait(interval):
                return False, "Отменено"
        else:
            time.sleep(interval)
        log.info("ADB повторная попытка %d/%d для %s", attempt_idx, retries, target)
        ok, msg = _attempt()
        if ok or "unauthorized" in msg.lower() or "разрешите отладку" in msg.lower():
            return ok, msg
    return False, msg


def adb_wake(ip: str, switch_hdmi: bool = True, hdmi_uri: str = "", hdmi_port: int = 1) -> tuple[bool, str]:
    """Проверка порта + adb connect + WAKEUP (+ HDMI) с до 6 повторными попытками при пробуждении ТВ."""
    ip = (ip or "").strip()
    if not ip:
        return False, "Не указан IP-адрес ТВ"
    adb = adb_path()
    if not adb:
        log.warning("adb.exe не найден")
        return False, "adb.exe не найден"

    host, port = _parse_host_port(ip)
    target = f"{host}:{port}"

    ok, msg = _adb_wake_and_hdmi_with_retries(
        adb,
        target,
        switch_hdmi,
        hdmi_uri=hdmi_uri,
        hdmi_port=hdmi_port,
        cancel=None,
        retries=6,
        interval=1.0,
        check_tcp_host_port=(host, port),
    )
    if not ok and "не отвечает по сети" in msg:
        return False, f"ТВ {target} не отвечает по сети (проверь IP, отладку на ТВ и VPN)"
    return ok, msg


def adb_wake_async(
    ip: str,
    switch_hdmi: bool = True,
    hdmi_uri: str = "",
    hdmi_port: int = 1,
    on_done=None,
) -> threading.Thread:
    """Фоновый запуск adb_wake (до 6 повторов с интервалом 1 с) без блокировки UI."""
    def _runner():
        res = adb_wake(ip, switch_hdmi=switch_hdmi, hdmi_uri=hdmi_uri, hdmi_port=hdmi_port)
        if on_done is not None:
            try:
                on_done(*res)
            except Exception:  # noqa: BLE001
                pass

    t = threading.Thread(target=_runner, daemon=True, name="adb-wake-async")
    t.start()
    return t


def adb_watch_and_wake(ip: str, switch_hdmi: bool, hdmi_uri: str, hdmi_port: int,
                       cancel, timeout: float = 45.0) -> None:
    """Ждёт до timeout сек появления ТВ в сети и отправляет WAKEUP + HDMI с до 6 повторами."""
    ip = (ip or "").strip()
    if not ip:
        return
    adb = adb_path()
    if not adb:
        log.warning("adb.exe не найден")
        return

    host, port = _parse_host_port(ip)
    target = f"{host}:{port}"
    deadline = time.monotonic() + timeout

    while not cancel.is_set() and time.monotonic() < deadline:
        try:
            with socket.create_connection((host, port), timeout=1.5):
                if cancel.is_set():
                    return
                ok, _ = _adb_wake_and_hdmi_with_retries(
                    adb,
                    target,
                    switch_hdmi,
                    hdmi_uri=hdmi_uri,
                    hdmi_port=hdmi_port,
                    cancel=cancel,
                    retries=6,
                    interval=1.0,
                )
                if ok or cancel.is_set():
                    return
        except OSError:
            pass
        cancel.wait(1.0)


def adb_probe(ip: str, timeout: float = 1.5) -> bool:
    """Проверяет доступность ТВ по TCP и adb connect (без отправки WAKEUP)."""
    ip = (ip or "").strip()
    if not ip:
        return False
    host, port = _parse_host_port(ip)
    try:
        with socket.create_connection((host, port), timeout=timeout):
            pass
    except OSError:
        return False

    adb = adb_path()
    if not adb:
        return True

    target = f"{host}:{port}"
    try:
        subprocess.run([adb, "start-server"], creationflags=NO_WINDOW, timeout=8, capture_output=True)
        c_res = subprocess.run(
            [adb, "connect", target], creationflags=NO_WINDOW,
            timeout=4, capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        c_out = (c_res.stdout or c_res.stderr or "").strip().lower()
        if (c_res.returncode != 0
                or "unable to connect" in c_out
                or "failed to connect" in c_out
                or "cannot connect" in c_out
                or "offline" in c_out):
            return False
        return True
    except Exception:  # noqa: BLE001
        return False


def adb_switch_hdmi_quick(
    ip: str,
    switch_hdmi: bool = True,
    hdmi_uri: str = "",
    hdmi_port: int = 1,
    cancel=None,
    retries: int = 3,
    interval: float = 1.0,
) -> tuple[bool, str]:
    """Быстрая отправка переключения HDMI по ADB с до retries повторами раз в interval сек."""
    ip = (ip or "").strip()
    if not ip:
        return False, "Не указан IP-адрес ТВ"
    adb = adb_path()
    if not adb:
        return False, "adb.exe не найден"

    host, port = _parse_host_port(ip)
    target = f"{host}:{port}"
    return _adb_wake_and_hdmi_with_retries(
        adb,
        target,
        switch_hdmi,
        hdmi_uri=hdmi_uri,
        hdmi_port=hdmi_port,
        cancel=cancel,
        retries=retries,
        interval=interval,
        check_tcp_host_port=(host, port),
    )


def _normalize_mac(raw: str) -> str:
    m = re.search(r"([0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}", raw or "")
    if not m:
        return ""
    mac = m.group(0).replace("-", ":").upper()
    if mac in ("00:00:00:00:00:00", "FF:FF:FF:FF:FF:FF"):
        return ""
    return mac


def discover_tv_mac(ip: str) -> str:
    """Определяет MAC-адрес ТВ через arp -a <ip> или adb shell /sys/class/net/*/address."""
    ip = (ip or "").strip()
    if not ip:
        return ""
    host, port = _parse_host_port(ip)
    if not host:
        return ""

    # 1. ARP-таблица Windows
    try:
        res = subprocess.run(
            ["arp", "-a", host],
            creationflags=NO_WINDOW,
            timeout=4,
            capture_output=True,
            text=True,
            encoding="cp866",
            errors="replace",
        )
        for line in (res.stdout or "").splitlines():
            if host in line:
                mac = _normalize_mac(line)
                if mac:
                    return mac
    except Exception:  # noqa: BLE001
        pass

    # 2. Fallback через ADB (eth0 / wlan0)
    adb = adb_path()
    if adb:
        target = f"{host}:{port}"
        for iface in ("eth0", "wlan0"):
            try:
                r = subprocess.run(
                    [adb, "-s", target, "shell", "cat", f"/sys/class/net/{iface}/address"],
                    creationflags=NO_WINDOW,
                    timeout=3,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                mac = _normalize_mac(r.stdout or "")
                if mac:
                    return mac
            except Exception:  # noqa: BLE001
                pass
    return ""


# ─────────────────────────────── Steam Big Picture ───────────────────────

def _get_steam_pids() -> tuple[set[int], set[int]]:
    """Возвращает (steam_exe_pids, all_steam_and_webhelper_pids)."""
    steam_pids: set[int] = set()
    all_pids: set[int] = set()
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            name = (proc.info.get("name") or "").lower()
            pid = int(proc.info["pid"])
            if name == "steam.exe":
                steam_pids.add(pid)
                all_pids.add(pid)
            elif name == "steamwebhelper.exe":
                all_pids.add(pid)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return steam_pids, all_pids


def _is_steam_running() -> bool:
    steam_pids, _ = _get_steam_pids()
    return bool(steam_pids)


def _get_steam_exe_path(steam_pids: set[int]) -> str | None:
    """Находит путь к steam.exe через QueryFullProcessImageNameW, реестр или Program Files (x86)."""
    kernel32 = ctypes.windll.kernel32
    _PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    for pid in steam_pids:
        handle = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if handle:
            try:
                buf = ctypes.create_unicode_buffer(512)
                size = wintypes.DWORD(512)
                if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                    path = (buf.value or "").strip()
                    if path and os.path.isfile(path):
                        return path
            finally:
                kernel32.CloseHandle(handle)

    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            val, _ = winreg.QueryValueEx(k, "SteamExe")
            cand = os.path.normpath(str(val).strip())
            if cand and os.path.isfile(cand):
                return cand
    except OSError:
        pass

    pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    cand = os.path.join(pf86, "Steam", "steam.exe")
    return cand if os.path.isfile(cand) else None


class _MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


def _has_fullscreen_steam_window(all_steam_pids: set[int]) -> bool:
    """Проверяет через EnumWindows наличие видимого полноэкранного окна steam.exe / steamwebhelper.exe."""
    if not all_steam_pids:
        return False

    user32 = ctypes.windll.user32
    _MONITOR_DEFAULTTONEAREST = 2
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    found = False

    def _cb(hwnd, _lparam):
        nonlocal found
        if not user32.IsWindowVisible(hwnd):
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if int(pid.value) not in all_steam_pids:
            return True

        cls_buf = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, cls_buf, 128)
        cls_name = (cls_buf.value or "").strip()

        rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return True
        win_w = rect.right - rect.left
        win_h = rect.bottom - rect.top
        if win_w <= 0 or win_h <= 0:
            return True

        hmon = user32.MonitorFromWindow(hwnd, _MONITOR_DEFAULTTONEAREST)
        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(mi)
        if hmon and user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            mon_w = mi.rcMonitor.right - mi.rcMonitor.left
            mon_h = mi.rcMonitor.bottom - mi.rcMonitor.top
            is_fullscreen = (win_w >= mon_w - 20 and win_h >= mon_h - 20)
        else:
            is_fullscreen = (win_w >= 1200 and win_h >= 700)

        if is_fullscreen and (cls_name == "SDL_app" or win_w >= 1024):
            found = True
            return False
        return True

    user32.EnumWindows(WNDENUMPROC(_cb), 0)
    return found


def close_steam_big_picture() -> bool:
    """Штатно закрывает Steam Big Picture через steam.exe steam://close/bigpicture без завершения процессов."""
    steam_pids, all_steam_pids = _get_steam_pids()
    if not steam_pids:
        return False

    if not _has_fullscreen_steam_window(all_steam_pids):
        return False

    steam_exe = _get_steam_exe_path(steam_pids)
    if not steam_exe:
        log.warning("steam.exe не найден для закрытия Big Picture")
        return False

    detached = getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
    try:
        subprocess.Popen([steam_exe, "steam://close/bigpicture"], creationflags=detached)
        log.info("Steam Big Picture → %s steam://close/bigpicture", steam_exe)
        return True
    except Exception as e:  # noqa: BLE001
        log.warning("Steam close error: %s", e)
        return False


def apply_steam_big_picture(action: str) -> None:
    """action: 'open' | 'close' | 'none'."""
    if action == "open":
        try:
            os.startfile("steam://open/bigpicture")  # type: ignore[attr-defined]
            log.info("Steam Big Picture → open")
        except Exception as e:  # noqa: BLE001
            log.warning("Steam open error: %s", e)
    elif action == "close":
        close_steam_big_picture()
