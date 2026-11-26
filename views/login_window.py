# -*- coding: utf-8 -*-
"""Вікно входу в систему (стартовий екран програми)."""
import tkinter as tk

from styles import (COLORS, FONTS, make_button, make_caption, make_divider,
                    make_entry, make_label)
from viewmodels import LoginViewModel
from views.base import Screen, show_error

CARD_WIDTH = 430


def make_info_hint(parent, text):
    """Підказка моноширинним шрифтом на світлому тлі (демонстраційні дані)."""
    return tk.Label(parent, text=text, font=FONTS["mono_small"],
                    bg=COLORS["stripe"], fg=COLORS["muted"],
                    anchor="center", padx=10, pady=8)


class LoginWindow(Screen):
    """Екран входу: центрована форма на темному тлі метеопоста."""

    def build(self):
        self.frame.configure(bg=COLORS["nav"])
        self.view_model = LoginViewModel(self.root, self.app.service)

        self._build_bottom_line()
        self._build_brand_row()
        self._build_card()

    # ------------------------------------------------------------------
    def _build_bottom_line(self):
        """Нижня темна смуга з відомостями про роботу (резервує місце внизу)."""
        line = tk.Frame(self.frame, bg=COLORS["nav_deep"], height=46)
        line.pack(side="bottom", fill="x")
        line.pack_propagate(False)

        make_label(line, "Лабораторна робота № 2  ·  Варіант 17", "on_dark_muted",
                   bg=COLORS["nav_deep"]).pack(side="left", padx=30)
        tk.Label(line, text="Python / Tkinter  +  MySQL", font=FONTS["mono_small"],
                 bg=COLORS["nav_deep"], fg=COLORS["nav_muted"]).pack(
            side="right", padx=30)

    # ------------------------------------------------------------------
    def _build_brand_row(self):
        """Верхній рядок із назвою системи."""
        top = tk.Frame(self.frame, bg=COLORS["nav"])
        top.pack(side="top", fill="x", padx=34, pady=(34, 0))

        mark = tk.Frame(top, bg=COLORS["accent"], width=5, height=34)
        mark.pack(side="left", padx=(0, 14))
        mark.pack_propagate(False)

        texts = tk.Frame(top, bg=COLORS["nav"])
        texts.pack(side="left")
        make_label(texts, "МЕТЕОМОНІТОРИНГ", "brand", bg=COLORS["nav"]).pack(anchor="w")
        make_label(texts, "система ведення історії погоди України",
                   "on_dark_muted", bg=COLORS["nav"]).pack(anchor="w")

    # ------------------------------------------------------------------
    def _build_card(self):
        """Центрована біла картка з формою входу."""
        center = tk.Frame(self.frame, bg=COLORS["nav"])
        center.pack(side="top", fill="both", expand=True, padx=34, pady=20)
        center.columnconfigure(0, minsize=CARD_WIDTH, weight=1)
        center.rowconfigure(0, weight=1)

        card = tk.Frame(center, bg=COLORS["card"])
        card.grid(row=0, column=0, sticky="ns")

        accent = tk.Frame(card, bg=COLORS["primary"], height=4)
        accent.pack(side="top", fill="x")
        accent.pack_propagate(False)

        form = tk.Frame(card, bg=COLORS["card"])
        form.pack(side="top", fill="both", expand=True, padx=32, pady=26)

        make_label(form, "Вхід у систему", "title").pack(anchor="w")
        make_label(form, "Авторизація спостерігача погоди", "subtitle").pack(
            anchor="w", pady=(4, 22))

        make_caption(form, "Логін").pack(anchor="w")
        login_entry = make_entry(form, textvariable=self.view_model.login_var)
        login_entry.pack(fill="x", ipady=7, pady=(5, 16))

        make_caption(form, "Пароль").pack(anchor="w")
        password_entry = make_entry(form, textvariable=self.view_model.password_var,
                                    show="•")
        password_entry.pack(fill="x", ipady=7, pady=(5, 0))

        password_entry.bind("<Return>", lambda _event: self.sign_in())
        login_entry.bind("<Return>", lambda _event: password_entry.focus_set())

        error_label = make_label(form, "", "danger", wraplength=CARD_WIDTH - 70)
        error_label.configure(textvariable=self.view_model.error_var)
        error_label.pack(anchor="w", pady=(12, 0))

        make_button(form, "Увійти", self.sign_in, "primary").pack(
            fill="x", pady=(20, 0), ipady=2)

        make_divider(form).pack(fill="x", pady=20)

        bottom = tk.Frame(form, bg=COLORS["card"])
        bottom.pack(fill="x")
        make_label(bottom, "Ще не зареєстровані?", "small").pack(side="left")
        make_button(bottom, "Створити обліковий запис", self.open_register, "link",
                    padx=6, pady=2).pack(side="left", padx=(4, 0))

        demo = make_info_hint(
            form,
            "демо-доступ:\n"
            "observer / 123456  ·  спостерігач\n"
            "meteor / admin123  ·  метеоролог\n"
            "admin / admin123  ·  адміністратор")
        demo.pack(fill="x", pady=(22, 0))

        login_entry.focus_set()

    # ------------------------------------------------------------------
    def sign_in(self):
        """Обробник кнопки «Увійти» (з відловлюванням помилок)."""
        try:
            user = self.view_model.sign_in()
            if user is None:
                return

            self.app.session.current_user = user
            self.app.show_main()
        except Exception as error:                       # noqa: BLE001
            show_error(self.root, "Не вдалося виконати вхід у систему:\n{0}".format(error))

    def open_register(self):
        """Відкриває модальне діалогове вікно реєстрації."""
        try:
            from views.register_window import RegisterWindow
            dialog = RegisterWindow(self.root, self.app.service)
            dialog.show()
            if dialog.registered_login:
                self.view_model.login_var.set(dialog.registered_login)
                self.view_model.error_var.set("")
        except Exception as error:                       # noqa: BLE001
            show_error(self.root, "Не вдалося відкрити вікно реєстрації:\n{0}".format(error))
