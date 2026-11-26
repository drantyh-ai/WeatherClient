# -*- coding: utf-8 -*-
"""
Панель адміністрування (варіант 17): користувачі та їхні ролі, метеостанції,
журнал операцій бази даних і журнал TCP-обміну сервера.

Вкладки показуються залежно від прав ролі: спостерігач панель не бачить,
метеоролог працює зі станціями та журналом, адміністратор — з усім.
"""
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

from models import ROLE_ADMIN, ROLE_METEOROLOGIST, ROLE_OBSERVER
from styles import (COLORS, FONTS, bind_sorting, fill_table, make_button,
                    make_caption, make_entry, make_info_block, make_label,
                    make_panel, make_table, mark_sorted_column,
                    next_sort_state)
from viewmodels import AdminViewModel
from views.base import AppDialog, show_error, show_info
from views.station_form_window import StationFormWindow
from views.user_form_window import PasswordWindow, UserFormWindow

USER_HEADINGS = (
    ("id", "№", 46, "center"),
    ("full_name", "Прізвище та ім'я", 200, "w"),
    ("login", "Логін", 110, "w"),
    ("role", "Роль", 128, "w"),
    ("state", "Стан", 96, "w"),
    ("email", "Пошта", 190, "w"),
    ("phone", "Телефон", 130, "w"),
    ("created", "Створено", 90, "center"),
)

USER_SORTS = {
    "id": lambda user: user.id,
    "full_name": lambda user: (user.full_name or "").lower(),
    "login": lambda user: (user.login or "").lower(),
    "role": lambda user: user.role,
    "state": lambda user: user.is_blocked,
    "email": lambda user: (user.email or "").lower(),
    "phone": lambda user: user.phone or "",
    "created": lambda user: user.created_at or datetime.min,
}

STATION_HEADINGS = (
    ("code", "Код", 74, "center"),
    ("name", "Назва", 232, "w"),
    ("city", "Місто", 120, "w"),
    ("region", "Область", 140, "w"),
    ("coordinates", "Координати", 170, "w"),
    ("altitude", "Висота, м", 80, "e"),
    ("count", "Вимірювань", 96, "e"),
    ("state", "Стан", 96, "w"),
)

STATION_SORTS = {
    "code": lambda station: station.code or "",
    "name": lambda station: (station.name or "").lower(),
    "city": lambda station: (station.city or "").lower(),
    "region": lambda station: (station.region or "").lower(),
    "coordinates": lambda station: station.latitude,
    "altitude": lambda station: station.altitude,
    "count": lambda station: station.measurements_count,
    "state": lambda station: station.is_active,
}

TABS = (
    ("overview", "Огляд системи"),
    ("users", "Користувачі та ролі"),
    ("stations", "Метеостанції"),
    ("journal", "Журнали"),
)


class AdminWindow(AppDialog):
    """Головне вікно адміністрування з вкладками."""

    def __init__(self, parent, service, session):
        super().__init__(parent, "Адміністрування", 1240, 800,
                         subtitle="ролі користувачів, метеостанції, журнали")
        self.service = service
        self.session = session
        self.view_model = AdminViewModel(self, service, session)
        self.view_model.on_users_changed = self.refresh_users_table
        self.view_model.on_stations_changed = self.refresh_stations_table
        self.user_sort = ("id", False)
        self.station_sort = ("city", False)


        self.user_trees = {}
        self.station_trees = {}
        self.tab_frames = {}
        self.tab_buttons = {}
        self.active_tab = None

        self._build_layout()
        self.reload_all()

    # ==================================================================
    # Каркас вікна
    # ==================================================================
    def _available_tabs(self):
        tabs = ["overview"]
        if self.session.can("manage_users"):
            tabs.append("users")
        tabs.append("stations")
        tabs.append("journal")
        return tabs

    def _build_layout(self):
        self.tab_bar = tk.Frame(self.body, bg=COLORS["window"])
        self.tab_bar.pack(side="top", fill="x", pady=(0, 12))

        for key, title in TABS:
            if key not in self._available_tabs():
                continue
            button = make_button(self.tab_bar, title,
                                 lambda name=key: self.show_tab(name),
                                 "secondary", padx=16, pady=7)
            button.pack(side="left", padx=(0, 8))
            self.tab_buttons[key] = (button, title)

        bottom = tk.Frame(self.body, bg=COLORS["window"])
        bottom.pack(side="bottom", fill="x", pady=(12, 0))
        make_button(bottom, "Закрити", self.on_close, "primary",
                    padx=22).pack(side="right")
        self.status_label = make_label(bottom, "", "small")
        self.status_label.configure(textvariable=self.view_model.status_var)
        self.status_label.pack(side="left")
        self.error_label = make_label(bottom, "", "danger", wraplength=760)
        self.error_label.configure(textvariable=self.view_model.error_var)
        self.error_label.pack(side="left", padx=(16, 0))

        self.content = tk.Frame(self.body, bg=COLORS["window"])
        self.content.pack(side="top", fill="both", expand=True)

        self._build_overview_tab()
        if "users" in self._available_tabs():
            self._build_users_tab()
        self._build_stations_tab()
        self._build_journal_tab()
        self.show_tab("overview")

    def show_tab(self, name):
        """Перемикає вкладку панелі."""
        try:
            for key, frame in self.tab_frames.items():
                frame.pack_forget()
            self.tab_frames[name].pack(fill="both", expand=True)
            self.active_tab = name
            for key, (button, title) in self.tab_buttons.items():
                button.set_text(("● " if key == name else "") + title)
            self.view_model.error_var.set("")
            self.view_model.status_var.set(self._tab_status(name))
        except KeyError:
            pass

    def _tab_status(self, name):
        model = self.view_model
        if name == "users":
            return "Користувачів у вибірці: {0}.".format(len(model.users))
        if name == "stations":
            return "Метеостанцій у вибірці: {0}.".format(len(model.stations))
        if name == "journal":
            return "Записів у журналі операцій: {0}.".format(
                model.journal_rows)
        return "Зведені показники системи."

    # ==================================================================
    # Вкладка «Огляд системи»
    # ==================================================================
    def _build_overview_tab(self):
        frame = tk.Frame(self.content, bg=COLORS["window"])
        self.tab_frames["overview"] = frame

        left = make_panel(frame, "Зведені показники", accent=COLORS["accent"])
        left.pack(side="left", fill="both", expand=True)
        self.summary_block = make_info_block(
            left.inner, textvariable=self.view_model.summary_var,
            kind="mono", bg=COLORS["accent_soft"], wraplength=560)
        self.summary_block.pack(fill="both", expand=True)
        make_button(left.inner, "Оновити зведення", self.reload_all,
                    "secondary", padx=18).pack(anchor="w", pady=(12, 0))

        right = make_panel(frame, "Матриця прав ролей")
        right.pack(side="left", fill="both", expand=True, padx=(18, 0))
        self.permissions_block = make_info_block(
            right.inner, text=self.permissions_text(), kind="mono_small",
            bg=COLORS["stripe"], wraplength=520)
        self.permissions_block.pack(fill="both", expand=True)

        make_label(right.inner,
                   "Права перевіряються на сервері: навіть якщо клієнтська "
                   "частина надішле заборонений запит, сервер його відхилить.",
                   "small", wraplength=520).pack(anchor="w", pady=(12, 0))

    @staticmethod
    def permissions_text():
        from models import PERMISSIONS, PERMISSION_TITLES

        lines = []
        for role in (ROLE_OBSERVER, ROLE_METEOROLOGIST, ROLE_ADMIN):
            lines.append(role.upper())
            for permission, title in PERMISSION_TITLES.items():
                mark = "✓" if permission in PERMISSIONS[role] else "—"
                lines.append("   {0} {1}".format(mark, title))
            lines.append("")
        return "\n".join(lines).rstrip()

    # ==================================================================
    # Вкладка «Користувачі та ролі»
    # ==================================================================
    def _build_users_tab(self):
        frame = tk.Frame(self.content, bg=COLORS["window"])
        self.tab_frames["users"] = frame

        bar = tk.Frame(frame, bg=COLORS["card"], highlightthickness=1,
                       highlightbackground=COLORS["border"])
        bar.pack(side="top", fill="x", pady=(0, 10))
        row = tk.Frame(bar, bg=COLORS["card"])
        row.pack(fill="x", padx=14, pady=12)

        search_cell = tk.Frame(row, bg=COLORS["card"])
        search_cell.pack(side="left")
        make_caption(search_cell, "Пошук (ПІБ, логін, пошта)").pack(anchor="w")
        entry = make_entry(search_cell, textvariable=self.view_model.user_query_var,
                           width=28)
        entry.pack(anchor="w", pady=(4, 0))
        entry.bind("<Return>", lambda _event: self.reload_users())

        role_cell = tk.Frame(row, bg=COLORS["card"])
        role_cell.pack(side="left", padx=(18, 0))
        make_caption(role_cell, "Роль").pack(anchor="w")
        role_box = ttk.Combobox(
            role_cell, textvariable=self.view_model.user_role_var,
            values=[AdminViewModel.ALL_ROLES, ROLE_OBSERVER,
                    ROLE_METEOROLOGIST, ROLE_ADMIN],
            state="readonly", width=18, style="App.TCombobox")
        role_box.pack(anchor="w", pady=(4, 0))
        role_box.bind("<<ComboboxSelected>>", lambda _event: self.reload_users())

        make_button(row, "Знайти", self.reload_users, "primary",
                    padx=20).pack(side="left", padx=(18, 0), pady=(16, 0))

        actions = tk.Frame(row, bg=COLORS["card"])
        actions.pack(side="right", pady=(16, 0))
        make_button(actions, "Новий користувач", self.new_user, "primary",
                    padx=16).pack(side="right")
        self.edit_user_button = make_button(actions, "Редагувати",
                                            self.edit_user, "secondary",
                                            padx=14)
        self.edit_user_button.pack(side="right", padx=(0, 8))
        self.block_user_button = make_button(actions, "Блокувати",
                                             self.toggle_user_block,
                                             "secondary", padx=14)
        self.block_user_button.pack(side="right", padx=(0, 8))
        make_button(actions, "Пароль", self.reset_password, "secondary",
                    padx=14).pack(side="right", padx=(0, 8))
        make_button(actions, "Видалити", self.delete_user, "danger",
                    padx=14).pack(side="right", padx=(0, 8))

        table = make_table(frame, USER_HEADINGS, height=14,
                           tags={"blocked": {"foreground": COLORS["danger"],
                                             "background": COLORS["danger_soft"]},
                                 "admin": {"foreground": COLORS["primary_dark"]},
                                 "meteor": {"foreground": COLORS["accent_dark"]}})
        table.pack(fill="both", expand=True)
        self.user_trees["main"] = table.tree
        table.tree.bind("<<TreeviewSelect>>", lambda _event: self.on_user_select())
        table.tree.bind("<Double-1>", lambda _event: self.edit_user())
        bind_sorting(table.tree, USER_HEADINGS, self.sort_users)
        mark_sorted_column(table.tree, USER_HEADINGS, *self.user_sort)

    def refresh_users_table(self):
        """Перемальовує таблицю користувачів (модель -> форма)."""
        tree = self.user_trees.get("main")
        if tree is None:
            return

        sorter = USER_SORTS.get(self.user_sort[0])
        users = self.view_model.users
        if sorter is not None:
            users = sorted(users, key=sorter, reverse=self.user_sort[1])
        rows = []
        tags = {}
        for user in users:
            rows.append((str(user.id), (
                user.id, user.full_name, user.login, user.role,
                user.status_text, user.email, user.phone, user.created_text)))
            if user.is_blocked:
                tags[str(user.id)] = ["blocked"]
            elif user.role == ROLE_ADMIN:
                tags[str(user.id)] = ["admin"]
            elif user.role == ROLE_METEOROLOGIST:
                tags[str(user.id)] = ["meteor"]

        fill_table(tree, rows,
                   tag_for=lambda iid, values: tags.get(iid, []))

        selected = self.selected_user()
        if selected is not None and tree.exists(str(selected.id)):
            tree.selection_set(str(selected.id))
        self.on_user_select()

    def sort_users(self, key):
        """Сортує користувачів за стовпцем; повторний клік змінює напрямок."""
        self.user_sort = next_sort_state(self.user_sort, key)
        mark_sorted_column(self.user_trees["main"], USER_HEADINGS,
                           *self.user_sort)
        self.refresh_users_table()

    def reload_users(self):
        try:
            self.view_model.load_users()
            self.view_model.load_summary()
        except Exception as error:                       # noqa: BLE001
            show_error(self, "Не вдалося оновити користувачів:\n{0}".format(error))

    def selected_user(self):
        tree = self.user_trees.get("main")
        if tree is None:
            return None
        selection = tree.selection()
        if not selection:
            return None
        user_id = int(selection[0])
        return next((user for user in self.view_model.users
                     if user.id == user_id), None)

    def on_user_select(self):
        """Оновлює підпис кнопки блокування для вибраного користувача."""
        user = self.selected_user()
        if user is not None:
            self.block_user_button.set_text(
                "Розблокувати" if user.is_blocked else "Блокувати")

    def new_user(self):
        try:
            dialog = UserFormWindow(self, self.service)
            dialog.show()
            if dialog.saved:
                self.reload_users()
        except Exception as error:                       # noqa: BLE001
            show_error(self, "Не вдалося створити користувача:\n{0}".format(error))

    def edit_user(self):
        try:
            user = self.selected_user()
            if user is None:
                show_info(self, "Оберіть користувача в таблиці.", "Увага")
                return
            dialog = UserFormWindow(self, self.service, user)
            dialog.show()
            if dialog.saved:
                self.reload_users()
        except Exception as error:                       # noqa: BLE001
            show_error(self, "Не вдалося відкрити картку користувача:\n{0}".format(
                error))

    def toggle_user_block(self):
        try:
            user = self.selected_user()
            if user is None:
                show_info(self, "Оберіть користувача в таблиці.", "Увага")
                return
            action = "розблокувати" if user.is_blocked else "заблокувати"
            if not messagebox.askyesno(
                    "Підтвердження",
                    "Дійсно {0} користувача «{1}»?".format(action, user.login),
                    parent=self):
                return
            self.view_model.toggle_user_block(user)
            self.on_user_select()
        except Exception as error:                       # noqa: BLE001
            show_error(self, "Не вдалося змінити стан користувача:\n{0}".format(
                error))

    def reset_password(self):
        try:
            user = self.selected_user()
            if user is None:
                show_info(self, "Оберіть користувача в таблиці.", "Увага")
                return
            dialog = PasswordWindow(self, user)
            dialog.show()
            if dialog.password:
                if self.view_model.reset_password(user, dialog.password):
                    show_info(self, "Пароль користувача «{0}» змінено.".format(
                        user.login), "Адміністрування")
        except Exception as error:                       # noqa: BLE001
            show_error(self, "Не вдалося змінити пароль:\n{0}".format(error))

    def delete_user(self):
        try:
            user = self.selected_user()
            if user is None:
                show_info(self, "Оберіть користувача в таблиці.", "Увага")
                return
            if not messagebox.askyesno(
                    "Видалення користувача",
                    "Видалити обліковий запис «{0}»?\n"
                    "Дію не можна скасувати.".format(user.login), parent=self):
                return
            if self.view_model.delete_user(user):
                show_info(self, "Користувача «{0}» видалено.".format(user.login),
                          "Адміністрування")
        except Exception as error:                       # noqa: BLE001
            show_error(self, "Не вдалося видалити користувача:\n{0}".format(error))

    # ==================================================================
    # Вкладка «Метеостанції»
    # ==================================================================
    def _build_stations_tab(self):
        frame = tk.Frame(self.content, bg=COLORS["window"])
        self.tab_frames["stations"] = frame

        bar = tk.Frame(frame, bg=COLORS["card"], highlightthickness=1,
                       highlightbackground=COLORS["border"])
        bar.pack(side="top", fill="x", pady=(0, 10))
        row = tk.Frame(bar, bg=COLORS["card"])
        row.pack(fill="x", padx=14, pady=12)

        search_cell = tk.Frame(row, bg=COLORS["card"])
        search_cell.pack(side="left")
        make_caption(search_cell, "Пошук (назва, місто, область, код)").pack(
            anchor="w")
        entry = make_entry(search_cell,
                           textvariable=self.view_model.station_query_var,
                           width=34)
        entry.pack(anchor="w", pady=(4, 0))
        entry.bind("<Return>", lambda _event: self.reload_stations())

        make_button(row, "Знайти", self.reload_stations, "primary",
                    padx=20).pack(side="left", padx=(18, 0), pady=(16, 0))

        actions = tk.Frame(row, bg=COLORS["card"])
        actions.pack(side="right", pady=(16, 0))
        make_button(actions, "Додати станцію", self.new_station, "primary",
                    padx=16).pack(side="right")
        make_button(actions, "Редагувати", self.edit_station, "secondary",
                    padx=14).pack(side="right", padx=(0, 8))
        self.station_state_button = make_button(actions, "Вимкнути",
                                                self.toggle_station_active,
                                                "secondary", padx=14)
        self.station_state_button.pack(side="right", padx=(0, 8))
        self.delete_station_button = make_button(actions, "Видалити",
                                                 self.delete_station, "danger",
                                                 padx=14)
        self.delete_station_button.pack(side="right", padx=(0, 8))
        self.delete_station_button.set_enabled(
            self.view_model.can_delete_station())

        table = make_table(frame, STATION_HEADINGS, height=14,
                           tags={"inactive": {"foreground": COLORS["muted"],
                                              "background": COLORS["stripe"]}})
        table.pack(fill="both", expand=True)
        self.station_trees["main"] = table.tree
        table.tree.bind("<<TreeviewSelect>>",
                        lambda _event: self.on_station_select())
        table.tree.bind("<Double-1>", lambda _event: self.edit_station())

    def refresh_stations_table(self):
        """Перемальовує таблицю метеостанцій."""
        tree = self.station_trees.get("main")
        if tree is None:
            return

        sorter = STATION_SORTS.get(self.station_sort[0])
        stations = self.view_model.stations
        if sorter is not None:
            stations = sorted(stations, key=sorter,
                              reverse=self.station_sort[1])
        rows = []
        inactive = set()
        for station in stations:
            rows.append((str(station.id), (
                station.code, station.name, station.city, station.region,
                station.coordinates_text, station.altitude,
                station.measurements_count, station.status_text)))
            if not station.is_active:
                inactive.add(str(station.id))

        fill_table(tree, rows,
                   tag_for=lambda iid, values: ["inactive"] if iid in inactive else [])

        selected = self.selected_station()
        if selected is not None and tree.exists(str(selected.id)):
            tree.selection_set(str(selected.id))
        self.on_station_select()

    def sort_stations(self, key):
        """Сортує метеостанції за стовпцем; повторний клік змінює напрямок."""
        self.station_sort = next_sort_state(self.station_sort, key)
        mark_sorted_column(self.station_trees["main"], STATION_HEADINGS,
                           *self.station_sort)
        self.refresh_stations_table()

    def reload_stations(self):
        try:
            self.view_model.load_stations()
            self.view_model.load_summary()
        except Exception as error:                       # noqa: BLE001
            show_error(self, "Не вдалося оновити метеостанції:\n{0}".format(error))

    def selected_station(self):
        tree = self.station_trees.get("main")
        if tree is None:
            return None
        selection = tree.selection()
        if not selection:
            return None
        station_id = int(selection[0])
        return next((station for station in self.view_model.stations
                     if station.id == station_id), None)

    def on_station_select(self):
        station = self.selected_station()
        if station is not None:
            self.station_state_button.set_text(
                "Увімкнути" if not station.is_active else "Вимкнути")

    def new_station(self):
        try:
            dialog = StationFormWindow(self, self.service)
            dialog.show()
            if dialog.saved:
                self.reload_stations()
        except Exception as error:                       # noqa: BLE001
            show_error(self, "Не вдалося створити метеостанцію:\n{0}".format(error))

    def edit_station(self):
        try:
            station = self.selected_station()
            if station is None:
                show_info(self, "Оберіть метеостанцію в таблиці.", "Увага")
                return
            dialog = StationFormWindow(self, self.service, station)
            dialog.show()
            if dialog.saved:
                self.reload_stations()
        except Exception as error:                       # noqa: BLE001
            show_error(self, "Не вдалося відкрити картку станції:\n{0}".format(error))

    def toggle_station_active(self):
        try:
            station = self.selected_station()
            if station is None:
                show_info(self, "Оберіть метеостанцію в таблиці.", "Увага")
                return
            self.view_model.toggle_station_active(station)
            self.on_station_select()
        except Exception as error:                       # noqa: BLE001
            show_error(self, "Не вдалося змінити стан станції:\n{0}".format(error))

    def delete_station(self):
        try:
            station = self.selected_station()
            if station is None:
                show_info(self, "Оберіть метеостанцію в таблиці.", "Увага")
                return
            if not messagebox.askyesno(
                    "Видалення метеостанції",
                    "Видалити станцію «{0}» ({1})?\n"
                    "Разом із нею буде видалено {2} вимірювань.".format(
                        station.name, station.city,
                        station.measurements_count), parent=self):
                return
            if self.view_model.delete_station(station):
                show_info(self, "Станцію «{0}» видалено.".format(station.city),
                          "Адміністрування")
        except Exception as error:                       # noqa: BLE001
            show_error(self, "Не вдалося видалити станцію:\n{0}".format(error))

    # ==================================================================
    # Вкладка «Журнали»
    # ==================================================================
    def _build_journal_tab(self):
        frame = tk.Frame(self.content, bg=COLORS["window"])
        self.tab_frames["journal"] = frame

        bar = tk.Frame(frame, bg=COLORS["card"], highlightthickness=1,
                       highlightbackground=COLORS["border"])
        bar.pack(side="top", fill="x", pady=(0, 10))
        row = tk.Frame(bar, bg=COLORS["card"])
        row.pack(fill="x", padx=14, pady=12)
        make_caption(row, "Фільтр журналу операцій").pack(anchor="w")
        entry = make_entry(row, textvariable=self.view_model.journal_query_var,
                           width=40)
        entry.pack(side="left", anchor="w", pady=(4, 0))
        entry.bind("<Return>", lambda _event: self.reload_journals())
        make_button(row, "Оновити журнали", self.reload_journals, "primary",
                    padx=18).pack(side="right", pady=(14, 0))

        columns = tk.Frame(frame, bg=COLORS["window"])
        columns.pack(fill="both", expand=True)

        left = make_panel(columns, "Журнал операцій (база даних)")
        left.pack(side="left", fill="both", expand=True)
        self.journal_view = self._make_log_view(
            left.inner, self.view_model.journal_text_var)

        if self.session.can("view_server_log"):
            right = make_panel(columns, "Журнал TCP-обміну (консоль сервера)",
                               accent=COLORS["accent"])
            right.pack(side="left", fill="both", expand=True, padx=(16, 0))
            self.server_view = self._make_log_view(
                right.inner, self.view_model.server_log_var)

    def _make_log_view(self, parent, variable):
        """Текстова область лише для читання зі смугою прокрутки."""
        frame = tk.Frame(parent, bg=COLORS["stripe"])
        frame.pack(fill="both", expand=True)

        scrollbar = ttk.Scrollbar(frame, orient="vertical",
                                  style="App.Vertical.TScrollbar")
        scrollbar.pack(side="right", fill="y")
        widget = tk.Text(frame, wrap="none", font=FONTS["mono_small"],
                         bg=COLORS["stripe"], fg=COLORS["text"],
                         relief="flat", highlightthickness=0,
                         yscrollcommand=scrollbar.set, padx=10, pady=8)
        widget.pack(side="left", fill="both", expand=True)
        scrollbar.configure(command=widget.yview)

        def update(*_args):
            widget.configure(state="normal")
            widget.delete("1.0", "end")
            widget.insert("1.0", variable.get())
            widget.configure(state="disabled")

        variable.trace_add("write", update)
        update()
        return widget

    def reload_journals(self):
        try:
            self.view_model.load_journal()
            if self.session.can("view_server_log"):
                self.view_model.load_server_log()
        except Exception as error:                       # noqa: BLE001
            show_error(self, "Не вдалося прочитати журнали:\n{0}".format(error))

    # ==================================================================
    def reload_all(self):
        """Оновлює всі дані панелі."""
        try:
            if self.session.can("manage_users"):
                self.view_model.load_users()
            self.view_model.load_stations()
            self.view_model.load_summary()
            self.view_model.load_journal()
            if self.session.can("view_server_log"):
                self.view_model.load_server_log()
        except Exception as error:                       # noqa: BLE001
            show_error(self, "Не вдалося оновити панель адміністрування:\n{0}".format(
                error))
