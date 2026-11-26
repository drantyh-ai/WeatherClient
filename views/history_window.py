# -*- coding: utf-8 -*-
"""Вікно історії погоди: архів спостережень, статистика та експорт звіту."""
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk

from styles import (COLORS, bind_sorting, fill_table, make_button, make_caption,
                    make_checkbutton, make_info_block, make_table,
                    mark_sorted_column, next_sort_state)
from viewmodels import HistoryViewModel
from views.base import AppDialog, show_error, show_info

ARCHIVE_HEADINGS = (
    ("moment", "Дата і час", 118, "center"),
    ("city", "Місто", 104, "w"),
    ("station", "Станція", 168, "w"),
    ("temperature", "t, °C", 60, "e"),
    ("humidity", "Волог.", 60, "e"),
    ("pressure", "Тиск", 66, "e"),
    ("wind", "Вітер", 90, "w"),
    ("precipitation", "Опади", 60, "e"),
    ("sky", "Стан неба", 120, "w"),
    ("observer", "Хто записав", 120, "w"),
)

HISTORY_SORTS = {
    "moment": lambda m: m.moment,
    "city": lambda m: (m.city or "").lower(),
    "station": lambda m: (m.station_name or "").lower(),
    "temperature": lambda m: m.temperature,
    "humidity": lambda m: m.humidity,
    "pressure": lambda m: m.pressure,
    "wind": lambda m: m.wind_speed,
    "precipitation": lambda m: m.precipitation,
    "sky": lambda m: (m.sky or "").lower(),
    "observer": lambda m: (m.observer or "").lower(),
}


class HistoryWindow(AppDialog):
    """Діалог перегляду архіву погоди з фільтрами за періодом і станцією."""

    def __init__(self, parent, service, session):
        super().__init__(parent, "Історія погоди", 1020, 720,
                         subtitle="архів спостережень і статистика вибірки")
        from services import AppError, require_permission
        try:
            require_permission(session.current_user, "view_history")
        except AppError:
            self.destroy()
            raise
        self.service = service
        self.session = session
        self.sort_state = ("moment", True)
        self.view_model = HistoryViewModel(self, service, session)
        self.view_model.on_rows_changed = self.refresh_table
        self._build_form()
        self.refresh_table()

    # ------------------------------------------------------------------
    def _build_form(self):
        # ---------- кнопки внизу (щоб їх не перекривали дані) ----------
        buttons = tk.Frame(self.body, bg=COLORS["window"])
        buttons.pack(side="bottom", fill="x", pady=(14, 0))
        make_button(buttons, "Закрити", self.on_close, "primary",
                    padx=22).pack(side="right")
        make_button(buttons, "Експорт у CSV", self.export_csv, "secondary",
                    padx=22).pack(side="right", padx=(0, 10))
        if self.view_model.can_delete():
            make_button(buttons, "Видалити запис", self.delete_selected, "danger",
                        padx=22).pack(side="left")

        # ---------- деталі вибраного запису та статистика ----------
        bottom_panels = tk.Frame(self.body, bg=COLORS["window"])
        bottom_panels.pack(side="bottom", fill="x", pady=(12, 0))

        self.details = make_info_block(bottom_panels,
                                       textvariable=self.view_model.details_var,
                                       kind="mono_small", bg=COLORS["stripe"],
                                       wraplength=540)
        self.details.pack(side="left", fill="both", expand=True)

        self.stats = make_info_block(bottom_panels,
                                     textvariable=self.view_model.stats_var,
                                     kind="mono_small", bg=COLORS["accent_soft"],
                                     wraplength=360)
        self.stats.pack(side="left", fill="both", padx=(12, 0))

        # ---------- панель фільтрів ----------
        filters = tk.Frame(self.body, bg=COLORS["card"], highlightthickness=1,
                           highlightbackground=COLORS["border"])
        filters.pack(side="top", fill="x", pady=(0, 12))
        row = tk.Frame(filters, bg=COLORS["card"])
        row.pack(fill="x", padx=16, pady=12)

        period_box_field = tk.Frame(row, bg=COLORS["card"])
        period_box_field.pack(side="left")
        make_caption(period_box_field, "Період").pack(anchor="w")
        period_box = ttk.Combobox(period_box_field,
                                  textvariable=self.view_model.period_var,
                                  values=list(self.view_model.PERIOD_PRESETS),
                                  state="readonly", width=18,
                                  style="App.TCombobox")
        period_box.pack(anchor="w", pady=(4, 0))
        period_box.bind("<<ComboboxSelected>>", lambda _e: self.reload())

        station_field = tk.Frame(row, bg=COLORS["card"])
        station_field.pack(side="left", padx=(18, 0))
        make_caption(station_field, "Станція").pack(anchor="w")
        self.station_box = ttk.Combobox(station_field,
                                        textvariable=self.view_model.station_var,
                                        values=self.view_model.station_options,
                                        state="readonly", width=26,
                                        style="App.TCombobox")
        self.station_box.pack(anchor="w", pady=(4, 0))
        self.station_box.bind("<<ComboboxSelected>>", lambda _e: self.reload())

        make_checkbutton(row, "Лише мої вимірювання",
                         self.view_model.only_mine_var).pack(
            side="left", padx=(18, 0), pady=(16, 0))

        make_button(row, "Оновити", self.reload, "secondary", padx=20).pack(side="right")

        # ---------- таблиця архіву ----------
        table = make_table(self.body, ARCHIVE_HEADINGS, height=10)
        table.pack(side="top", fill="both", expand=True)
        self.archive_tree = table.tree
        self.archive_tree.bind("<<TreeviewSelect>>", self.on_select)
        bind_sorting(self.archive_tree, ARCHIVE_HEADINGS, self.sort_rows)
        mark_sorted_column(self.archive_tree, ARCHIVE_HEADINGS, *self.sort_state)

    # ------------------------------------------------------------------
    def reload(self):
        """Перечитує архів за нових умов (з відловлюванням помилок)."""
        try:
            self.view_model.load()
            self.station_box.configure(values=self.view_model.station_options)
        except Exception as error:                       # noqa: BLE001
            show_error(self, "Не вдалося оновити архів:\n{0}".format(error))

    def sort_rows(self, key):
        """Сортує архів за стовпцем; повторний клік змінює напрямок."""
        self.sort_state = next_sort_state(self.sort_state, key)
        mark_sorted_column(self.archive_tree, ARCHIVE_HEADINGS, *self.sort_state)
        self.refresh_table()

    def refresh_table(self):
        """Перемальовує таблицю архіву (модель -> форма)."""
        sorter = HISTORY_SORTS.get(self.sort_state[0])
        if sorter is not None:
            self.view_model.rows.sort(key=sorter, reverse=self.sort_state[1])
        rows = []
        for item in self.view_model.rows:
            rows.append((str(item.id), (
                item.moment_text, item.city, item.station_name,
                "{0:+.1f}".format(item.temperature),
                "{0} %".format(item.humidity),
                "{0:.0f}".format(item.pressure),
                "{0} {1:.1f}".format(item.wind_direction, item.wind_speed),
                "{0:.1f}".format(item.precipitation), item.sky,
                item.observer or "—")))
        warning_ids = {str(m.id) for m in self.view_model.rows if m.has_warning}
        fill_table(self.archive_tree, rows,
                   tag_for=lambda iid, values: ["warning"] if iid in warning_ids else [])

        selected = self.view_model.selected
        if selected is not None and self.archive_tree.exists(str(selected.id)):
            self.archive_tree.selection_set(str(selected.id))

    def on_select(self, _event=None):
        """Показує деталі вибраного запису архіву."""
        try:
            selection = self.archive_tree.selection()
            if not selection:
                return
            row_id = int(selection[0])
            item = next((m for m in self.view_model.rows if m.id == row_id), None)
            self.view_model.select(item)
        except Exception as error:                       # noqa: BLE001
            show_error(self, "Не вдалося показати деталі вимірювання:\n{0}".format(error))

    # ------------------------------------------------------------------
    def delete_selected(self):
        """Видаляє вибраний запис архіву (модерація даних метеорологом/адміністратором)."""
        try:
            item = self.view_model.selected
            if item is None:
                show_info(self, "Оберіть запис архіву для видалення.", "Увага")
                return
            if not messagebox.askyesno(
                    "Видалення вимірювання",
                    "Видалити вимірювання {0} — {1}?\n"
                    "Дію не можна скасувати.".format(item.moment_text,
                                                     item.station_name),
                    parent=self):
                return
            if self.view_model.delete_selected():
                self.station_box.configure(values=self.view_model.station_options)
        except Exception as error:                       # noqa: BLE001
            show_error(self, "Не вдалося видалити вимірювання:\n{0}".format(error))

    # ------------------------------------------------------------------
    def export_csv(self):
        """Зберігає поточну вибірку у файл CSV (звіт)."""
        try:
            if not self.view_model.rows:
                show_info(self, "Немає даних для експорту. Змініть умови пошуку.",
                          "Увага")
                return

            default_name = "istoriia_pohody_{0}.csv".format(
                datetime.now().strftime("%Y-%m-%d_%H%M"))
            path = filedialog.asksaveasfilename(
                parent=self, title="Зберегти звіт у CSV",
                defaultextension=".csv", initialfile=default_name,
                filetypes=[("Файл CSV", "*.csv"), ("Усі файли", "*.*")])
            if not path:
                return

            count = self.view_model.export(path)
            if count:
                show_info(self, "Звіт збережено.\nФайл: {0}\nРядків: {1}".format(
                    path, count), "Експорт звіту")
        except Exception as error:                       # noqa: BLE001
            show_error(self, "Не вдалося експортувати звіт:\n{0}".format(error))
