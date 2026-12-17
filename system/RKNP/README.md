# RKNP — LAN File Transfer (Windows / macOS / Linux)

## Состав папки `RKNP`

- `test1.py` — главный кроссплатформенный исходный файл приложения
- `dist/LANFileTransfer.exe` — готовый standalone EXE для Windows (Python не требуется)
- `run_windows.bat` / `run_macos.sh` / `run_linux.sh` — скрипты запуска на каждой ОС
- `build_windows.bat` / `build_macos.sh` / `build_linux.sh` — скрипты сборки на каждой ОС
- `packaging/lan_file_transfer.spec` — конфигурация PyInstaller
- `packaging/linux/lan-file-transfer.desktop` — ярлык для Linux
- `.github/workflows/build.yml` — автоматическая сборка и тесты через GitHub Actions
- `tests/test_cross_platform.py` — модульные и интеграционные тесты
- `requirements.txt`, `requirements-build.txt` — зависимости (для работы из исходников нужен только Python 3.10+ и `tkinter`)

---

## Инструкция запуска по ОС

### 1. Windows (10 / 11, x64 / ARM64)

- **Без установки Python (готовый EXE):**
  Запустите `dist\LANFileTransfer.exe` (или `run_windows.bat` двойным кликом).
- **Из исходников (если установлен Python 3.10+):**
  ```bat
  py -3 test1.py
  ```
- **Сборка EXE заново:**
  ```bat
  build_windows.bat
  ```

### 2. macOS (Intel x86_64 и Apple Silicon ARM64)

- **Запуск из исходников:**
  ```bash
  cd /путь/к/RKNP
  chmod +x run_macos.sh build_macos.sh
  ./run_macos.sh
  ```
  (или напрямую `python3 test1.py`; при отсутствии `tkinter` скрипт сам попробует найти Python с Tk или установить `python-tk` через Homebrew).
- **Сборка `.app` и `.dmg` на macOS:**
  ```bash
  ./build_macos.sh
  ```
  После сборки появится `dist/LAN File Transfer.app` и `dist/LANFileTransfer-macOS-<архитектура>.dmg`. Повторный запуск `./run_macos.sh` откроет `.app`.

### 3. Linux (Ubuntu, Debian, Fedora, Arch, openSUSE — x86_64 / ARM64)

- **Запуск из исходников:**
  ```bash
  cd /путь/к/RKNP
  chmod +x run_linux.sh build_linux.sh
  ./run_linux.sh
  ```
  При отсутствии `python3-tk` приложение само предложит/выполнит установку через `apt-get`, `dnf`, `pacman` или `zypper` (либо установите вручную, например `sudo apt-get install python3-tk`).
- **Сборка бинарника, `.deb` и `AppImage` на Linux:**
  ```bash
  ./build_linux.sh
  ```
  После сборки `dist/LANFileTransfer` запускается напрямую или через `./run_linux.sh`.

### 4. Сетевые требования (все ОС)

- Оба компьютера должны находиться в одной локальной сети.
- Для приёма файлов и автопоиска откройте в брандмауэре/Firewall порты **TCP `5000`** (передача) и **UDP `5001`** (автообнаружение).
