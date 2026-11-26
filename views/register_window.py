# -*- coding: utf-8 -*-
"""Діалогове вікно реєстрації нового користувача."""
import tkinter as tk

from styles import COLORS, make_button, make_caption, make_divider, make_entry
from viewmodels import RegisterViewModel
from views.base import AppDialog, show_error, show_info


class RegisterWindow(AppDialog):
    """Модальний діалог створення облікового запису спостерігача погоди."""

    def __init__(self, parent, service):
        super().__init__(parent, "Реєстрація", 600, 600,
                         subtitle="створення облікового запису спостерігача")
        self.service = service
        self.registered_login = None
        self.view_model = RegisterViewModel(self, service)
        self._build_form()

    # ------------------------------------------------------------------
    def _build_form(self):
        form = tk.Frame(self.body, bg=COLORS["card"], highlightthickness=1,
                        highlightbackground=COLORS["border"])
        form.pack(fill="both", expand=True)
        inner = tk.Frame(form, bg=COLORS["card"])
        inner.pack(fill="both", expand=True, padx=26, pady=24)

        accent = tk.Frame(form, bg=COLORS["primary"], height=4)
        accent.pack(side="top", fill="x")
        accent.pack_propagate(False)

        make_caption(inner, "Прізвище та ім'я").pack(anchor="w")
        make_entry(inner, textvariable=self.view_model.full_name_var).pack(
            fill="x", ipady=6, pady=(5, 14))

        two_columns = tk.Frame(inner, bg=COLORS["card"])
        two_columns.pack(fill="x")

        left = tk.Frame(two_columns, bg=COLORS["card"])
        left.pack(side="left", fill="x", expand=True)
        make_caption(left, "Електронна пошта").pack(anchor="w")
        make_entry(left, textvariable=self.view_model.email_var).pack(
            fill="x", ipady=6, pady=(5, 0))

        right = tk.Frame(two_columns, bg=COLORS["card"])
        right.pack(side="left", fill="x", expand=True, padx=(14, 0))
        make_caption(right, "Номер телефону").pack(anchor="w")
        make_entry(right, textvariable=self.view_model.phone_var).pack(
            fill="x", ipady=6, pady=(5, 0))

        make_caption(inner, "Логін").pack(anchor="w", pady=(14, 0))
        make_entry(inner, textvariable=self.view_model.login_var).pack(
            fill="x", ipady=6, pady=(5, 14))

        passwords = tk.Frame(inner, bg=COLORS["card"])
        passwords.pack(fill="x")

        first = tk.Frame(passwords, bg=COLORS["card"])
        first.pack(side="left", fill="x", expand=True)
        make_caption(first, "Пароль").pack(anchor="w")
        make_entry(first, textvariable=self.view_model.password_var, show="•").pack(
            fill="x", ipady=6, pady=(5, 0))

        second = tk.Frame(passwords, bg=COLORS["card"])
        second.pack(side="left", fill="x", expand=True, padx=(14, 0))
        make_caption(second, "Підтвердження пароля").pack(anchor="w")
        make_entry(second, textvariable=self.view_model.confirm_var, show="•").pack(
            fill="x", ipady=6, pady=(5, 0))

        error_label = tk.Label(inner, text="", font=("Avenir Next", 12),
                               bg=COLORS["card"], fg=COLORS["danger"],
                               justify="left", anchor="w", wraplength=500)
        error_label.configure(textvariable=self.view_model.error_var)
        error_label.pack(anchor="w", pady=(12, 0))

        make_divider(inner).pack(fill="x", pady=(20, 0))
        buttons = tk.Frame(inner, bg=COLORS["card"])
        buttons.pack(fill="x", pady=(16, 0))
        make_button(buttons, "Зареєструватися", self.register, "primary",
                    padx=22).pack(side="right")
        make_button(buttons, "Скасувати", self.on_close, "secondary",
                    padx=22).pack(side="right", padx=(0, 10))

    # ------------------------------------------------------------------
    def register(self):
        """Обробник кнопки «Зареєструватися»."""
        try:
            user = self.view_model.register()
            if user is None:
                return

            self.registered_login = user.login
            show_info(self, "Обліковий запис створено.\nЛогін: {0}".format(user.login),
                      "Реєстрація")
            self.destroy()
        except Exception as error:                       # noqa: BLE001
            show_error(self, "Помилка реєстрації:\n{0}".format(error))
