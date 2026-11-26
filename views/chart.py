# -*- coding: utf-8 -*-
"""Графік погоди на tk.Canvas (без зовнішніх бібліотек)."""
import tkinter as tk
from tkinter import font as tkfont

from styles import COLORS, FONTS

PADDING_LEFT = 48
PADDING_RIGHT = 14
PADDING_TOP = 22
PADDING_BOTTOM = 40          # місце під дво рядкові підписи осі X
LABEL_GAP = 16               # мінімальний проміжок між підписами, пікселі
FILL_TINT = "#E7F4F4"


class WeatherChart(tk.Canvas):
    """
    Графік температури за вибіркою: лінія з підсвіченою площею під нею.
    Метод set_series() отримує перелік пар (підпис, значення) і перемальовує
    діаграму; порожній перелік показує підпис «Немає даних».
    """

    def __init__(self, parent, height=190, width=None):
        super().__init__(parent, height=height, bg=COLORS["card"],
                         highlightthickness=0)
        self.chart_height = height
        if width:
            self.configure(width=width)
        self.title = ""
        self.points = []
        self.bind("<Configure>", self._on_resize)

    # ------------------------------------------------------------------
    def set_series(self, points, title=""):
        """Задає дані графіка: перелік пар (підпис, значення)."""
        self.points = list(points or [])
        self.title = title
        self.redraw()

    def _on_resize(self, _event=None):
        self.redraw()

    # ------------------------------------------------------------------
    def redraw(self):
        self.delete("all")
        width = max(self.winfo_width(), 320)
        height = self.chart_height

        if not self.points:
            self.create_text(width // 2, height // 2,
                             text="Немає даних для побудови графіка",
                             font=FONTS["mono"], fill=COLORS["muted"])
            return

        values = [value for _label, value in self.points]
        lowest = min(values)
        highest = max(values)
        if abs(highest - lowest) < 1.0:
            lowest -= 1.0
            highest += 1.0
        span = highest - lowest

        plot_left = PADDING_LEFT
        plot_right = width - PADDING_RIGHT
        plot_top = PADDING_TOP
        plot_bottom = height - PADDING_BOTTOM
        plot_width = max(plot_right - plot_left, 10)
        plot_height = max(plot_bottom - plot_top, 10)

        # горизонтальні лінії сітки та підписи шкали (моноширинні)
        for step in range(5):
            ratio = step / 4.0
            y = plot_bottom - ratio * plot_height
            value = lowest + ratio * span
            self.create_line(plot_left, y, plot_right, y, fill=COLORS["stripe"],
                             width=1)
            self.create_text(plot_left - 10, y, text="{0:+.0f}".format(value),
                             anchor="e", font=FONTS["mono_small"],
                             fill=COLORS["muted"])

        # нульова позначка, якщо діапазон її перетинає
        if lowest < 0 < highest:
            zero_y = plot_bottom - (0 - lowest) / span * plot_height
            self.create_line(plot_left, zero_y, plot_right, zero_y,
                             fill=COLORS["accent"], dash=(5, 3))

        step_x = plot_width / float(max(len(self.points) - 1, 1))
        coordinates = []
        for index, (label, value) in enumerate(self.points):
            x = plot_left + index * step_x
            y = plot_bottom - (value - lowest) / span * plot_height
            coordinates.extend((x, y))

        if len(self.points) > 1:
            # заливка під кривою: той самий контур, замкнений донизу
            self.create_polygon(*(coordinates + [plot_right, plot_bottom,
                                                 plot_left, plot_bottom]),
                                fill=FILL_TINT, outline="", smooth=True)
            self.create_line(*coordinates, fill=COLORS["primary"], width=2,
                             smooth=True)

        # підписи осі X: рівномірно розріджуємо, щоб сусідні не налазили одне на
        # одне — крок вираховуємо з реальної ширини найдовшого підпису
        axis_font = tkfont.Font(font=FONTS["mono_small"])
        labels = [label for label, _value in self.points]

        def widest(text):
            return max(axis_font.measure(line) for line in text.split("\n"))

        max_label_width = max(widest(text) for text in labels)
        slot = max_label_width + LABEL_GAP
        count = max(2, min(len(self.points), int(plot_width // slot)))
        last_index = len(self.points) - 1
        if count >= len(self.points):
            shown = set(range(len(self.points)))
        else:
            shown = {round(i * last_index / (count - 1)) for i in range(count)}

        for index, (label, value) in enumerate(self.points):
            x = plot_left + index * step_x
            y = plot_bottom - (value - lowest) / span * plot_height
            color = COLORS["danger"] if value < 0 else COLORS["primary_dark"]
            self.create_oval(x - 2.5, y - 2.5, x + 2.5, y + 2.5, fill=color,
                             outline=COLORS["card"])
            if index in shown:
                self.create_text(x, plot_bottom + 8, text=label, anchor="n",
                                 justify="center", font=FONTS["mono_small"],
                                 fill=COLORS["muted"])

        self.create_line(plot_left, plot_bottom, plot_right, plot_bottom,
                         fill=COLORS["border"])
        self.create_text(plot_right, 4,
                         text="{0}  ·  від {1:+.1f} до {2:+.1f} °C".format(
                             self.title.upper(), lowest, highest),
                         anchor="ne", font=FONTS["section"], fill=COLORS["muted"])
