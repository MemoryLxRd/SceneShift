# SceneShift

**SceneShift** — настольное приложение для Windows (PySide6), позволяющее в один клик или по глобальной горячей клавише переключать конфигурации экранов, аудиовыходов, Smart TV (Wake-on-LAN / ADB) и режим стриминга на портативные консоли (Steam Deck / ROG Ally).

## Основные возможности

- **Профили переключения (сцены):** мгновенное переключение экранов (`DisplaySwitch` и точная мультимониторная раскладка через WinAPI `SetDisplayConfig`) и аудиоустройств (`pycaw` / `SoundVolumeView`).
- **Smart TV:** пробуждение телевизора по Wake-on-LAN и переключение HDMI-входа через ADB.
- **Стриминг на портативку (Beta):** автопоиск виртуального дисплея (`SudoMaker`, `Apollo`, `MttVDD`, `Virtual Display Driver`, `IddSampleDriver`, `Parsec Virtual Display`) с бессрочным ожиданием и единым Toggle-хоткеем (`Ctrl + Alt + S`).
- **Мастер настройки, виджет и трей:** пошаговая настройка, компактный виджет рабочего стола, OSD-уведомления и темы оформления (`Midnight Purple`, `macOS Graphite`, `macOS Light`).

## Быстрый старт (из исходников)

```bat
setup.bat
```

Или вручную:

```bat
.venv\Scripts\python.exe main.py
```

Для запуска в системном трее:

```bat
.venv\Scripts\python.exe main.py --tray
```

## Сборка `.exe`

```bat
build_exe.bat
```

Готовый исполняемый файл будет собран в `dist\SceneShift.exe` со всеми зависимостями и `platform-tools/` (если папка присутствует в корне проекта).
