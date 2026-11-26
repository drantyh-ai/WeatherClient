# -*- coding: utf-8 -*-
"""
binding.py — механізм прив'язки даних (Data Binding) для Tkinter.

Клас ModelBinding з'єднує змінну віджета (tk.StringVar, tk.BooleanVar тощо)
зі властивістю об'єкта моделі у двох напрямках:
  * користувач змінює значення у формі  -> оновлюється властивість моделі;
  * програма змінює властивість моделі   -> оновлюється елемент форми.
Це прямий аналог прив'язок {Binding ...} у XAML/WPF.
"""


class ModelBinding:
    """Двостороння прив'язка «змінна віджета <-> властивість об'єкта»."""

    def __init__(self, variable, target, attribute, on_change=None, push=True):
        self.variable = variable
        self.target = target
        self.attribute = attribute
        self.on_change = on_change
        self._trace = variable.trace_add("write", self._variable_changed)
        if push:
            self.push()

    def _variable_changed(self, *_args):
        """Форма -> модель."""
        try:
            value = self.variable.get()
            current = getattr(self.target, self.attribute)
            if isinstance(current, bool):
                value = bool(value)
            elif isinstance(current, int) and not isinstance(current, bool):
                value = int(value)
            elif isinstance(current, float):
                value = float(value)
            setattr(self.target, self.attribute, value)
        except Exception:                                # noqa: BLE001
            # некоректне значення у полі не повинно «ламати» форму
            pass

        if self.on_change is not None:
            self.on_change(self.variable.get())

    def push(self):
        """Модель -> форма."""
        try:
            self.variable.set(getattr(self.target, self.attribute))
        except Exception:                                # noqa: BLE001
            self.variable.set("")

    def unbind(self):
        try:
            self.variable.trace_remove("write", self._trace)
        except Exception:                                # noqa: BLE001
            pass


class Formatter:
    """Допоміжні перетворення значень для показу на формі."""

    @staticmethod
    def temperature(value):
        return "{0:+.1f} °C".format(float(value))

    @staticmethod
    def humidity(value):
        return "{0:.0f} %".format(float(value))

    @staticmethod
    def pressure(value):
        return "{0:.0f} гПа".format(float(value))

    @staticmethod
    def wind(value):
        return "{0:.1f} м/с".format(float(value))

    @staticmethod
    def precipitation(value):
        return "{0:.1f} мм".format(float(value))
