# SceneShift

**One-Click Display, Audio & Software HDMI-CEC Profile Switcher for Windows**  
*Переключатель профилей экранов, звука и программного HDMI-CEC для Windows в один клик*

[English](#english) | [Русский](#русский)

---

<a name="english"></a>
## English

### Overview
**SceneShift** reduces the daily routine of manually switching monitors, audio outputs, TV HDMI inputs, and streaming modes on Windows. Designed for multi-screen setups where a single PC drives a desktop monitor, a living-room TV, and handheld streaming devices (Steam Deck / Moonlight / Virtual Desktop).

### Common Use Cases
* **Work & Desktop Mode:** Switch to your primary monitor and desktop speakers or wired headset in one click.
* **Couch Gaming & Movies on TV:** Wake your Android TV / Google TV over the network, switch it to the PC's HDMI port, move the desktop to the TV, and route audio to TV HDMI or wireless earbuds (AirPods).
* **Handheld Remote Play (Steam Deck):** Launch a clean virtual display profile for Moonlight / Apollo streaming with automatic return to your desktop monitor once the stream ends.

### Screenshots

| Main Profiles | Global Hotkeys | TV & HDMI-CEC Setup |
| :---: | :---: | :---: |
| ![Main Profiles](https://github.com/user-attachments/assets/39d28c01-0ce4-4e7b-a0e6-bccb3aa3db26) | ![Global Hotkeys](https://github.com/user-attachments/assets/e90a20b3-de06-4ba9-975b-6430016afb6c) | ![TV & HDMI-CEC Setup](https://github.com/user-attachments/assets/f6d4de9d-dbf5-4341-a487-82920f0911ee) |

### Key Features
* **One-Click Scene Profiles:** Switch Windows display topology (`SetDisplayConfig` / `DisplaySwitch`) and default audio output (`pycaw`) simultaneously via GUI tiles, floating quick-widget, system tray, or global hotkeys (`Ctrl + PgUp/PgDn`, etc.).
* **Software HDMI-CEC over Network (ADB + Wake-on-LAN):**
  * Wakes Android TV / Google TV devices via Wake-on-LAN (auto-collecting the TV's MAC address on first connection) and ADB `KEYCODE_WAKEUP`.
  * Dynamically discovers and caches `content://android.media.tv/passthrough/...` input URIs (with automatic `KEYCODE_TV_INPUT_HDMI_X` fallback) so your TV switches directly to the PC's HDMI port across Realtek, MediaTek, Amlogic, Sony, TCL, Hisense, and Xiaomi firmware.
* **Non-Blocking "Waiting for TV" Flow:** Keeps your primary monitor active with a clear status banner while waiting for the TV to wake up (via network or physical remote) and smoothly hands over video and HDMI/Bluetooth audio once EDID and audio endpoints initialize.
* **Handheld Streaming Mode (Steam Deck):** Dedicated virtual/headless display profile with automatic desktop restoration when the virtual display disconnects.
* **Zero-Config Portable Release:** Single-file `.exe` with bundled `platform-tools` (`adb.exe`) and a 3-step First-Run Wizard that detects your monitors, audio devices, and local TV automatically.
* **Reactive Bilingual UI:** Instant English and Russian switching across all tabs, profile tiles, hotkeys, floating widgets, and tray menus.

### Quick Start (Portable Release)
1. Download **`SceneShift.exe`** from the [Latest Release](https://github.com/MemoryLxRd/SceneShift/releases/latest).
2. Place it in any folder (SceneShift is portable and stores settings in a local `config.json` next to the executable).
3. Launch `SceneShift.exe` *(if Windows SmartScreen appears on an unsigned binary, click **More info → Run anyway**)*.
4. Follow the **3-step Setup Wizard** to bind your displays, audio outputs, and optional TV IP address.

### TV Auto-Wake & HDMI Setup (~1 Minute)
1. On your Android TV / Google TV, enable **Developer Options** (*Settings → About → press Build 7 times*) and turn on **Network / USB Debugging (ADB)**.
2. Enable **Wake on Wi-Fi / Wake on LAN** in your TV's network/power settings (if supported by your TV model).
3. Enter the TV's local IP address in SceneShift (or click **Find TV on LAN**) and click **Test ADB** — accept the *"Allow debugging?"* prompt on your TV screen (*Always allow from this computer*).

### Tech Stack
* **Python 3.11+ / PySide6:** Custom dark/light theme, floating quick-widget, system tray integration, non-blocking worker threads with cancellation tokens.
* **Windows System APIs:** `pycaw` / Core Audio COM interfaces (dynamic endpoint polling), Win32 display topology switching.
* **Hardware Control:** Embedded Android Platform Tools (`adb.exe`), raw UDP magic packets (Wake-on-LAN), ARP table MAC resolution.

---

<a name="русский"></a>
## Русский

### О проекте
**SceneShift** сокращает ежедневную рутину ручного переключения мониторов, устройств вывода звука, входов HDMI на телевизоре и режимов стриминга в Windows. Утилита создана для сценариев, когда один ПК работает с рабочим монитором, телевизором в комнате и портативным стримингом (Steam Deck / Moonlight / Virtual Desktop).

### Основные сценарии
* **Работа за ПК:** мгновенный возврат картинки на основной монитор и переключение звука на настольные колонки или проводные наушники.
* **Игры и кино на телевизоре:** утилита сама разбудит Android TV / Google TV по сети, переключит ТВ на нужный HDMI-вход ПК, переведёт туда экран и направит звук на ТВ или беспроводные наушники (AirPods).
* **Стриминг на портативку (Steam Deck):** запуск виртуального экрана для Moonlight / Apollo без лишних окон на основном мониторе и автоматический возврат на рабочий стол ПК после завершения стрима.

### Скриншоты
| Профили переключения | Ожидание включения ТВ | Настройка ТВ и HDMI-CEC |
| :---: | :---: | :---: |
| ![Профили переключения](https://github.com/user-attachments/assets/77c637c3-6a16-4814-bae9-0d8aa6835a91) | ![Ожидание включения ТВ](https://github.com/user-attachments/assets/35a98c4d-5310-4a41-acc3-27cea338b585) | ![Настройка ТВ и HDMI-CEC](https://github.com/user-attachments/assets/0545f39e-7178-43b4-95d8-d2890410cfae) |
