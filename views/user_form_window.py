# -*- coding: utf-8 -*-
"""Діалоги адміністрування користувачів: картка користувача та зміна пароля."""
import tkinter as tk
from tkinter import ttk

from styles import COLORS, make_button, make_caption, make_divider, make_entry
from viewmodels import UserFormViewModel
from views.base import AppDialog, show_error, show_info


class UserFormWindow(AppDialog):
    """Створення нового облікового запису або редагування наявного."""

    def __init__(self, parent, service, user=None):
        self.form = UserFormViewModel(parent, service, user)
        super().__init__(parent, self.form.title, 640, 700,
                         subtitle="поля прив'язані до моделі User (Data Binding)")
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
                                    anchor="w", justify="left", wraplength=560)
        self.error_label.configure(textvariable=self.form.error_var)
        self.error_label.pack(side="bottom", fill="x", pady=(10, 0))

        make_caption(inner, "Прізвище та ім'я").pack(anchor="w")
        make_entry(inner, textvariable=self.form.full_name_var).pack(
            fill="x", ipady=6, pady=(5, 12))

        columns = tk.Frame(inner, bg=COLORS["card"])
        columns.pack(fill="x")

        left = tk.Frame(columns, bg=COLORS["card"])
        left.pack(side="left", fill="x", expand=True)
        make_caption(left, "Електронна пошта").pack(anchor="w")
        make_entry(left, textvariable=self.form.email_var).pack(
            fill="x", ipady=6, pady=(5, 0))

        right = tk.Frame(columns, bg=COLORS["card"])
        right.pack(side="left", fill="x", expand=True, padx=(14, 0))
        make_caption(right, "Номер телефону").pack(anchor="w")
        make_entry(right, textvariable=self.form.phone_var).pack(
            fill="x", ipady=6, pady=(5, 0))

        columns2 = tk.Frame(inner, bg=COLORS["card"])
        columns2.pack(fill="x", pady=(12, 0))

        login_cell = tk.Frame(columns2, bg=COLORS["card"])
        login_cell.pack(side="left", fill="x", expand=True)
        make_caption(login_cell, "Логін").pack(anchor="w")
        make_entry(login_cell, textvariable=self.form.login_var).pack(
            fill="x", ipady=6, pady=(5, 0))

        role_cell = tk.Frame(columns2, bg=COLORS["card"])
        role_cell.pack(side="left", fill="x", expand=True, padx=(14, 0))
        make_caption(role_cell, "Роль у системі").pack(anchor="w")
        ttk.Combobox(role_cell, textvariable=self.form.role_var,
                     values=self.form.role_options, state="readonly",
                     style="App.TCombobox").pack(fill="x", pady=(5, 0))

        make_divider(inner).pack(fill="x", pady=(18, 0))
        make_caption(inner, "Пароль" if self.form.is_new
                     else "Новий пароль (залиште порожнім, щоб не змінювати)"
                     ).pack(anchor="w", pady=(14, 0))
        make_entry(inner, textvariable=self.form.password_var, show="•").pack(
            fill="x", ipady=6, pady=(5, 10))
        make_caption(inner, "Підтвердження пароля").pack(anchor="w")
        make_entry(inner, textvariable=self.form.confirm_var, show="•").pack(
            fill="x", ipady=6, pady=(5, 0))

        hint = ("Новий обліковий запис отримує роль, обрану вище. "
                "Роль можна змінити в будь-який момент.")
        tk.Label(inner, text=hint, font=("Segoe UI", 10), bg=COLORS["stripe"],
                 fg=COLORS["muted"], anchor="w", justify="left",
                 wraplength=560, padx=10, pady=8).pack(fill="x", pady=(18, 0))

    # ------------------------------------------------------------------
    def save(self):
        """Зберігає користувача через сервер."""
        try:
            saved = self.form.save()
            if saved is None:
                return
            self.saved = saved
            show_info(self, "Дані користувача «{0}» збережено.\nРоль: {1}".format(
                saved.login, saved.role), "Адміністрування")
            self.destroy()
        except Exception as error:                       # noqa: BLE001
            show_error(self, "Не вдалося зберегти користувача:\n{0}".format(error))

    def on_close(self):
        try:
            self.form.unbind()
        except Exception:                                # noqa: BLE001
            pass
        super().on_close()


class PasswordWindow(AppDialog):
    """Призначення нового пароля користувачу."""

    def __init__(self, parent, user):
        super().__init__(parent, "Новий пароль", 520, 380,
                         subtitle="користувач: {0} ({1})".format(
                             user.login, user.role))
        self.user = user
        self.password = None
        self.password_var = tk.StringVar(master=self, value="")
        self.confirm_var = tk.StringVar(master=self, value="")
        self.error_var = tk.StringVar(master=self, value="")
        self._build_form()

    def _build_form(self):
        inner = tk.Frame(self.body, bg=COLORS["card"], highlightthickness=1,
                         highlightbackground=COLORS["border"])
        inner.pack(fill="both", expand=True)
        content = tk.Frame(inner, bg=COLORS["card"])
        content.pack(fill="both", expand=True, padx=24, pady=20)

        buttons = tk.Frame(content, bg=COLORS["card"])
        buttons.pack(side="bottom", fill="x", pady=(14, 0))
        make_button(buttons, "Зберегти", self.save, "primary",
                    padx=20).pack(side="right")
        make_button(buttons, "Скасувати", self.on_close, "secondary",
                    padx=20).pack(side="right", padx=(0, 10))

        error_label = tk.Label(content, text="", font=("Segoe UI", 11),
                               bg=COLORS["card"], fg=COLORS["danger"],
                               anchor="w", wraplength=440)
        error_label.configure(textvariable=self.error_var)
        error_label.pack(side="bottom", fill="x", pady=(8, 0))

        make_caption(content, "Новий пароль").pack(anchor="w")
        make_entry(content, textvariable=self.password_var, show="•").pack(
            fill="x", ipady=6, pady=(5, 12))
        make_caption(content, "Підтвердження пароля").pack(anchor="w")
        make_entry(content, textvariable=self.confirm_var, show="•").pack(
            fill="x", ipady=6, pady=(5, 0))

    def save(self):
        try:
            password = self.password_var.get()
            if len(password) < 6:
                raise ValueError("Пароль має містити не менше 6 символів.")
            if password != self.confirm_var.get():
                raise ValueError("Пароль та підтвердження не збігаються.")
            self.password = password
            self.destroy()
        except ValueError as error:
            self.error_var.set(str(error))
