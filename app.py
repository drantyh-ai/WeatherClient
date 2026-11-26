# -*- coding: utf-8 -*-
"""
app.py — точка входу клієнтського застосунку (macOS / Linux / Windows).

Спочатку запустіть консольний сервер:
    python server.py

Потім клієнтську частину:
    python app.py
або подвійним кліком на файл run.command

Клієнт працює через TCP (лабораторна робота № 3) і реалізує вимоги
методички до лабораторної роботи № 2:
  * прив'язка даних (binding.py, tk.StringVar + ModelBinding);
  * багатовіконний інтерфейс (модальні діалоги Toplevel);
  * стилі та кольори в окремому файлі (styles.py);
  * методи GET та SET для полів класів (models.py, @property);
  * конструкція try/except у всіх операціях (services.py, views/*.py).

Адресу сервера можна змінити змінною середовища WEATHER_SERVER,
наприклад: WEATHER_SERVER=192.168.1.10:5050
"""
import os
import sys
import tkinter as tk
from tkinter import messagebox

from protocol import DEFAULT_HOST, DEFAULT_PORT
from remote_service import RemoteService
from services import AppError, Session
from styles import COLORS, configure_styles, init_fonts

APP_TITLE = "Система моніторингу та ведення історії погоди — клієнтська частина"


def server_address():
    """Адреса TCP-сервера: host та port (змінна середовища WEATHER_SERVER)."""
    raw = os.environ.get("WEATHER_SERVER", "").strip()
    if raw:
        try:
            host, port = raw.rsplit(":", 1)
            return host or DEFAULT_HOST, int(port)
        except (ValueError, TypeError):
            pass
    return DEFAULT_HOST, DEFAULT_PORT


class WeatherApp:
    """
    Клас застосунку: зберігає головне вікно, сервіс даних і сеанс
    користувача та перемикає екрани (вхід <-> головне вікно).
    """

    def __init__(self):
        self.root = tk.Tk()
        init_fonts(self.root)
        configure_styles(self.root)

        self.root.title(APP_TITLE)
        self.root.configure(bg=COLORS["window"])
        self.root.minsize(1120, 700)

        host, port = server_address()
        self.service = RemoteService(host, port)
        self.session = Session()
        self.current_screen = None

        # глобальний перехоплювач непередбачених помилок
        self.root.report_callback_exception = self.on_unhandled_exception

        try:
            self.service.ping()
        except AppError as error:
            messagebox.showerror("Сервер недоступний", str(error),
                                 parent=self.root)
            self.root.destroy()
            raise

        self.root.protocol("WM_DELETE_WINDOW", self.on_window_close)
        self.show_login()

    # ------------------------------------------------------------------
    def on_window_close(self):
        """Закриває TCP-з'єднання і завершує роботу застосунку."""
        try:
            self.service.close()
        except Exception:                                # noqa: BLE001
            pass
        self.root.destroy()

    def on_unhandled_exception(self, exc_type, exc_value, _traceback):
        """Показує повідомлення про непередбачену помилку."""
        messagebox.showerror("Непередбачена помилка",
                             "Під час роботи програми сталася помилка:\n{0}".format(exc_value),
                             parent=self.root)

    # ------------------------------------------------------------------
    def _clear_screen(self):
        if self.current_screen is not None:
            try:
                self.current_screen.destroy()
            except Exception:                            # noqa: BLE001
                pass
            self.current_screen = None

    def show_login(self):
        """Показує екран входу в систему."""
        from views.login_window import LoginWindow
        self._clear_screen()
        self.root.geometry("1120x780")
        self.current_screen = LoginWindow(self.root, self)

    def show_main(self):
        """Показує головне вікно (після успішного входу)."""
        from views.main_window import MainWindow
        self._clear_screen()
        self.root.geometry("1440x840")
        self.current_screen = MainWindow(self.root, self)

    # ------------------------------------------------------------------
    def run(self):
        self.root.mainloop()


def main():
    """Точка входу програми."""
    try:
        app = WeatherApp()
    except tk.TclError as error:
        print("Не вдалося створити графічне вікно: {0}".format(error), file=sys.stderr)
        print("Переконайтеся, що програма запускається у графічній сесії macOS.",
              file=sys.stderr)
        return 1
    except AppError as error:
        print("Немає зв'язку із сервером: {0}".format(error), file=sys.stderr)
        return 1
    except Exception as error:                           # noqa: BLE001
        print("Помилка запуску застосунку: {0}".format(error), file=sys.stderr)
        return 1

    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
