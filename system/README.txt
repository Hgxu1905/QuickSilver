RKNP — LAN File Transfer (структура конечного продукта)

В корневой папке находятся 3 файла запуска по ОС:
1. LANFileTransfer_Windows.exe  — готовый standalone-файл для Windows x64 (Python не нужен).
2. LANFileTransfer_Linux        — готовый standalone-бинарник для Linux x86_64 (Python не нужен).
3. LANFileTransfer_macOS.command — скрипт-лаунчер для macOS (запускает .app после сборки на Mac или run_macos.sh).
   Примечание: готовый standalone Mach-O (.app / .dmg) нельзя скомпилировать на Linux,
   поэтому для работы на полностью пустом Mac без Python нужно один раз выполнить на Mac:
     cd system/RKNP && ./build_macos.sh
   (либо собрать через GitHub Actions: system/RKNP/.github/workflows/build.yml).

Папка system/:
- system/RKNP/               — исходный код, тесты, упаковка (.deb, .spec), скрипты сборки
- system/docs/               — документация проекта (.docx, .obsidian)
- system/legacy_rknp_project/ — оригинальные файлы из rknp project (1.exe, test1.py, build_mac.sh)
