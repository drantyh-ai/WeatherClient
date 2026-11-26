# -*- coding: utf-8 -*-
"""Базові класи вікон: екран головного вікна та модальний діалог."""
import tkinter as tk

from styles import COLORS, make_button, make_divider, make_label


class Screen:
    """
    Екран, який будується всередині головного вікна застосунку.
    Використовується для перемикання між вікном входу та головним вікном.
    """

    def __init__(self, root, app):
        self.root = root
        self.app = app
        self.frame = tk.Frame(root, bg=COLORS["window"])
        self.frame.pack(fill="both", expand=True)
        self.build()

    def build(self):
        """Перевизначається у нащадках."""

    def destroy(self):
        for child in list(self.frame.winfo_children()):
            child.destroy()
        self.frame.destroy()


class AppDialog(tk.Toplevel):
    """
    Модальне діалогове вікно застосунку (аналог ShowDialog() у WPF).
    Зверху — темна смуга з назвою діалогу, унизу — ряд кнопок дій.
    """

    STRIP_HEIGHT = 58

    def __init__(self, parent, title, width, height, subtitle=""):
        super().__init__(parent)
        self.parent = parent
        self.title(title)
        self.configure(bg=COLORS["window"])
        self.resizable(False, False)
        self.geometry("{0}x{1}".format(width, height))
        self._center(parent, width, height)

        self.transient(parent)          # вікно належить батьківському
        self.protocol("WM_DELETE_WINDOW", self.on_close)

        self._build_strip(title, subtitle)

        self.body = tk.Frame(self, bg=COLORS["window"])
        self.body.pack(fill="both", expand=True, padx=18, pady=16)

    # ------------------------------------------------------------------
    def _build_strip(self, title, subtitle):
        """Темна смуга-заголовок діалогу з акцентною лінією під нею."""
        strip = tk.Frame(self, bg=COLORS["nav"], height=self.STRIP_HEIGHT)
        strip.pack(side="top", fill="x")
        strip.pack_propagate(False)

        texts = tk.Frame(strip, bg=COLORS["nav"])
        texts.pack(side="left", padx=18)
        make_label(texts, title.upper(), "brand", bg=COLORS["nav"]).pack(anchor="w")
        if subtitle:
            make_label(texts, subtitle, "on_dark_muted",
                       bg=COLORS["nav"]).pack(anchor="w")

        accent = tk.Frame(self, bg=COLORS["accent"], height=3)
        accent.pack(side="top", fill="x")
        accent.pack_propagate(False)

    def _center(self, parent, width, height):
        """Розміщує діалог по центру батьківського вікна."""
        try:
            parent.update_idletasks()
            x = parent.winfo_rootx() + max(0, (parent.winfo_width() - width) // 2)
            y = parent.winfo_rooty() + max(0, (parent.winfo_height() - height) // 3)
            self.geometry("+{0}+{1}".format(x, y))
        except Exception:                                # noqa: BLE001
            pass

    def show(self):
        """Показує діалог модально та чекає його закриття."""
        try:
            self.grab_set()
        except tk.TclError:
            pass
        self.wait_window(self)

    def on_close(self):
        self.destroy()


def make_dialog_buttons(parent, on_cancel, on_confirm,
                        cancel_text="Скасувати", confirm_text="Підтвердити"):
    """Ряд кнопок дій унизу діалогу (відокремлений лінією)."""
    make_divider(parent).pack(fill="x", pady=(16, 0))
    row = tk.Frame(parent, bg=parent["bg"])
    row.pack(fill="x", pady=(14, 0))
    make_button(row, confirm_text, on_confirm, "primary", padx=22).pack(side="right")
    make_button(row, cancel_text, on_cancel, "secondary", padx=22).pack(
        side="right", padx=(0, 10))
    return row


def show_error(parent, message, title="Помилка"):
    """Показ повідомлення про помилку (у WPF — MessageBox)."""
    from tkinter import messagebox
    messagebox.showerror(title, message, parent=parent)


def show_info(parent, message, title="Повідомлення"):
    """Показ інформаційного повідомлення (у WPF — MessageBox)."""
    from tkinter import messagebox
    messagebox.showinfo(title, message, parent=parent)
