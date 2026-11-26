# -*- coding: utf-8 -*-
"""
styles.py — УСІ стилі та кольори інтерфейсу в окремому файлі.

Вимога методички: «Стилі та колір кнопок, а також інших елементів форми
повинні бути збережені в окремому файлі». Кольори, шрифти та фабрики
елементів (кнопки, поля вводу, панелі, таблиці, заголовки) зібрані в цьому
модулі, тому оформлення програми змінюється в одному місці (аналог ресурсного
словника AppStyles.xaml у WPF).

Оформлення цього варіанта — «метеорологічний пост»: темна навігаційна панель,
бірюзовий акцент дій, бурштин для позначок і небезпечних явищ, числові значення
моноширинним шрифтом (як у журналі спостережень).

Особливість macOS: стандартний tk.Button малюється системним стилем і
ігнорує заданий колір тла, через що написи стають нечитабельними. Тому
кнопки реалізовано власним віджетом FlatButton на базі tk.Frame/tk.Label —
це дає однаковий вигляд на macOS, Windows і Linux.
"""
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

# --------------------------------------------------------------------------
# КОЛЬОРИ
# --------------------------------------------------------------------------
COLORS = {
    # темна навігація та заголовки діалогів
    "nav": "#16283A",
    "nav_deep": "#0E1B28",
    "nav_raised": "#22394F",
    "nav_text": "#E8EFF6",
    "nav_muted": "#93A9BE",
    # акценти
    "primary": "#0F8A8A",
    "primary_dark": "#0B6C6C",
    "primary_press": "#085252",
    "tint": "#DEF0F0",
    "accent": "#D99A2B",
    "accent_dark": "#B47C1C",
    "accent_soft": "#FBF0DA",
    "danger": "#C0453B",
    "danger_hover": "#A5382F",
    "danger_soft": "#FBE7E5",
    # світла частина інтерфейсу
    "window": "#EDEFF1",
    "card": "#FFFFFF",
    "text": "#1A2733",
    "muted": "#5F7183",
    "border": "#D5DAE0",
    "header_bg": "#E3E7EB",
    "selected": "#C9E7E7",
    "stripe": "#F6F8F9",
    "white": "#FFFFFF",
}

# --------------------------------------------------------------------------
# ШРИФТИ
# --------------------------------------------------------------------------
_UI_FAMILIES = ("Avenir Next", "Avenir", "Segoe UI", "Helvetica Neue", "Helvetica")
_MONO_FAMILIES = ("Menlo", "Consolas", "DejaVu Sans Mono", "Courier New")

FONTS = {}


def _pick_family(root, candidates):
    """Обирає перший доступний шрифт із переліку."""
    try:
        available = set(tkfont.families(root))
        for family in candidates:
            if family in available:
                return family
    except Exception:                                    # noqa: BLE001
        pass
    return "TkDefaultFont"


def init_fonts(root):
    """Ініціалізує словник шрифтів (викликається після створення вікна)."""
    ui = _pick_family(root, _UI_FAMILIES)
    mono = _pick_family(root, _MONO_FAMILIES)
    FONTS.update({
        "body": (ui, 13),
        "small": (ui, 12),
        "label": (ui, 12),
        "value": (ui, 13),
        "bold": (ui, 13, "bold"),
        "button": (ui, 12, "bold"),
        "title": (ui, 21, "bold"),
        "hero": (ui, 26, "bold"),
        "subtitle": (ui, 14),
        "card_title": (ui, 15, "bold"),
        "link": (ui, 12, "underline"),
        # службові підписи нового оформлення
        "section": (ui, 11, "bold"),        # ЗАГОЛОВКИ РОЗДІЛІВ великими літерами
        "caption": (ui, 10, "bold"),        # підпис поля вводу
        "brand": (ui, 15, "bold"),          # назва програми в навігації
        "nav": (ui, 12),
        # моноширинні шрифти для числових даних
        "mono": (mono, 12),
        "mono_bold": (mono, 12, "bold"),
        "mono_big": (mono, 24, "bold"),
        "mono_small": (mono, 11),
    })
    return ui


# --------------------------------------------------------------------------
# НАЛАШТУВАННЯ ttk-СТИЛІВ (таблиці, випадаючі списки)
# --------------------------------------------------------------------------
def configure_styles(root):
    """Налаштовує стилі ttk-віджетів (Treeview, Combobox, Scrollbar)."""
    style = ttk.Style(root)
    try:
        style.theme_use("clam")          # тема, яка поважає задані кольори
    except tk.TclError:
        pass

    style.configure(
        "App.Treeview",
        background=COLORS["card"],
        fieldbackground=COLORS["card"],
        foreground=COLORS["text"],
        rowheight=28,
        borderwidth=0,
        font=FONTS["mono"],
    )
    style.configure(
        "App.Treeview.Heading",
        background=COLORS["header_bg"],
        foreground=COLORS["muted"],
        font=FONTS["section"],
        relief="flat",
        padding=(6, 6),
    )
    style.map("App.Treeview",
              background=[("selected", COLORS["selected"])],
              foreground=[("selected", COLORS["text"])])
    style.map("App.Treeview.Heading",
              background=[("active", COLORS["tint"])],
              foreground=[("active", COLORS["primary_dark"])])

    # список метеостанцій: світлі рядки, але вищий рядок і звичайний шрифт
    style.configure(
        "Rail.Treeview",
        background=COLORS["card"],
        fieldbackground=COLORS["card"],
        foreground=COLORS["text"],
        rowheight=34,
        borderwidth=0,
        font=FONTS["body"],
    )
    style.configure("Rail.Treeview.Heading",
                    background=COLORS["card"],
                    foreground=COLORS["muted"],
                    font=FONTS["section"], relief="flat")
    style.map("Rail.Treeview",
              background=[("selected", COLORS["nav"])],
              foreground=[("selected", COLORS["nav_text"])])

    style.configure("App.TCombobox",
                    fieldbackground=COLORS["card"],
                    background=COLORS["card"],
                    foreground=COLORS["text"],
                    arrowcolor=COLORS["primary"],
                    bordercolor=COLORS["border"],
                    lightcolor=COLORS["card"],
                    darkcolor=COLORS["card"],
                    padding=4,
                    font=FONTS["body"])
    style.map("App.TCombobox",
              fieldbackground=[("readonly", COLORS["card"])],
              foreground=[("readonly", COLORS["text"])])

    style.configure("App.Vertical.TScrollbar",
                    background=COLORS["border"],
                    troughcolor=COLORS["window"],
                    borderwidth=0,
                    arrowsize=12)


# --------------------------------------------------------------------------
# КНОПКА ВЛАСНОГО ВИГЛЯДУ (працює однаково на macOS і Windows)
# --------------------------------------------------------------------------
_BUTTON_STYLES = {
    "primary": {
        "bg": COLORS["primary"], "fg": COLORS["white"],
        "hover": COLORS["primary_dark"], "press": COLORS["primary_press"],
        "border": None, "bold": True, "disabled": "#B9C6CF",
    },
    "secondary": {
        "bg": COLORS["card"], "fg": COLORS["text"],
        "hover": COLORS["tint"], "press": COLORS["selected"],
        "border": COLORS["border"], "bold": False, "disabled": COLORS["muted"],
    },
    "accent": {
        "bg": COLORS["accent"], "fg": COLORS["nav_deep"],
        "hover": COLORS["accent_dark"], "press": COLORS["accent_dark"],
        "border": None, "bold": True, "disabled": "#D9CDB4",
    },
    "danger": {
        "bg": COLORS["danger"], "fg": COLORS["white"],
        "hover": COLORS["danger_hover"], "press": COLORS["danger_hover"],
        "border": None, "bold": True, "disabled": "#D8B4B0",
    },
    "nav": {
        "bg": COLORS["nav_raised"], "fg": COLORS["nav_text"],
        "hover": COLORS["primary"], "press": COLORS["primary_dark"],
        "border": None, "bold": False, "disabled": COLORS["nav_muted"],
    },
    "nav_ghost": {
        "bg": None, "fg": COLORS["nav_text"],
        "hover": COLORS["nav_raised"], "press": COLORS["nav_raised"],
        "border": None, "bold": False, "disabled": COLORS["nav_muted"],
    },
    "link": {
        "bg": None, "fg": COLORS["primary"],
        "hover": COLORS["primary_dark"], "press": COLORS["primary_press"],
        "border": None, "bold": False, "disabled": COLORS["muted"],
    },
}


class FlatButton(tk.Frame):
    """
    Плоска кнопка із заданим кольором (аналог стилів кнопок у AppStyles.xaml).
    Підсвічується під час наведення та натискання.
    """

    def __init__(self, parent, text, command=None, kind="primary",
                 padx=18, pady=9, width=None):
        palette = _BUTTON_STYLES.get(kind, _BUTTON_STYLES["primary"])
        parent_bg = parent.cget("bg") if "bg" in parent.keys() else COLORS["card"]
        background = palette["bg"] or parent_bg

        super().__init__(parent, bg=background,
                         highlightthickness=1 if palette["border"] else 0,
                         highlightbackground=palette["border"] or background,
                         highlightcolor=palette["border"] or background,
                         cursor="hand2")
        if width:
            # фіксований розмір: інакше кнопка «схлопується» у лінію
            self.configure(width=width, height=pady * 2 + 18)
            self.pack_propagate(False)
            self.grid_propagate(False)

        font_key = "button" if palette["bold"] else ("link" if kind == "link" else "body")
        self.command = command
        self._palette = palette
        self._enabled = True
        self._normal_bg = background

        self.label = tk.Label(self, text=text, bg=background, fg=palette["fg"],
                              font=FONTS[font_key], padx=padx, pady=pady,
                              cursor="hand2")
        self.label.pack(fill="both", expand=True)

        for widget in (self, self.label):
            widget.bind("<Enter>", self._on_enter)
            widget.bind("<Leave>", self._on_leave)
            widget.bind("<Button-1>", self._on_press)
            widget.bind("<ButtonRelease-1>", self._on_release)

    # ------------------------------------------------------------------
    def _paint(self, color):
        self.configure(bg=color)
        self.label.configure(bg=color)

    def _on_enter(self, _event=None):
        if self._enabled:
            self._paint(self._palette["hover"])

    def _on_leave(self, _event=None):
        if self._enabled:
            self._paint(self._normal_bg)

    def _on_press(self, _event=None):
        if self._enabled:
            self._paint(self._palette["press"])

    def _on_release(self, _event=None):
        if not self._enabled:
            return
        self._on_enter()
        if self.command is not None:
            self.command()

    def set_text(self, text):
        self.label.configure(text=text)

    def set_enabled(self, enabled):
        self._enabled = bool(enabled)
        cursor = "hand2" if enabled else "arrow"
        self.configure(cursor=cursor)
        self.label.configure(cursor=cursor,
                             fg=self._palette["fg"] if enabled
                             else self._palette["disabled"])


def make_button(parent, text, command=None, kind="primary", width=None,
                padx=18, pady=9):
    """Створює кнопку у стилі застосунку (primary/secondary/accent/danger/nav/link)."""
    return FlatButton(parent, text, command, kind, padx=padx, pady=pady, width=width)


# --------------------------------------------------------------------------
# НАВІГАЦІЙНА ПАНЕЛЬ
# --------------------------------------------------------------------------
def make_navbar(parent, brand, note="", height=64):
    """
    Темна панель угорі вікна: назва програми ліворуч, місце для кнопок праворуч.
    Повертає (панель, права_рамка).
    """
    bar = tk.Frame(parent, bg=COLORS["nav"], height=height)
    bar.pack(side="top", fill="x")
    bar.pack_propagate(False)

    left = tk.Frame(bar, bg=COLORS["nav"])
    left.pack(side="left", padx=22)

    mark = tk.Frame(left, bg=COLORS["accent"], width=4, height=30)
    mark.pack(side="left", padx=(0, 12))
    mark.pack_propagate(False)

    texts = tk.Frame(left, bg=COLORS["nav"])
    texts.pack(side="left")
    tk.Label(texts, text=brand.upper(), font=FONTS["brand"], bg=COLORS["nav"],
             fg=COLORS["nav_text"], anchor="w").pack(anchor="w")
    if note:
        tk.Label(texts, text=note, font=FONTS["nav"], bg=COLORS["nav"],
                 fg=COLORS["nav_muted"], anchor="w").pack(anchor="w")

    right = tk.Frame(bar, bg=COLORS["nav"])
    right.pack(side="right", padx=22)
    return bar, right


# --------------------------------------------------------------------------
# ПАНЕЛІ, ЗАГОЛОВКИ РОЗДІЛІВ, ПІДПИСИ
# --------------------------------------------------------------------------
def make_panel(parent, title=None, width=None, padding=14, accent=None):
    """
    Біла панель з акцентною смугою зверху (замість суцільної рамки-картки).
    Повертає панель; її вміст розміщується у `panel.inner`.
    """
    panel = tk.Frame(parent, bg=COLORS["card"], highlightthickness=1,
                     highlightbackground=COLORS["border"])
    if width:
        panel.configure(width=width)
        panel.grid_propagate(False)
        panel.pack_propagate(False)

    bar = tk.Frame(panel, bg=accent or COLORS["primary"], height=3)
    bar.pack(side="top", fill="x")
    bar.pack_propagate(False)

    panel.inner = tk.Frame(panel, bg=COLORS["card"])
    panel.inner.pack(fill="both", expand=True, padx=padding, pady=padding)

    if title:
        make_section_title(panel.inner, title).pack(anchor="w", pady=(0, 12))
    return panel


def make_section_title(parent, text):
    """Заголовок розділу: великі літери підкреслені тонкою акцентною лінією."""
    box = tk.Frame(parent, bg=parent["bg"])
    tk.Label(box, text=text.upper(), font=FONTS["section"], bg=parent["bg"],
             fg=COLORS["muted"], anchor="w").pack(anchor="w")
    rule = tk.Frame(box, bg=COLORS["accent"], height=2, width=34)
    rule.pack(anchor="w", pady=(4, 0))
    rule.pack_propagate(False)
    return box


def make_caption(parent, text, bg=None):
    """Дрібний підпис поля вводу (великими літерами)."""
    return tk.Label(parent, text=text.upper(), font=FONTS["caption"],
                    bg=bg or parent["bg"], fg=COLORS["muted"], anchor="w")


def make_divider(parent, vertical=False, color=None):
    """Тонкий розділювач (горизонтальний або вертикальний)."""
    line = tk.Frame(parent, bg=color or COLORS["border"])
    line.configure(width=1 if vertical else 0, height=0 if vertical else 1)
    return line


def make_checkbutton(parent, text, variable, bg=None, wraplength=0):
    """Прапорець у стилі застосунку."""
    background = bg or (parent["bg"] if "bg" in parent.keys() else COLORS["card"])
    return tk.Checkbutton(parent, text=text, variable=variable,
                          bg=background, fg=COLORS["text"],
                          activebackground=background,
                          activeforeground=COLORS["text"],
                          selectcolor=COLORS["card"],
                          highlightthickness=0,
                          font=FONTS["small"], anchor="w", justify="left",
                          wraplength=wraplength, padx=0, pady=0,
                          cursor="hand2")


def make_badge(parent, textvariable=None, text=""):
    """Лічильник-бейдж у навігаційній панелі (моноширинний)."""
    badge = tk.Label(parent, textvariable=textvariable, text=text,
                     font=FONTS["mono_bold"], bg=COLORS["nav_raised"],
                     fg=COLORS["nav_text"], padx=10, pady=4)
    return badge


# --------------------------------------------------------------------------
# ПОЛЯ ВВОДУ
# --------------------------------------------------------------------------
def make_entry(parent, textvariable=None, show=None, width=None, mono=False):
    """Поле вводу у стилі застосунку (аналог Style TargetType=TextBox)."""
    entry = tk.Entry(parent, textvariable=textvariable,
                     font=FONTS["mono"] if mono else FONTS["value"],
                     fg=COLORS["text"], bg=COLORS["card"], relief="flat",
                     highlightthickness=1,
                     highlightbackground=COLORS["border"],
                     highlightcolor=COLORS["primary"],
                     insertbackground=COLORS["primary"],
                     disabledbackground=COLORS["stripe"])
    if show:
        entry.configure(show=show)
    if width:
        entry.configure(width=width)
    return entry


def make_field(parent, caption, factory, bg=None):
    """
    Група «підпис + елемент» для горизонтальних стрічок фільтрів.
    `factory` — функція, яка створює віджет усередині переданої рамки.
    """
    background = bg or (parent["bg"] if "bg" in parent.keys() else COLORS["card"])
    box = tk.Frame(parent, bg=background)
    make_caption(box, caption, bg=background).pack(anchor="w")
    widget = factory(box)
    widget.pack(anchor="w", fill="x", pady=(4, 0))
    box.widget = widget
    return box


def make_label(parent, text, kind="body", bg=None, wraplength=0, anchor="w"):
    """Підпис із потрібним шрифтом і кольором."""
    settings = {
        "body": (FONTS["body"], COLORS["text"]),
        "small": (FONTS["small"], COLORS["muted"]),
        "label": (FONTS["label"], COLORS["muted"]),
        "value": (FONTS["value"], COLORS["text"]),
        "bold": (FONTS["bold"], COLORS["text"]),
        "title": (FONTS["title"], COLORS["text"]),
        "subtitle": (FONTS["subtitle"], COLORS["muted"]),
        "card_title": (FONTS["card_title"], COLORS["text"]),
        "section": (FONTS["section"], COLORS["muted"]),
        "caption": (FONTS["caption"], COLORS["muted"]),
        "danger": (FONTS["small"], COLORS["danger"]),
        "hero": (FONTS["hero"], COLORS["nav_text"]),
        "mono": (FONTS["mono"], COLORS["text"]),
        "mono_bold": (FONTS["mono_bold"], COLORS["primary_dark"]),
        "on_dark": (FONTS["body"], COLORS["nav_text"]),
        "on_dark_muted": (FONTS["small"], COLORS["nav_muted"]),
        "brand": (FONTS["brand"], COLORS["nav_text"]),
        # застарілі назви з попередньої палітри (використовуються панелями)
        "panel": (FONTS["body"], COLORS["nav_text"]),
        "panel_small": (FONTS["small"], COLORS["nav_muted"]),
    }
    font, color = settings.get(kind, settings["body"])
    if bg is None:
        bg = parent.cget("bg") if "bg" in parent.keys() else COLORS["card"]
    return tk.Label(parent, text=text, font=font, fg=color, bg=bg,
                    anchor=anchor, justify="left",
                    wraplength=wraplength if wraplength else 0)


def make_info_block(parent, textvariable=None, text="", kind="mono", bg=None,
                    wraplength=0, pady=10, padx=12):
    """Блок тексту на підсвіченому тлі (деталі вимірювання, підсумки)."""
    background = bg or COLORS["stripe"]
    label = tk.Label(parent, text=text, textvariable=textvariable,
                     font=FONTS.get(kind, FONTS["mono"]),
                     bg=background, fg=COLORS["text"], justify="left",
                     anchor="nw", padx=padx, pady=pady,
                     wraplength=wraplength if wraplength else 0)
    return label


# --------------------------------------------------------------------------
# ТАБЛИЦІ
# --------------------------------------------------------------------------
def make_table(parent, headings, height=10, style="App.Treeview", tags=None):
    """
    Таблиця (Treeview) зі смугою прокрутки.
    `headings` — перелік кортежів (ключ, підпис, ширина, вирівнювання).
    Повертає рамку, у якої є атрибут `tree`.
    """
    frame = tk.Frame(parent, bg=COLORS["card"])
    columns = tuple(item[0] for item in headings)
    tree = ttk.Treeview(frame, columns=columns, show="headings", height=height,
                        style=style)
    for key, title, width, anchor in headings:
        tree.heading(key, text=title.upper())
        tree.column(key, width=width, minwidth=width, anchor=anchor, stretch=False)

    tree.tag_configure("stripe", background=COLORS["stripe"])
    tree.tag_configure("warning", foreground=COLORS["danger"],
                       background=COLORS["danger_soft"])
    tree.tag_configure("accent", foreground=COLORS["primary_dark"])
    for name, options in (tags or {}).items():
        tree.tag_configure(name, **options)

    scrollbar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview,
                              style="App.Vertical.TScrollbar")
    tree.configure(yscrollcommand=scrollbar.set)
    tree.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")

    frame.tree = tree
    return frame


def bind_sorting(tree, headings, on_sort):
    """Робить заголовки таблиці кнопками сортування за відповідним стовпцем."""
    for key, _title, *_rest in headings:
        tree.heading(key, command=lambda name=key: on_sort(name))


def next_sort_state(state, key):
    """Новий стан сортування: повторний клік змінює напрямок, новий — зростання."""
    if state is not None and state[0] == key:
        return key, not state[1]
    return key, False


def mark_sorted_column(tree, headings, active, reverse):
    """Показує в заголовку стрілку поточного напрямку сортування."""
    for key, title, *_rest in headings:
        arrow = ""
        if key == active:
            arrow = " ▼" if reverse else " ▲"
        tree.heading(key, text=title.upper() + arrow)


def fill_table(tree, rows, tag_for=None):
    """
    Перемальовує таблицю: `rows` — перелік пар (iid, значення).
    `tag_for(iid, values)` повертає додаткові теги рядка (наприклад, «warning»).
    """
    tree.delete(*tree.get_children())
    for index, (iid, values) in enumerate(rows):
        tags = ["stripe"] if index % 2 else []
        if tag_for is not None:
            tags.extend(tag_for(iid, values) or [])
        tree.insert("", "end", iid=iid, values=values, tags=tuple(tags))
