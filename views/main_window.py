# -*- coding: utf-8 -*-
"""Головне вікно клієнтської частини: панель станцій, архів вимірювань, графік."""
import tkinter as tk
from tkinter import ttk

from styles import (COLORS, FONTS, bind_sorting, fill_table, make_badge,
                    make_button, make_caption, make_checkbutton, make_divider,
                    make_entry, make_field, make_info_block, make_label,
                    make_navbar, make_panel, make_table, mark_sorted_column,
                    next_sort_state)
from viewmodels import MainViewModel
from views.base import Screen, show_error, show_info
from views.chart import WeatherChart

# розміри робочих зон (пікселі)
RAIL_WIDTH = 250
DETAILS_WIDTH = 330
GUTTER = 14
PAD = 16
CHART_HEIGHT = 172

# висота таблиць у рядках — лише початковий запит: вільне місце панелі
# розподіляється між таблицями, тому вони не виштовхують графік за межі вікна
RAIL_ROWS = 6
ARCHIVE_ROWS = 6

STATION_HEADINGS = (("city", "Станція", 158, "w"),
                    ("temp", "t, °C", 62, "e"))

ARCHIVE_HEADINGS = (
    ("moment", "Дата і час", 118, "center"),
    ("station", "Станція", 150, "w"),
    ("temperature", "t, °C", 58, "e"),
    ("feels", "відч.", 58, "e"),
    ("humidity", "волог.", 60, "e"),
    ("pressure", "тиск", 64, "e"),
    ("wind", "вітер", 86, "w"),
    ("precipitation", "опади", 56, "e"),
    ("sky", "стан неба", 118, "w"),
)

ARCHIVE_SORTS = {
    "moment": lambda m: m.moment,
    "station": lambda m: (m.station_name or "").lower(),
    "temperature": lambda m: m.temperature,
    "feels": lambda m: m.feels_like,
    "humidity": lambda m: m.humidity,
    "pressure": lambda m: m.pressure,
    "wind": lambda m: m.wind_speed,
    "precipitation": lambda m: m.precipitation,
    "sky": lambda m: (m.sky or "").lower(),
}


class MainWindow(Screen):
    """Основне вікно програми: навігація, фільтри, станції, архів, деталі."""

    def build(self):
        self.session = self.app.session
        self.view_model = MainViewModel(self.root, self.app.service, self.session)
        self.view_model.on_measurements_changed = self.refresh_measurements
        self.archive_sort = ("moment", True)
        self.station_sort = ("city", False)

        self.frame.configure(bg=COLORS["window"])
        self._build_status_bar()      # резервує місце внизу екрана
        self._build_navbar()
        self._build_filter_strip()
        self._build_content()

        # перший пошук виконується після того, як форма готова показати результати
        self.refresh_stations()
        self.view_model.search()

    # ==================================================================
    # Навігаційна панель
    # ==================================================================
    def _build_navbar(self):
        bar, right = make_navbar(self.frame, "Метеомоніторинг",
                                 "архів спостережень за погодою України")

        self.favorites_badge = make_badge(right, text="")
        self.favorites_badge.pack(side="left", padx=(0, 10))
        self.user_badge = make_badge(right, text=self.view_model.user_caption)
        self.user_badge.pack(side="left", padx=(0, 16))

        if self.session.can("admin_panel"):
            make_button(right, "Адміністрування", self.open_admin, "nav",
                        width=170).pack(side="left", padx=(0, 10))
        if self.session.can("view_history"):
            make_button(right, "Історія погоди", self.open_history, "nav",
                        width=146).pack(side="left", padx=(0, 10))
        if self.session.can("add_measurement"):
            make_button(right, "Додати вимірювання", self.open_add_measurement,
                        "accent", width=190).pack(side="left", padx=(0, 10))
        make_button(right, "Вихід", self.exit_app, "nav_ghost",
                    width=86).pack(side="left")

    # ==================================================================
    # Стрічка фільтрів
    # ==================================================================
    def _build_filter_strip(self):
        strip = tk.Frame(self.frame, bg=COLORS["card"], highlightthickness=1,
                         highlightbackground=COLORS["border"])
        strip.pack(side="top", fill="x", padx=PAD, pady=(PAD, 0))

        row = tk.Frame(strip, bg=COLORS["card"])
        row.pack(fill="x", padx=16, pady=13)

        search_box = make_field(
            row, "Місто, станція або явище",
            lambda box: make_entry(box, textvariable=self.view_model.search_var,
                                   width=21))
        search_box.pack(side="left")
        search_box.widget.bind("<Return>", lambda _event: self.search())

        self._pack_divider(row)

        region_box = make_field(
            row, "Область",
            lambda box: ttk.Combobox(box, textvariable=self.view_model.region_var,
                                     values=self.view_model.regions,
                                     state="readonly", width=17,
                                     style="App.TCombobox"))
        region_box.pack(side="left")

        self._pack_divider(row)

        dates = tk.Frame(row, bg=COLORS["card"])
        dates.pack(side="left")
        make_caption(dates, "Період").pack(anchor="w")
        cells = tk.Frame(dates, bg=COLORS["card"])
        cells.pack(anchor="w", pady=(4, 0))
        make_entry(cells, textvariable=self.view_model.date_from_var, width=11,
                   mono=True).pack(side="left")
        tk.Label(cells, text="—", font=FONTS["mono"], bg=COLORS["card"],
                 fg=COLORS["muted"]).pack(side="left", padx=6)
        make_entry(cells, textvariable=self.view_model.date_to_var, width=11,
                   mono=True).pack(side="left")

        self._pack_divider(row)

        flags = tk.Frame(row, bg=COLORS["card"])
        flags.pack(side="left", pady=(14, 0))
        make_checkbutton(flags, "Лише небезпечні явища",
                         self.view_model.only_warnings_var).pack(anchor="w")
        make_checkbutton(flags, "Лише улюблені станції",
                         self.view_model.only_favorites_var).pack(anchor="w", pady=(6, 0))

        actions = tk.Frame(row, bg=COLORS["card"])
        actions.pack(side="right")
        make_button(actions, "Знайти", self.search, "primary", width=112).pack(
            side="right")
        make_button(actions, "Скинути", self.reset_filters, "secondary",
                    width=104).pack(side="right", padx=(0, 10))

        self.filter_note = make_label(row, "", "mono_small", anchor="e")
        self.filter_note.pack(side="right", padx=(0, 14))

    def _pack_divider(self, parent):
        """Вертикальний розділювач між групами фільтрів."""
        make_divider(parent, vertical=True).pack(side="left", fill="y",
                                                 padx=16, pady=2)

    # ==================================================================
    # Робоча частина
    # ==================================================================
    def _build_content(self):
        content = tk.Frame(self.frame, bg=COLORS["window"])
        content.pack(side="top", fill="both", expand=True, padx=PAD, pady=PAD)
        content.columnconfigure(0, minsize=RAIL_WIDTH)
        content.columnconfigure(1, weight=1)
        content.columnconfigure(2, minsize=DETAILS_WIDTH)
        content.rowconfigure(0, weight=1)

        self._build_station_rail(content)
        self._build_archive_column(content)
        self._build_details_column(content)

    # ------------------------- панель станцій -------------------------
    def _build_station_rail(self, parent):
        panel = make_panel(parent, "Метеостанції", width=RAIL_WIDTH)
        panel.grid(row=0, column=0, sticky="nsew", padx=(0, GUTTER))

        # усе, що прикріплено донизу, резервує місце до таблиці
        buttons = tk.Frame(panel.inner, bg=COLORS["card"])
        buttons.pack(side="bottom", fill="x", pady=(12, 0))
        self.favorite_button = make_button(buttons, "У улюблені",
                                           self.toggle_favorite, "primary")
        self.favorite_button.pack(fill="x")
        make_button(buttons, "Деталі станції", self.open_station_details,
                    "secondary").pack(fill="x", pady=(8, 0))
        make_button(buttons, "показати усі станції", self.show_all_stations,
                    "link", padx=0, pady=4).pack(anchor="w", pady=(8, 0))

        make_label(panel.inner, "Подвійний клік — картка станції", "caption",
                   wraplength=RAIL_WIDTH - 40).pack(side="bottom", anchor="w",
                                                    pady=(10, 0))

        table = make_table(panel.inner, STATION_HEADINGS, height=RAIL_ROWS,
                           style="Rail.Treeview",
                           tags={"inactive": {"foreground": COLORS["muted"]}})
        table.pack(side="top", fill="both", expand=True)
        self.stations_tree = table.tree
        self.stations_tree.bind("<<TreeviewSelect>>", self.on_station_select)
        self.stations_tree.bind("<Double-1>", self.on_station_double_click)
        bind_sorting(self.stations_tree, STATION_HEADINGS, self.sort_stations)
        mark_sorted_column(self.stations_tree, STATION_HEADINGS,
                           *self.station_sort)

    # --------------------- архів вимірювань і графік ---------------------
    def _build_archive_column(self, parent):
        column = tk.Frame(parent, bg=COLORS["window"])
        column.grid(row=0, column=1, sticky="nsew")

        chart_panel = make_panel(column, "Графік температури", accent=COLORS["accent"])
        chart_panel.pack(side="bottom", fill="x", pady=(GUTTER, 0))
        self.chart = WeatherChart(chart_panel.inner, height=CHART_HEIGHT)
        self.chart.pack(fill="x")

        archive_panel = make_panel(column, "Архів вимірювань")
        archive_panel.pack(side="top", fill="both", expand=True)

        table = make_table(archive_panel.inner, ARCHIVE_HEADINGS, height=ARCHIVE_ROWS,
                           tags={"favorite": {"foreground": COLORS["primary_dark"]}})
        table.pack(fill="both", expand=True)
        self.measurements_tree = table.tree
        self.measurements_tree.bind("<<TreeviewSelect>>", self.on_measurement_select)
        bind_sorting(self.measurements_tree, ARCHIVE_HEADINGS, self.sort_archive)
        mark_sorted_column(self.measurements_tree, ARCHIVE_HEADINGS,
                           *self.archive_sort)

    # --------------------------- деталі й підсумки ---------------------------
    def _build_details_column(self, parent):
        column = tk.Frame(parent, bg=COLORS["window"])
        column.grid(row=0, column=2, sticky="nsew", padx=(GUTTER, 0))
        column.rowconfigure(1, weight=1)

        details_panel = make_panel(column, "Деталі вимірювання")
        details_panel.grid(row=0, column=0, sticky="new")
        self.details_label = make_info_block(
            details_panel.inner, textvariable=self.view_model.details_var,
            kind="mono", wraplength=DETAILS_WIDTH - 60)
        self.details_label.pack(fill="x")

        stats_panel = make_panel(column, "Підсумки вибірки", accent=COLORS["accent"])
        stats_panel.grid(row=1, column=0, sticky="nsew", pady=(GUTTER, 0))
        self.stats_label = make_info_block(
            stats_panel.inner, textvariable=self.view_model.stats_var,
            kind="mono_small", bg=COLORS["accent_soft"],
            wraplength=DETAILS_WIDTH - 60)
        self.stats_label.pack(side="top", fill="x")

    # ==================================================================
    # Рядок стану
    # ==================================================================
    def _build_status_bar(self):
        bar = tk.Frame(self.frame, bg=COLORS["nav_deep"], height=36)
        bar.pack(side="bottom", fill="x")
        bar.pack_propagate(False)

        tk.Label(bar, textvariable=self.view_model.status_var, font=FONTS["small"],
                 bg=COLORS["nav_deep"], fg=COLORS["nav_muted"],
                 anchor="w").pack(side="left", padx=20)
        self.counter_badge = make_badge(bar, text="")
        self.counter_badge.configure(bg=COLORS["nav_deep"], fg=COLORS["accent"])
        self.counter_badge.pack(side="right", padx=20)

    # ==================================================================
    # Оновлення форми (модель -> форма)
    # ==================================================================
    def refresh_stations(self):
        """Перемальовує ліву панель метеостанцій."""
        data = self.view_model.station_rows()
        key, reverse = self.station_sort
        if key == "temp":
            data.sort(key=lambda row: row[1].temperature if row[1]
                      else float("-inf"), reverse=reverse)
        else:
            data.sort(key=lambda row: row[0].city.lower(), reverse=reverse)
        rows = []
        inactive = set()
        for station, latest, favorite in data:
            mark = "★ " if favorite else ""
            temperature = "{0:+.1f}".format(latest.temperature) if latest else "—"
            rows.append((str(station.id), (mark + station.city, temperature)))
            if not station.is_active:
                inactive.add(str(station.id))

        fill_table(self.stations_tree, rows,
                   tag_for=lambda iid, values: ["inactive"] if iid in inactive else [])

        if self.view_model.station_filter_id:
            iid = str(self.view_model.station_filter_id)
            if self.stations_tree.exists(iid):
                self.stations_tree.selection_set(iid)

        self.refresh_filter_note()

    def refresh_measurements(self):
        """Перемальовує таблицю архіву, графік і панелі праворуч."""
        favorite_ids = {station.id for station in self.session.favorites}
        items = self.view_model.measurements
        sorter = ARCHIVE_SORTS.get(self.archive_sort[0])
        if sorter is not None:
            items = sorted(items, key=sorter, reverse=self.archive_sort[1])
        rows = []
        for item in items:
            rows.append((str(item.id), (
                item.moment_text, item.station_name,
                "{0:+.1f}".format(item.temperature),
                "{0:+.1f}".format(item.feels_like),
                "{0}".format(item.humidity),
                "{0:.0f}".format(item.pressure),
                "{0} {1:.1f}".format(item.wind_direction, item.wind_speed),
                "{0:.1f}".format(item.precipitation),
                item.sky)))

        def tags_for(iid, _values):
            measurement = next((m for m in self.view_model.measurements
                                if str(m.id) == iid), None)
            if measurement is None:
                return []
            if measurement.has_warning:
                return ["warning"]
            return ["favorite"] if measurement.station.id in favorite_ids else []

        fill_table(self.measurements_tree, rows, tag_for=tags_for)

        selected = self.view_model.selected_measurement
        if selected is not None:
            iid = str(selected.id)
            if self.measurements_tree.exists(iid):
                self.measurements_tree.selection_set(iid)
                self.measurements_tree.see(iid)

        self.chart.set_series(self.view_model.chart_series(),
                              "температура за вибіркою")
        self.counter_badge.configure(text="{0} записів".format(len(rows)))
        self.refresh_favorite_button()
        self.refresh_favorites_caption()
        self.refresh_filter_note()

    def refresh_favorite_button(self):
        """Оновлює підпис кнопки улюблених станцій."""
        station = self.selected_station()
        if station is None:
            self.favorite_button.set_text("У улюблені")
            self.favorite_button.set_enabled(False)
            return
        self.favorite_button.set_enabled(True)
        self.favorite_button.set_text(
            "Прибрати з улюблених" if self.session.is_favorite(station.id)
            else "У улюблені")

    def refresh_favorites_caption(self):
        """Показує в навігації кількість улюблених станцій."""
        count = self.session.favorites_count
        self.favorites_badge.configure(text="★ {0}".format(count) if count else "★ —")

    def refresh_filter_note(self):
        """Показує в стрічці фільтрів, яку станцію обмежено вибірку."""
        station_id = self.view_model.station_filter_id
        station = next((s for s in self.view_model.stations if s.id == station_id),
                       None) if station_id else None
        self.filter_note.configure(
            text=("фільтр: " + station.city) if station else "усі станції")

    # ==================================================================
    # Допоміжне
    # ==================================================================
    def selected_station(self):
        """Станція, виділена в лівій панелі (або станція вибраного вимірювання)."""
        selection = self.stations_tree.selection()
        if selection:
            station_id = int(selection[0])
            return next((s for s in self.view_model.stations
                         if s.id == station_id), None)
        item = self.view_model.selected_measurement
        return item.station if item is not None else None

    # ==================================================================
    # Обробники подій форми
    # ==================================================================
    def search(self):
        try:
            self.view_model.search()
        except Exception as error:                       # noqa: BLE001
            show_error(self.root, "Помилка під час пошуку:\n{0}".format(error))

    def reset_filters(self):
        try:
            self.view_model.reset_filters()
            self.stations_tree.selection_remove(*self.stations_tree.selection())
            self.refresh_stations()
        except Exception as error:                       # noqa: BLE001
            show_error(self.root, "Не вдалося скинути фільтри:\n{0}".format(error))

    def sort_archive(self, key):
        """Сортує архів за стовпцем; повторний клік змінює напрямок."""
        self.archive_sort = next_sort_state(self.archive_sort, key)
        mark_sorted_column(self.measurements_tree, ARCHIVE_HEADINGS,
                           *self.archive_sort)
        self.refresh_measurements()

    def sort_stations(self, key):
        """Сортує панель станцій за назвою або останньою температурою."""
        self.station_sort = next_sort_state(self.station_sort, key)
        mark_sorted_column(self.stations_tree, STATION_HEADINGS,
                           *self.station_sort)
        self.refresh_stations()

    def on_measurement_select(self, _event=None):
        try:
            selection = self.measurements_tree.selection()
            if not selection:
                return
            measurement_id = int(selection[0])
            item = next((m for m in self.view_model.measurements
                         if m.id == measurement_id), None)
            self.view_model.select(item)
        except Exception as error:                       # noqa: BLE001
            show_error(self.root, "Не вдалося показати деталі вимірювання:\n"
                                  "{0}".format(error))

    def on_station_select(self, _event=None):
        try:
            selection = self.stations_tree.selection()
            if not selection:
                return
            self.view_model.select_station(int(selection[0]))
            self.refresh_favorite_button()
            self.refresh_filter_note()
        except Exception as error:                       # noqa: BLE001
            show_error(self.root, "Не вдалося відфільтрувати архів за станцією:\n"
                                  "{0}".format(error))

    def on_station_double_click(self, _event=None):
        self.open_station_details()

    def show_all_stations(self):
        """Знімає обмеження однією станцією."""
        try:
            self.stations_tree.selection_remove(*self.stations_tree.selection())
            self.view_model.select_station(None)
            self.refresh_favorite_button()
        except Exception as error:                       # noqa: BLE001
            show_error(self.root, "Не вдалося показати усі станції:\n{0}".format(error))

    def toggle_favorite(self):
        try:
            station = self.selected_station()
            if station is None:
                show_info(self.root, "Спочатку оберіть метеостанцію в лівій панелі.",
                          "Увага")
                return

            if self.view_model.toggle_favorite(station) is None:
                show_info(self.root, self.view_model.error_var.get() or
                          "Не вдалося оновити улюблені станції.", "Увага")
                return
            self.refresh_stations()
            self.refresh_favorite_button()
            self.refresh_favorites_caption()
            self.refresh_measurements()
        except Exception as error:                       # noqa: BLE001
            show_error(self.root, "Не вдалося оновити улюблені станції:\n{0}".format(error))

    def open_station_details(self):
        try:
            station = self.selected_station()
            if station is None:
                show_info(self.root, "Спочатку оберіть метеостанцію в лівій панелі "
                                     "або вимірювання в архіві.", "Увага")
                return

            from views.station_details_window import StationDetailsWindow
            StationDetailsWindow(self.root, self.app.service, station).show()
        except Exception as error:                       # noqa: BLE001
            show_error(self.root, "Не вдалося відкрити дані метеостанції:\n"
                                  "{0}".format(error))

    def open_add_measurement(self):
        try:
            station = self.selected_station()
            from views.add_measurement_window import AddMeasurementWindow
            dialog = AddMeasurementWindow(self.root, self.app.service,
                                          self.session, station=station)
            dialog.show()
            if dialog.saved:
                self.refresh_stations()
                self.search()
        except Exception as error:                       # noqa: BLE001
            show_error(self.root, "Не вдалося відкрити вікно додавання "
                                  "вимірювання:\n{0}".format(error))

    def open_history(self):
        try:
            from views.history_window import HistoryWindow
            HistoryWindow(self.root, self.app.service, self.session).show()
            self.search()
        except Exception as error:                       # noqa: BLE001
            show_error(self.root, "Не вдалося відкрити історію погоди:\n{0}".format(error))

    def open_admin(self):
        """Відкриває панель адміністрування (доступна за правом admin_panel)."""
        try:
            from views.admin_window import AdminWindow
            AdminWindow(self.root, self.app.service, self.session).show()
            self.refresh_stations()
            self.search()
        except Exception as error:                       # noqa: BLE001
            show_error(self.root, "Не вдалося відкрити панель адміністрування:\n"
                                  "{0}".format(error))

    def exit_app(self):
        """Вихід з облікового запису."""
        try:
            from tkinter import messagebox
            answer = messagebox.askyesno(
                "Підтвердження виходу",
                "Завершити роботу із системою моніторингу погоди?",
                parent=self.root)
            if not answer:
                return

            self.session.clear()
            self.app.show_login()
        except Exception as error:                       # noqa: BLE001
            show_error(self.root, "Помилка під час виходу з системи:\n{0}".format(error))
