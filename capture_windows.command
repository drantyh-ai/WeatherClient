#!/bin/bash
# ---------------------------------------------------------------------------
# capture_windows.command — знімки вікон застосунку на macOS.
#
# Запуск: подвійний клік у Finder (або ./capture_windows.command у Терміналі).
# Скрипт відкриває кожне вікно на кілька секунд і зберігає знімок у папку
# screenshots_mac. Потрібен дозвіл «Запис екрана» (Системні параметри →
# Конфіденційність і безпека → Запис екрана) — без нього знімки будуть порожні.
# ---------------------------------------------------------------------------
cd "$(dirname "$0")" || exit 1

if ! command -v python3 >/dev/null 2>&1; then
    echo "Не знайдено python3."
    read -r -p "Натисніть Enter, щоб закрити..."
    exit 1
fi

python3 - <<'PY'
# -*- coding: utf-8 -*-
"""Послідовно відкриває вікна застосунку та зберігає їхні знімки."""
import os
import subprocess
import time
import tkinter as tk

import app as app_module
from styles import configure_styles, init_fonts

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "screenshots_mac")
os.makedirs(OUT_DIR, exist_ok=True)


def capture(window, name):
    """Знімок області вікна через системну утиліту screencapture."""
    window.update_idletasks()
    window.update()
    time.sleep(0.8)                       # час, щоб вікно встигло намалюватися

    x = window.winfo_rootx()
    y = window.winfo_rooty()
    width = window.winfo_width()
    height = window.winfo_height()
    path = os.path.join(OUT_DIR, name)

    try:
        subprocess.run(["screencapture", "-x", "-R",
                        "{0},{1},{2},{3}".format(x, y, width, height), path],
                       check=True)
        print("збережено:", path)
    except Exception as error:            # noqa: BLE001
        print("не вдалося зробити знімок:", error)


def main():
    application = app_module.WeatherApp()
    root = application.root
    service = application.service
    session = application.session

    # 1. вікно входу
    capture(root, "01_login.png")

    # 2. діалог реєстрації
    from views.register_window import RegisterWindow
    register = RegisterWindow(root, service)
    register.update_idletasks()
    capture(register, "02_register.png")
    register.destroy()

    # 3. головне вікно з вибраною станцією та вимірюванням
    session.current_user = service.login("observer", "123456")
    application.show_main()
    main_window = application.current_screen
    root.update_idletasks()
    stations = main_window.stations_tree.get_children()
    if stations:
        main_window.stations_tree.selection_set(stations[0])
        main_window.on_station_select()
    rows = main_window.measurements_tree.get_children()
    if rows:
        main_window.measurements_tree.selection_set(rows[2])
        main_window.on_measurement_select()
    root.update_idletasks()
    capture(root, "03_main.png")

    # 4. діалог деталей метеостанції
    from views.station_details_window import StationDetailsWindow
    station = main_window.view_model.stations[0]
    details = StationDetailsWindow(root, service, station)
    details.update_idletasks()
    time.sleep(0.5)
    capture(details, "04_details.png")
    details.destroy()

    # 5. діалог додавання вимірювання
    from views.add_measurement_window import AddMeasurementWindow
    add = AddMeasurementWindow(root, service, session, station=station)
    add.update_idletasks()
    time.sleep(0.5)
    capture(add, "05_add.png")
    add.view_model.unbind()
    add.destroy()

    # 6. вікно історії погоди
    from views.history_window import HistoryWindow
    history = HistoryWindow(root, service, session)
    history.update_idletasks()
    time.sleep(0.5)
    capture(history, "06_history.png")
    history.destroy()

    root.destroy()
    print("\nГотово. Знімки у папці:", OUT_DIR)


if __name__ == "__main__":
    main()
PY
