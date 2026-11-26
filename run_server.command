#!/bin/bash
# Запуск консольного TCP-сервера (версія для macOS).
# Достатньо двічі клікнути цей файл у Finder.
cd "$(dirname "$0")" || exit 1

if command -v python3 >/dev/null 2>&1; then
    python3 server.py "$@"
else
    echo "Не знайдено python3. Встановіть Python 3 або запустіть server.py вручну."
    read -r -p "Натисніть Enter, щоб закрити..."
fi
