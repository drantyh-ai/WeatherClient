# -*- coding: utf-8 -*-
"""Діалогове вікно додавання нового вимірювання погоди."""
import tkinter as tk
from tkinter import ttk

from models import SKY_CONDITIONS, WIND_DIRECTIONS
from styles import (COLORS, make_button, make_caption, make_divider, make_entry,
                    make_label)
from viewmodels import AddMeasurementViewModel
from views.base import AppDialog, show_error, show_info


class AddMeasurementWindow(AppDialog):
    """Модальний діалог «Додати вимірювання» з двосторонньою прив'язкою полів."""

    def __init__(self, parent, service, session, station=None):
        super().__init__(parent, "Нове вимірювання", 720, 640,
                         subtitle="поля прив'язані до моделі Measurement")
        self.service = service
        self.session = session
        self.saved = None
        self.view_model = AddMeasurementViewModel(self, service, session, station)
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
        inner.pack(fill="both", expand=True, padx=24, pady=22)

        make_label(inner,
                   "Змінюється поле — змінюється модель, і навпаки.",
                   "small", wraplength=620).pack(anchor="w", pady=(0, 16))

        # кнопки — першими внизу, щоб форма їх не перекривала
        buttons = tk.Frame(inner, bg=COLORS["card"])
        buttons.pack(side="bottom", fill="x", pady=(16, 0))
        make_divider(inner).pack(side="bottom", fill="x")
        make_button(buttons, "Зберегти", self.save, "primary", padx=22).pack(side="right")
        make_button(buttons, "Скасувати", self.on_close, "secondary",
                    padx=22).pack(side="right", padx=(0, 10))

        self.error_label = make_label(inner, "", "danger", wraplength=620)
        self.error_label.configure(textvariable=self.view_model.error_var)
        self.error_label.pack(side="bottom", fill="x", anchor="w", pady=(10, 0))

        make_caption(inner, "Метеостанція").pack(anchor="w")
        station_box = ttk.Combobox(inner, textvariable=self.view_model.station_var,
                                   values=self.view_model.station_options(),
                                   state="readonly", style="App.TCombobox")
        station_box.pack(fill="x", pady=(5, 14))
        station_box.bind("<<ComboboxSelected>>", self.on_station_selected)

        date_row = tk.Frame(inner, bg=COLORS["card"])
        date_row.pack(fill="x")

        date_cell = tk.Frame(date_row, bg=COLORS["card"])
        date_cell.pack(side="left", fill="x", expand=True)
        make_caption(date_cell, "Дата (ДД.ММ.РРРР)").pack(anchor="w")
        make_entry(date_cell, textvariable=self.view_model.date_var, mono=True).pack(
            fill="x", ipady=6, pady=(5, 0))

        time_cell = tk.Frame(date_row, bg=COLORS["card"], width=140)
        time_cell.pack(side="left", fill="x", padx=(14, 0))
        make_caption(time_cell, "Час (ГГ:ХХ)").pack(anchor="w")
        make_entry(time_cell, textvariable=self.view_model.time_var, mono=True).pack(
            fill="x", ipady=6, pady=(5, 0))

        values_row = tk.Frame(inner, bg=COLORS["card"])
        values_row.pack(fill="x", pady=(14, 0))
        self._value_cell(values_row, "Температура, °C",
                         self.view_model.temperature_var, first=True)
        self._value_cell(values_row, "Вологість, %",
                         self.view_model.humidity_var)
        self._value_cell(values_row, "Тиск, гПа", self.view_model.pressure_var)

        wind_row = tk.Frame(inner, bg=COLORS["card"])
        wind_row.pack(fill="x", pady=(14, 0))
        self._value_cell(wind_row, "Швидкість вітру, м/с",
                         self.view_model.wind_speed_var, first=True)
        self._value_cell(wind_row, "Опади, мм",
                         self.view_model.precipitation_var)

        direction_cell = tk.Frame(wind_row, bg=COLORS["card"])
        direction_cell.pack(side="left", fill="x", expand=True, padx=(14, 0))
        make_caption(direction_cell, "Напрямок вітру").pack(anchor="w")
        ttk.Combobox(direction_cell,
                     textvariable=self.view_model.wind_direction_var,
                     values=list(WIND_DIRECTIONS), state="readonly",
                     style="App.TCombobox").pack(fill="x", pady=(5, 0))

        sky_row = tk.Frame(inner, bg=COLORS["card"])
        sky_row.pack(fill="x", pady=(14, 0))

        sky_cell = tk.Frame(sky_row, bg=COLORS["card"])
        sky_cell.pack(side="left", fill="x", expand=True)
        make_caption(sky_cell, "Стан неба").pack(anchor="w")
        ttk.Combobox(sky_cell, textvariable=self.view_model.sky_var,
                     values=list(SKY_CONDITIONS), state="readonly",
                     style="App.TCombobox").pack(fill="x", pady=(5, 0))

        observer_cell = tk.Frame(sky_row, bg=COLORS["card"])
        observer_cell.pack(side="left", fill="x", expand=True, padx=(14, 0))
        make_caption(observer_cell, "Хто записав").pack(anchor="w")
        make_entry(observer_cell,
                   textvariable=self.view_model.observer_var).pack(
            fill="x", ipady=6, pady=(5, 0))

    def _value_cell(self, parent, caption, variable, first=False):
        """Одна клітинка числового поля форми."""
        cell = tk.Frame(parent, bg=COLORS["card"])
        cell.pack(side="left", fill="x", expand=True,
                  padx=(0, 0) if first else (14, 0))
        make_caption(cell, caption).pack(anchor="w")
        make_entry(cell, textvariable=variable, mono=True).pack(
            fill="x", ipady=6, pady=(5, 0))
        return cell

    # ------------------------------------------------------------------
    def on_station_selected(self, _event=None):
        """Оновлює станцію в моделі після вибору зі списку."""
        try:
            self.view_model.select_station(self.view_model.station_var.get())
        except Exception as error:                       # noqa: BLE001
            show_error(self, "Не вдалося обрати метеостанцію:\n{0}".format(error))

    def save(self):
        """Обробник кнопки «Зберегти»."""
        try:
            saved = self.view_model.save()
            if saved is None:
                return

            self.saved = saved
            show_info(self, "Вимірювання збережено в базі даних.\n{0}, {1}\n"
                            "Температура: {2}".format(
                                saved.station_name, saved.moment_text,
                                saved.temperature_text), "Додавання вимірювання")
            self.destroy()
        except Exception as error:                       # noqa: BLE001
            show_error(self, "Не вдалося зберегти вимірювання:\n{0}".format(error))

    def on_close(self):
        """Закриває діалог і знімає прив'язки полів."""
        try:
            self.view_model.unbind()
        except Exception:                                # noqa: BLE001
            pass
        super().on_close()
