# -*- coding: utf-8 -*-
"""Діалогове вікно з даними метеостанції та її останніми вимірюваннями."""
import tkinter as tk
from datetime import datetime, timedelta

from styles import (COLORS, bind_sorting, fill_table, make_button,
                    make_info_block, make_label, make_table,
                    mark_sorted_column, next_sort_state)
from views.base import AppDialog, show_error

RECENT_HEADINGS = (
    ("moment", "Дата і час", 124, "center"),
    ("temperature", "t, °C", 66, "e"),
    ("feels", "відч., °C", 80, "e"),
    ("humidity", "Вологість", 86, "e"),
    ("pressure", "Тиск, гПа", 92, "e"),
    ("wind", "Вітер", 104, "w"),
    ("precipitation", "Опади, мм", 92, "e"),
    ("sky", "Стан неба", 150, "w"),
)

RECENT_SORTS = {
    "moment": lambda m: m.moment,
    "temperature": lambda m: m.temperature,
    "feels": lambda m: m.feels_like,
    "humidity": lambda m: m.humidity,
    "pressure": lambda m: m.pressure,
    "wind": lambda m: m.wind_speed,
    "precipitation": lambda m: m.precipitation,
    "sky": lambda m: (m.sky or "").lower(),
}


class StationDetailsWindow(AppDialog):
    """Модальний діалог «Деталі метеостанції»."""

    RECENT_DAYS = 14

    def __init__(self, parent, service, station):
        super().__init__(parent, "Метеостанція", 900, 660,
                         subtitle=station.city)
        self.service = service
        self.station = station
        self.recent = []
        self.statistics = None
        self.sort_state = ("moment", True)
        self._build_form()
        self.load_data()

    # ------------------------------------------------------------------
    def _build_form(self):
        # кнопки — внизу, щоб таблиця їх не перекривала
        buttons = tk.Frame(self.body, bg=COLORS["window"])
        buttons.pack(side="bottom", fill="x", pady=(14, 0))
        make_button(buttons, "Закрити", self.on_close, "primary",
                    padx=22).pack(side="right")
        make_button(buttons, "Оновити", self.load_data, "secondary",
                    padx=22).pack(side="right", padx=(0, 10))

        self.summary = make_info_block(self.body, kind="mono_small",
                                       bg=COLORS["accent_soft"], wraplength=820)
        self.summary.pack(side="bottom", fill="x", pady=(12, 0))

        self.station_info = make_info_block(self.body, kind="mono",
                                            bg=COLORS["stripe"], wraplength=820)
        self.station_info.pack(side="top", fill="x")

        make_label(self.body, "Вимірювання за останні {0} днів".format(self.RECENT_DAYS),
                   "section").pack(side="top", anchor="w", pady=(16, 8))

        table = make_table(self.body, RECENT_HEADINGS, height=8)
        table.pack(side="top", fill="both", expand=True)
        self.recent_tree = table.tree
        bind_sorting(self.recent_tree, RECENT_HEADINGS, self.sort_recent)
        mark_sorted_column(self.recent_tree, RECENT_HEADINGS, *self.sort_state)

    def sort_recent(self, key):
        """Сортує останні вимірювання; повторний клік змінює напрямок."""
        self.sort_state = next_sort_state(self.sort_state, key)
        mark_sorted_column(self.recent_tree, RECENT_HEADINGS, *self.sort_state)
        self.refresh_recent()

    def refresh_recent(self):
        """Перемальовує таблицю останніх вимірювань."""
        sorter = RECENT_SORTS.get(self.sort_state[0])
        items = self.recent
        if sorter is not None:
            items = sorted(items, key=sorter, reverse=self.sort_state[1])
        rows = []
        for item in items:
            rows.append((str(item.id), (
                item.moment_text,
                "{0:+.1f}".format(item.temperature),
                "{0:+.1f}".format(item.feels_like),
                "{0} %".format(item.humidity),
                "{0:.0f}".format(item.pressure),
                "{0} {1:.1f}".format(item.wind_direction, item.wind_speed),
                "{0:.1f}".format(item.precipitation),
                item.sky)))
        fill_table(self.recent_tree, rows,
                   tag_for=lambda iid, values: ["warning"]
                   if any(m.id == int(iid) and m.has_warning for m in self.recent)
                   else [])

    # ------------------------------------------------------------------
    def load_data(self):
        """Завантажує дані станції, останні вимірювання та статистику."""
        try:
            self.station = self.service.get_station(self.station.id)
            date_from = datetime.now().date() - timedelta(days=self.RECENT_DAYS)
            self.recent = self.service.search_measurements(
                station_id=self.station.id, date_from=date_from)
            self.statistics = self.service.get_statistics(
                station_id=self.station.id, date_from=date_from)

            self.station_info.configure(text=(
                "Код станції: {0}\nМісто: {1}\nОбласть: {2}\nКоординати: {3}\n"
                "Висота над рівнем моря: {4} м\nСтан: {5}").format(
                self.station.code, self.station.city, self.station.region,
                self.station.coordinates_text, self.station.altitude,
                self.station.status_text))
            self.summary.configure(
                text="Підсумки за {0} днів\n{1}".format(
                    self.RECENT_DAYS, self.statistics.summary_text))

            self.refresh_recent()
        except Exception as error:                       # noqa: BLE001
            show_error(self, "Не вдалося завантажити дані метеостанції:\n{0}".format(error))
