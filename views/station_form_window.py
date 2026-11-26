# -*- coding: utf-8 -*-
"""Діалог створення та редагування метеостанції (панель адміністрування)."""
import tkinter as tk

from styles import (COLORS, make_button, make_caption, make_checkbutton,
                    make_divider, make_entry, make_label)
from viewmodels import StationFormViewModel
from views.base import AppDialog, show_error, show_info


class StationFormWindow(AppDialog):
    """Картка метеостанції з двосторонньою прив'язкою полів до моделі."""

    def __init__(self, parent, service, station=None):
        self.form = StationFormViewModel(parent, service, station)
        super().__init__(parent, self.form.title, 700, 640,
                         subtitle="поля прив'язані до моделі Station")
        self.saved = None
        self._build_form()

    # ------------------------------------------------------------------
    def _build_form(self):
        form = tk.Frame(self.body, bg=COLORS["card"], highlightthickness=1,
                        highlightbackground=COLORS["border"])
        form.pack(fill="both", expand=True)

        accent = tk.Frame(form, bg=COLORS["primary"], height=4)
        accent.pack(side="top", fill="x")
        accent.pack_propagate(False)

        inner = tk.Frame(form, bg=COLORS["card"])
        inner.pack(fill="both", expand=True, padx=26, pady=22)

        buttons = tk.Frame(inner, bg=COLORS["card"])
        buttons.pack(side="bottom", fill="x", pady=(14, 0))
        make_divider(inner).pack(side="bottom", fill="x")
        make_button(buttons, "Зберегти", self.save, "primary",
                    padx=22).pack(side="right")
        make_button(buttons, "Скасувати", self.on_close, "secondary",
                    padx=22).pack(side="right", padx=(0, 10))

        self.error_label = tk.Label(inner, text="", font=("Segoe UI", 11),
                                    bg=COLORS["card"], fg=COLORS["danger"],
                                    anchor="w", justify="left", wraplength=620)
        self.error_label.configure(textvariable=self.form.error_var)
        self.error_label.pack(side="bottom", fill="x", pady=(10, 0))

        columns = tk.Frame(inner, bg=COLORS["card"])
        columns.pack(fill="x")

        code_cell = tk.Frame(columns, bg=COLORS["card"])
        code_cell.pack(side="left", fill="x", expand=True)
        make_caption(code_cell, "Код станції").pack(anchor="w")
        make_entry(code_cell, textvariable=self.form.code_var,
                   mono=True).pack(fill="x", ipady=6, pady=(5, 0))

        name_cell = tk.Frame(columns, bg=COLORS["card"])
        name_cell.pack(side="left", fill="x", expand=True, padx=(14, 0))
        make_caption(name_cell, "Назва станції").pack(anchor="w")
        make_entry(name_cell, textvariable=self.form.name_var).pack(
            fill="x", ipady=6, pady=(5, 0))

        columns2 = tk.Frame(inner, bg=COLORS["card"])
        columns2.pack(fill="x", pady=(12, 0))

        city_cell = tk.Frame(columns2, bg=COLORS["card"])
        city_cell.pack(side="left", fill="x", expand=True)
        make_caption(city_cell, "Місто").pack(anchor="w")
        make_entry(city_cell, textvariable=self.form.city_var).pack(
            fill="x", ipady=6, pady=(5, 0))

        region_cell = tk.Frame(columns2, bg=COLORS["card"])
        region_cell.pack(side="left", fill="x", expand=True, padx=(14, 0))
        make_caption(region_cell, "Область").pack(anchor="w")
        make_entry(region_cell, textvariable=self.form.region_var).pack(
            fill="x", ipady=6, pady=(5, 0))

        columns3 = tk.Frame(inner, bg=COLORS["card"])
        columns3.pack(fill="x", pady=(12, 0))
        self._cell(columns3, "Широта, °", self.form.latitude_var, first=True)
        self._cell(columns3, "Довгота, °", self.form.longitude_var)
        self._cell(columns3, "Висота, м", self.form.altitude_var)

        state_row = tk.Frame(inner, bg=COLORS["card"])
        state_row.pack(fill="x", pady=(20, 0))
        make_checkbutton(state_row, "Станція працює (приймає вимірювання)",
                         self.form.active_var).pack(anchor="w")

        make_label(inner,
                   "Код станції має бути унікальним. Вимірювання приймаються "
                   "лише від працюючих станцій.",
                   "small", wraplength=620).pack(anchor="w", pady=(16, 0))

    def _cell(self, parent, caption, variable, first=False):
        cell = tk.Frame(parent, bg=COLORS["card"])
        cell.pack(side="left", fill="x", expand=True,
                  padx=(0, 0) if first else (14, 0))
        make_caption(cell, caption).pack(anchor="w")
        make_entry(cell, textvariable=variable, mono=True).pack(
            fill="x", ipady=6, pady=(5, 0))

    # ------------------------------------------------------------------
    def save(self):
        """Зберігає метеостанцію через сервер."""
        try:
            saved = self.form.save()
            if saved is None:
                return
            self.saved = saved
            show_info(self, "Метеостанцію «{0}» збережено.\nМісто: {1}".format(
                saved.name, saved.city), "Адміністрування")
            self.destroy()
        except Exception as error:                       # noqa: BLE001
            show_error(self, "Не вдалося зберегти метеостанцію:\n{0}".format(error))

    def on_close(self):
        try:
            self.form.unbind()
        except Exception:                                # noqa: BLE001
            pass
        super().on_close()
