# -*- coding: utf-8 -*-
"""
capture_screens.py — знімки вікон застосунку для звітів (Windows).

Скрипт запускає консольний сервер у окремому вікні, підключає клієнтську
частину, послідовно відкриває екрани й діалоги та зберігає знімки у папку
screenshots. Наприкінці знімаються консоль сервера (протокол обміну) та
консоль MySQL (записи в базі). Потрібен запущений MySQL і Pillow.

Запуск:
    python capture_screens.py
"""
import ctypes
import os
import socket
import subprocess
import sys
import time
from ctypes import wintypes

from PIL import ImageGrab

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(ROOT, "screenshots")
SERVER_TITLE = "WEATHER-SERVER-17"
DB_TITLE = "WEATHER-DB-17"
HOST, PORT = "127.0.0.1", 5050

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.FindWindowW.restype = wintypes.HWND
user32.FindWindowW.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR)
EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def dpi_scale():
    """Коефіцієнт масштабування екрана: Tk дає логічні, а ImageGrab — фізичні px."""
    try:
        return ctypes.WinDLL("shcore").GetScaleFactorForDevice(0) / 100.0
    except OSError:
        return 1.0


SCALE = dpi_scale()


def find_window(fragment):
    """Знаходить вікно, у заголовку якого є fragment (регістр не важливий)."""
    found = []

    def callback(handle, _param):
        length = user32.GetWindowTextLengthW(handle)
        if length:
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(handle, buffer, length + 1)
            if fragment.lower() in buffer.value.lower():
                found.append(handle)
        return True

    user32.EnumWindows(EnumProc(callback), 0)
    return found[0] if found else None


def wait_for_window(fragment, timeout=30):
    """Чекає появи вікна із заданим фрагментом заголовка."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        handle = find_window(fragment)
        if handle:
            return handle
        time.sleep(0.3)
    return None


def wait_for_server(host, port, timeout=40):
    """Чекає, доки сервер почне приймати TCP-з'єднання."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.4)
    return False


def hide(handle):
    if handle:
        user32.ShowWindow(handle, 0)          # SW_HIDE


def bring_to_front(handle):
    if handle:
        user32.ShowWindow(handle, 9)          # SW_RESTORE
        user32.SetWindowPos(handle, wintypes.HWND(-1), 0, 0, 0, 0,
                            0x0001 | 0x0002)  # SWP_NOSIZE | SWP_NOMOVE
        user32.SetForegroundWindow(handle)


def capture(widget, name, settle=0.8):
    """Знімок області вікна widget (Tk-вікно або діалог).

    Головне вікно залишається «поверх усіх», тому кожен знімок тимчасово
    піднімається в топ: інакше діалог знімається разом із вікном під ним.
    """
    widget.lift()
    try:
        widget.attributes("-topmost", True)
    except Exception:                                     # noqa: BLE001
        pass
    widget.update_idletasks()
    widget.update()
    time.sleep(settle)
    widget.update()
    x = int(widget.winfo_rootx() * SCALE)
    y = int(widget.winfo_rooty() * SCALE)
    width = int(widget.winfo_width() * SCALE)
    height = int(widget.winfo_height() * SCALE)
    path = os.path.join(OUT_DIR, name)
    ImageGrab.grab(bbox=(x, y, x + width, y + height)).save(path)
    try:
        widget.attributes("-topmost", False)
    except Exception:                                     # noqa: BLE001
        pass
    print("збережено:", name, "{0}x{1}".format(width, height))


def capture_console(fragment, name):
    """Знімок вікна консолі за фрагментом заголовка."""
    handle = wait_for_window(fragment, timeout=20)
    if not handle:
        print("не знайдено вікно консолі:", fragment)
        return
    bring_to_front(handle)
    user32.MoveWindow(handle, 40, 24, 1820, 1010, True)
    time.sleep(1.5)
    rect = wintypes.RECT()
    user32.GetWindowRect(handle, ctypes.byref(rect))
    path = os.path.join(OUT_DIR, name)
    ImageGrab.grab(bbox=(rect.left, rect.top, rect.right, rect.bottom)).save(path)
    print("збережено:", name)


def start_server():
    """Запускає server.py в окремому вікні консолі."""
    command = ("title {0} && mode con: cols=200 lines=48 && chcp 65001 >nul "
               "&& python server.py").format(SERVER_TITLE)
    return subprocess.Popen(["cmd", "/c", command], cwd=ROOT,
                            creationflags=subprocess.CREATE_NEW_CONSOLE)


def start_db_console():
    """Запускає консоль MySQL із вибіркою даних (tools/db_preview.bat)."""
    script = os.path.join("tools", "db_preview.bat")
    return subprocess.Popen(["cmd", "/c", script], cwd=ROOT,
                            creationflags=subprocess.CREATE_NEW_CONSOLE)


def capture_consoles_only():
    """Швидкий режим: знімає лише консолі сервера та MySQL."""
    os.makedirs(OUT_DIR, exist_ok=True)
    server = db_console = None
    try:
        server = start_server()
        if not wait_for_server(HOST, PORT, timeout=60):
            print("Сервер не запустився.", file=sys.stderr)
            return 1
        time.sleep(1.5)

        from remote_service import RemoteService
        service = RemoteService(HOST, PORT)
        try:
            service.ping()
            service.login("admin", "admin123")
            service.get_users()
            service.get_stations_admin()
            service.get_journal("")
            service.get_system_summary()
            service.logout()
        finally:
            service.close()

        server_window = wait_for_window(SERVER_TITLE)
        bring_to_front(server_window)
        time.sleep(1.2)
        capture_console(SERVER_TITLE, "14_server_console.png")
        hide(server_window)

        db_console = start_db_console()
        capture_console(DB_TITLE, "15_mysql_query.png")
        return 0
    finally:
        for process in (db_console, server):
            if process is not None:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)],
                               capture_output=True, check=False)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    server = db_console = None
    application = None
    server_window = None

    try:
        if not wait_for_server(HOST, PORT, timeout=1):
            server = start_server()
            if not wait_for_server(HOST, PORT, timeout=60):
                print("Сервер не запустився. Перевірте MySQL і server.py.",
                      file=sys.stderr)
                return 1
            time.sleep(1.0)
        server_window = find_window(SERVER_TITLE)
        hide(server_window)

        import app as app_module

        application = app_module.WeatherApp()
        root = application.root
        service = application.service
        session = application.session
        root.geometry("1440x800+30+8")
        root.attributes("-topmost", True)
        root.update()

        # ---------- 1. вхід і реєстрація ----------
        capture(root, "01_login.png")

        from views.register_window import RegisterWindow
        register = RegisterWindow(root, service)
        register.update_idletasks()
        capture(register, "02_register.png")
        register.destroy()

        # ---------- 2. головне вікно спостерігача ----------
        session.current_user = service.login("observer", "123456")
        application.show_main()
        root.geometry("1440x800+30+8")
        root.update()
        main_window = application.current_screen

        # демонстраційний період охоплює весь засіяний архів
        main_window.view_model.date_from_var.set("01.09.2026")
        main_window.view_model.date_to_var.set("31.10.2026")
        main_window.search()

        stations = main_window.stations_tree.get_children()
        if stations:
            main_window.stations_tree.selection_set(stations[0])
            main_window.on_station_select()
        rows = main_window.measurements_tree.get_children()
        if rows:
            index = min(2, len(rows) - 1)
            main_window.measurements_tree.selection_set(rows[index])
            main_window.on_measurement_select()
        root.update()
        capture(root, "03_main_observer.png")

        # ---------- 3. картка станції та додавання вимірювання ----------
        from views.station_details_window import StationDetailsWindow
        station = main_window.view_model.stations[0]
        details = StationDetailsWindow(root, service, station)
        details.update_idletasks()
        capture(details, "04_station_details.png")
        details.destroy()

        # додавання вимірювань доступне лише метеорологу й адміністратору
        session.clear()
        session.current_user = service.login("meteor", "admin123")

        from views.add_measurement_window import AddMeasurementWindow
        add = AddMeasurementWindow(root, service, session, station=station)
        add.update_idletasks()
        capture(add, "05_add_measurement.png")
        add.view_model.unbind()
        add.destroy()

        # ---------- 4. історія погоди (роль метеоролога) ----------
        session.clear()
        session.current_user = service.login("meteor", "admin123")
        application.show_main()
        root.geometry("1440x800+30+8")
        root.update()

        from views.history_window import HistoryWindow
        history = HistoryWindow(root, service, session)
        history.update_idletasks()
        history.view_model.period_var.set("Увесь архів")
        history.reload()
        capture(history, "06_history_meteor.png")
        history.destroy()

        # ---------- 5. головне вікно адміністратора ----------
        session.clear()
        session.current_user = service.login("admin", "admin123")
        application.show_main()
        root.geometry("1440x800+30+8")
        root.update()
        admin_window = application.current_screen
        admin_window.view_model.date_from_var.set("01.09.2026")
        admin_window.view_model.date_to_var.set("31.10.2026")
        admin_window.search()
        admin_rows = admin_window.measurements_tree.get_children()
        if admin_rows:
            admin_window.measurements_tree.selection_set(
                admin_rows[min(2, len(admin_rows) - 1)])
            admin_window.on_measurement_select()
        root.update()
        capture(root, "07_main_admin.png")

        # ---------- 6. панель адміністрування ----------
        from views.admin_window import AdminWindow
        admin = AdminWindow(root, service, session)
        admin.update_idletasks()
        admin.reload_all()
        admin.show_tab("overview")
        capture(admin, "08_admin_overview.png")

        admin.show_tab("users")
        capture(admin, "09_admin_users.png")

        from views.user_form_window import UserFormWindow
        user_form = UserFormWindow(admin, service)
        user_form.update_idletasks()
        capture(user_form, "10_admin_user_form.png")
        user_form.form.unbind()
        user_form.destroy()

        admin.show_tab("stations")
        capture(admin, "11_admin_stations.png")

        from views.station_form_window import StationFormWindow
        station_form = StationFormWindow(admin, service)
        station_form.update_idletasks()
        capture(station_form, "12_admin_station_form.png")
        station_form.form.unbind()
        station_form.destroy()

        admin.show_tab("journal")
        admin.reload_journals()
        capture(admin, "13_admin_journal.png")
        admin.destroy()

        # ---------- 7. запис через TCP для звіту ЛР3 ----------
        from datetime import datetime

        from models import Measurement

        demo_station = service.get_station(1)
        demo = service.add_measurement(Measurement(
            station=demo_station,
            moment=datetime(2026, 10, 29, 23, 0),
            temperature=7.4, humidity=89, pressure=1001.0,
            wind_speed=5.2, wind_direction="Пн-Зх", precipitation=1.4,
            sky="Дощ", observer="Демонстрація ЛР3"))

        # ---------- 8. консолі сервера та бази даних ----------
        db_console = start_db_console()
        bring_to_front(server_window)
        time.sleep(1.0)
        capture_console(SERVER_TITLE, "14_server_console.png")
        hide(server_window)

        capture_console(DB_TITLE, "15_mysql_query.png")
        service.delete_measurement(demo.id)

        print("\nГотово. Знімки у папці:", OUT_DIR)
        return 0
    finally:
        hide(server_window)
        if application is not None:
            try:
                application.service.close()
            except Exception:                            # noqa: BLE001
                pass
            try:
                application.root.destroy()
            except Exception:                            # noqa: BLE001
                pass
        for process in (db_console, server):
            if process is not None:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)],
                               capture_output=True, check=False)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "consoles":
        sys.exit(capture_consoles_only())
    sys.exit(main())
