# -*- coding: utf-8 -*-
"""
viewmodels.py — моделі подання вікон клієнтської частини.

Кожна модель подання зберігає змінні Tkinter (StringVar, BooleanVar),
які прив'язані до елементів форми, та містить логіку обробки дій
користувача. Усі дії обгорнуті в try/except і повертають текст помилки у
властивість, яку показує форма.
"""
import tkinter as tk
from datetime import datetime, timedelta

from binding import Formatter, ModelBinding
from models import (ASSIGNABLE_ROLES, ROLE_OBSERVER, Measurement, Station,
                    User)
from services import ALL_REGIONS, ALL_STATIONS, AppError


def parse_date(text):
    """Перетворює рядок «ДД.ММ.РРРР» на дату; порожній рядок — це None."""
    value = (text or "").strip()
    if not value:
        return None
    try:
        return datetime.strptime(value, "%d.%m.%Y").date()
    except ValueError:
        raise AppError("Некоректна дата «{0}». Очікуваний формат: ДД.ММ.РРРР.".format(text))


class LoginViewModel:
    """Модель подання вікна входу в систему."""

    def __init__(self, root, service):
        self.service = service
        self.login_var = tk.StringVar(master=root, value="")
        self.password_var = tk.StringVar(master=root, value="")
        self.error_var = tk.StringVar(master=root, value="")

    def sign_in(self):
        """Виконує вхід; у разі помилки повертає None і текст помилки."""
        try:
            user = self.service.login(self.login_var.get(), self.password_var.get())
            self.error_var.set("")
            return user
        except AppError as error:
            self.error_var.set(str(error))
            return None


class RegisterViewModel:
    """Модель подання діалогового вікна реєстрації."""

    def __init__(self, root, service):
        self.service = service
        self.full_name_var = tk.StringVar(master=root)
        self.email_var = tk.StringVar(master=root)
        self.phone_var = tk.StringVar(master=root)
        self.login_var = tk.StringVar(master=root)
        self.password_var = tk.StringVar(master=root)
        self.confirm_var = tk.StringVar(master=root)
        self.error_var = tk.StringVar(master=root)

    def register(self):
        """Створює обліковий запис; повертає User або None."""
        try:
            if self.password_var.get() != self.confirm_var.get():
                raise AppError("Пароль та підтвердження пароля не збігаються.")

            user = User(
                full_name=self.full_name_var.get().strip(),
                email=self.email_var.get().strip(),
                phone=self.phone_var.get().strip(),
                login=self.login_var.get().strip(),
                password=self.password_var.get(),
            )
            created = self.service.register(user)
            self.error_var.set("")
            return created
        except AppError as error:
            self.error_var.set(str(error))
            return None


class MainViewModel:
    """Модель подання головного вікна: пошук, результати, графік, статистика."""

    MAX_CHART_POINTS = 48

    def __init__(self, root, service, session):
        self.service = service
        self.session = session

        # змінні, прив'язані до елементів форми
        self.search_var = tk.StringVar(master=root, value="")
        self.region_var = tk.StringVar(master=root, value=ALL_REGIONS)
        self.date_from_var = tk.StringVar(
            master=root,
            value=(datetime.now() - timedelta(days=7)).strftime("%d.%m.%Y"))
        self.date_to_var = tk.StringVar(
            master=root, value=datetime.now().strftime("%d.%m.%Y"))
        self.only_warnings_var = tk.BooleanVar(master=root, value=False)
        self.only_favorites_var = tk.BooleanVar(master=root, value=False)
        self.station_filter_var = tk.StringVar(master=root, value=ALL_STATIONS)
        self.status_var = tk.StringVar(master=root, value="")
        self.details_var = tk.StringVar(
            master=root,
            value="Оберіть вимірювання зі списку, щоб переглянути деталі.")
        self.stats_var = tk.StringVar(master=root, value="")
        self.error_var = tk.StringVar(master=root, value="")

        self.measurements = []            # результати пошуку
        self.selected_measurement = None  # вибраний рядок таблиці
        self.stations = []
        self.regions = [ALL_REGIONS]
        self.station_filter_id = None     # станція, обмежена лівою панеллю

        # зворотний виклик, який встановлює вікно (оновлення таблиці й графіка)
        self.on_measurements_changed = None

        self.load_reference_data()

    # ------------------------------------------------------------------
    @property
    def user_caption(self):
        if self.session.current_user is None:
            return "Гість"
        user = self.session.current_user
        return "{0} ({1})".format(user.short_name, user.role)

    # ------------------------------------------------------------------
    def load_reference_data(self):
        """Завантажує довідники областей і станцій."""
        try:
            self.regions = self.service.get_regions()
            self.stations = self.service.get_stations()
            self.session.favorites = self.service.get_favorites(
                self.session.current_user.id
                if self.session.current_user else 0)
            self.error_var.set("")
        except AppError as error:
            self.error_var.set(str(error))
            self.status_var.set("Помилка: {0}".format(error))

    # ------------------------------------------------------------------
    def station_rows(self):
        """
        Дані лівої панелі станцій: для кожної станції — найсвіжіше вимірювання
        та позначка, чи додано її в улюблені.
        """
        try:
            rows = []
            for station in self.stations:
                rows.append((station, self.service.latest_measurement(station.id),
                             self.session.is_favorite(station.id)))
            self.error_var.set("")
            return rows
        except AppError as error:
            self.error_var.set(str(error))
            self.status_var.set("Помилка: {0}".format(error))
            return []

    def select_station(self, station_id):
        """Обмежує архів однією станцією (або знімає обмеження) і шукає знову."""
        self.station_filter_id = station_id or None
        if self.station_filter_id is None:
            self.station_filter_var.set(ALL_STATIONS)
        else:
            station = next((s for s in self.stations
                            if s.id == self.station_filter_id), None)
            self.station_filter_var.set(station.name if station else ALL_STATIONS)
        self.search()

    # ------------------------------------------------------------------
    def search(self):
        """Пошук вимірювань за заданими умовами."""
        try:
            date_from = parse_date(self.date_from_var.get())
            date_to = parse_date(self.date_to_var.get())
            if date_from and date_to and date_from > date_to:
                raise AppError("Початкова дата більша за кінцеву.")

            self.error_var.set("")
            results = self._filtered_measurements(date_from, date_to)
            self.measurements = results
            self.selected_measurement = results[0] if results else None

            if not results:
                self.status_var.set("За заданими умовами вимірювань не знайдено.")
            else:
                self.status_var.set("Знайдено вимірювань: {0} (станцій: {1}).".format(
                    len(results), len({m.station.id for m in results})))

            self.refresh_details()
            self.refresh_statistics(date_from, date_to)
        except AppError as error:
            self.error_var.set(str(error))
            self.status_var.set("Помилка: {0}".format(error))

        if self.on_measurements_changed is not None:
            self.on_measurements_changed()

    def _filtered_measurements(self, date_from, date_to):
        """Виконує пошук у базі та за потреби залишає лише улюблені станції."""
        region = self.region_var.get()
        query = self.search_var.get()
        results = self.service.search_measurements(
            query=query, station_id=self.station_filter_id,
            date_from=date_from, date_to=date_to,
            only_warnings=self.only_warnings_var.get())

        if region and region != ALL_REGIONS:
            results = [m for m in results if m.station.region == region]
        if self.only_favorites_var.get():
            favorite_ids = {station.id for station in self.session.favorites}
            results = [m for m in results if m.station.id in favorite_ids]
        return results

    def reset_filters(self):
        """Повертає фільтри до початкових значень і повторює пошук."""
        self.search_var.set("")
        self.region_var.set(ALL_REGIONS)
        self.date_from_var.set((datetime.now() - timedelta(days=7)).strftime("%d.%m.%Y"))
        self.date_to_var.set(datetime.now().strftime("%d.%m.%Y"))
        self.only_warnings_var.set(False)
        self.only_favorites_var.set(False)
        self.station_filter_id = None
        self.station_filter_var.set(ALL_STATIONS)
        self.search()

    # ------------------------------------------------------------------
    def select(self, measurement):
        """Показує деталі вибраного вимірювання (модель -> форма)."""
        self.selected_measurement = measurement
        self.refresh_details()

    def refresh_details(self):
        measurement = self.selected_measurement
        if measurement is None:
            self.details_var.set("Оберіть вимірювання зі списку, щоб переглянути деталі.")
            return

        self.details_var.set(
            "{0}\n{1}, {2}\nСтанція: {3}\nТемпература: {4} (відчувається {5})\n"
            "Вологість: {6}\nТиск: {7}\nВітер: {8}\nОпади: {9}\n"
            "Умови: {10}\nЗаписав: {11}\nНебезпечні явища: {12}".format(
                measurement.moment_text, measurement.city,
                measurement.station.region, measurement.station_name,
                measurement.temperature_text, measurement.feels_like_text,
                measurement.humidity_text, measurement.pressure_text,
                measurement.wind_text, measurement.precipitation_text,
                measurement.sky, measurement.observer or "—",
                measurement.warning_text))

    def refresh_statistics(self, date_from=None, date_to=None):
        """Оновлює панель статистики за поточними результатами пошуку."""
        try:
            if not self.measurements:
                self.stats_var.set("Немає даних для підсумків.")
                return

            temperatures = [m.temperature for m in self.measurements]
            humidities = [m.humidity for m in self.measurements]
            pressures = [m.pressure for m in self.measurements]
            rains = [m.precipitation for m in self.measurements]
            winds = [m.wind_speed for m in self.measurements]
            warnings = sum(1 for m in self.measurements if m.has_warning)

            self.stats_var.set(
                "Вимірювань у вибірці: {0}\n"
                "Температура: від {1} до {2} (середня {3})\n"
                "Середня вологість: {4:.0f} %\n"
                "Середній тиск: {5:.0f} гПа\n"
                "Сума опадів: {6:.1f} мм\n"
                "Найбільший вітер: {7:.1f} м/с\n"
                "Записів із небезпечними явищами: {8}".format(
                    len(self.measurements),
                    Formatter.temperature(min(temperatures)),
                    Formatter.temperature(max(temperatures)),
                    Formatter.temperature(sum(temperatures) / len(temperatures)),
                    sum(humidities) / len(humidities),
                    sum(pressures) / len(pressures),
                    sum(rains), max(winds), warnings))
        except Exception as error:                       # noqa: BLE001
            self.stats_var.set("Не вдалося обчислити підсумки: {0}".format(error))

    # ------------------------------------------------------------------
    def chart_series(self):
        """
        Точки для графіка температури: список пар (підпис, значення)
        у хронологічному порядку.
        """
        ordered = sorted(self.measurements, key=lambda m: m.moment)
        if len(ordered) > self.MAX_CHART_POINTS:
            step = len(ordered) / float(self.MAX_CHART_POINTS)
            ordered = [ordered[int(i * step)] for i in range(self.MAX_CHART_POINTS)]
        return [(m.moment.strftime("%d.%m\n%H:%M"), m.temperature)
                for m in ordered]

    # ------------------------------------------------------------------
    def toggle_favorite(self, station=None):
        """Додає/прибирає станцію в улюблених (за замовчанням — станцію вибраного
        вимірювання)."""
        try:
            if self.session.current_user is None:
                raise AppError("Не визначено користувача.")
            if station is None and self.selected_measurement is not None:
                station = self.selected_measurement.station
            if station is None:
                raise AppError("Спочатку оберіть метеостанцію.")

            added = self.service.toggle_favorite(self.session.current_user.id,
                                                 station)
            self.session.favorites = self.service.get_favorites(
                self.session.current_user.id)
            self.status_var.set("Станцію «{0}» {1}.".format(
                station.name, "додано до улюблених" if added
                else "прибрано з улюблених"))
            self.error_var.set("")
            return added
        except AppError as error:
            self.error_var.set(str(error))
            self.status_var.set("Помилка: {0}".format(error))
            return None


class AddMeasurementViewModel:
    """
    Модель подання діалогу додавання вимірювання.

    Поля форми двосторонньо прив'язані до властивостей об'єкта Measurement
    через клас ModelBinding — це і є Data Binding у вимогах методички.
    """

    def __init__(self, root, service, session, station=None):
        self.service = service
        self.session = session
        self.bindings = []
        self.error_var = tk.StringVar(master=root, value="")
        self.status_var = tk.StringVar(master=root, value="")

        # об'єкт, до якого прив'язані поля форми
        self.draft = Measurement(
            station=station if station else Station(),
            moment=datetime.now().replace(minute=0, second=0, microsecond=0),
            temperature=10.0, humidity=70, pressure=1010.0, wind_speed=3.0,
            wind_direction="Пн", precipitation=0.0, sky="Ясно",
            observer=session.current_user.full_name if session.current_user else "")

        self.station_var = tk.StringVar(master=root, value=station.name if station else "")
        self.date_var = tk.StringVar(master=root,
                                     value=self.draft.moment.strftime("%d.%m.%Y"))
        self.time_var = tk.StringVar(master=root,
                                     value=self.draft.moment.strftime("%H:%M"))
        self.temperature_var = tk.StringVar(master=root, value="{0:.1f}".format(
            self.draft.temperature))
        self.humidity_var = tk.StringVar(master=root, value=str(self.draft.humidity))
        self.pressure_var = tk.StringVar(master=root, value="{0:.1f}".format(
            self.draft.pressure))
        self.wind_speed_var = tk.StringVar(master=root, value="{0:.1f}".format(
            self.draft.wind_speed))
        self.wind_direction_var = tk.StringVar(master=root,
                                               value=self.draft.wind_direction)
        self.precipitation_var = tk.StringVar(master=root, value="{0:.1f}".format(
            self.draft.precipitation))
        self.sky_var = tk.StringVar(master=root, value=self.draft.sky)
        self.observer_var = tk.StringVar(
            master=root,
            value=session.current_user.full_name if session.current_user else "")

        # прив'язка «поле форми <-> властивість моделі»
        self._bind(self.temperature_var, "temperature")
        self._bind(self.humidity_var, "humidity")
        self._bind(self.pressure_var, "pressure")
        self._bind(self.wind_speed_var, "wind_speed")
        self._bind(self.precipitation_var, "precipitation")
        self._bind(self.sky_var, "sky")
        self._bind(self.observer_var, "observer")
        self._bind(self.wind_direction_var, "wind_direction")

    def _bind(self, variable, attribute):
        binding = ModelBinding(variable, self.draft, attribute)
        self.bindings.append(binding)
        return binding

    # ------------------------------------------------------------------
    def station_options(self):
        """Пункти випадаючого списку станцій."""
        try:
            return [station.name for station in self.service.get_stations(
                only_active=True)]
        except AppError as error:
            self.error_var.set(str(error))
            return []

    def select_station(self, station_name):
        """Обирає станцію за назвою зі списку."""
        try:
            station = next((s for s in self.service.get_stations()
                            if s.name == station_name), None)
            if station is None:
                raise AppError("Метеостанцію «{0}» не знайдено.".format(station_name))
            self.draft.station = station
            self.error_var.set("")
        except AppError as error:
            self.error_var.set(str(error))

    # ------------------------------------------------------------------
    def save(self):
        """Перевіряє форму, збирає модель і зберігає її в базу даних."""
        try:
            date_value = parse_date(self.date_var.get())
            time_text = self.time_var.get().strip() or "00:00"
            try:
                moment = datetime.strptime(
                    "{0} {1}".format(date_value.strftime("%d.%m.%Y"), time_text),
                    "%d.%m.%Y %H:%M")
            except ValueError:
                raise AppError("Некоректний час «{0}». Очікуваний формат: ГГ:ХХ.".format(
                    time_text))

            self.draft.moment = moment
            self.draft.station = self._resolve_station()

            # значення вже потрапили в модель через прив'язки; перевіряємо їх
            self.draft.validate()

            saved = self.service.add_measurement(self.draft, self.session.current_user)
            self.status_var.set("Вимірювання збережено: {0}, {1}.".format(
                saved.station.city, saved.moment_text))
            self.error_var.set("")
            return saved
        except AppError as error:
            self.error_var.set(str(error))
            return None
        except ValueError as error:
            self.error_var.set(str(error))
            return None

    def _resolve_station(self):
        name = self.station_var.get().strip()
        station = next((s for s in self.service.get_stations() if s.name == name), None)
        if station is None:
            raise AppError("Оберіть метеостанцію зі списку.")
        return station

    def unbind(self):
        for binding in self.bindings:
            binding.unbind()
        self.bindings = []


class HistoryViewModel:
    """Модель подання вікна історії погоди (архів спостережень)."""

    PERIOD_PRESETS = ("Останні 7 днів", "Останні 30 днів", "Поточний місяць",
                      "Увесь архів")

    def __init__(self, root, service, session):
        self.service = service
        self.session = session

        self.period_var = tk.StringVar(master=root, value=self.PERIOD_PRESETS[0])
        self.station_var = tk.StringVar(master=root, value=ALL_STATIONS)
        self.only_mine_var = tk.BooleanVar(master=root, value=False)
        self.status_var = tk.StringVar(master=root, value="")
        self.stats_var = tk.StringVar(master=root, value="")
        self.details_var = tk.StringVar(
            master=root,
            value="Оберіть рядок архіву, щоб переглянути деталі вимірювання.")
        self.error_var = tk.StringVar(master=root, value="")

        self.rows = []
        self.selected = None
        self.stations = []
        self.statistics = None

        self.on_rows_changed = None
        self.load()

    # ------------------------------------------------------------------
    @property
    def station_options(self):
        return [ALL_STATIONS] + [station.name for station in self.stations]

    def period_dates(self):
        """Дата початку й кінця періоду за вибраним пресетом."""
        today = datetime.now().date()
        preset = self.period_var.get()
        if preset == "Останні 7 днів":
            return today - timedelta(days=7), today
        if preset == "Останні 30 днів":
            return today - timedelta(days=30), today
        if preset == "Поточний місяць":
            return today.replace(day=1), today
        return None, None

    # ------------------------------------------------------------------
    def load(self):
        """Завантажує архів вимірювань за обраними умовами."""
        try:
            self.stations = self.service.get_stations()
            date_from, date_to = self.period_dates()
            station = next((s for s in self.stations
                            if s.name == self.station_var.get()), None)

            observer = None
            if self.only_mine_var.get():
                if self.session.current_user is None:
                    raise AppError("Не визначено користувача.")
                observer = self.session.current_user.full_name

            self.rows = self.service.search_measurements(
                station_id=station.id if station else None,
                date_from=date_from, date_to=date_to, observer=observer)

            self.statistics = self.service.get_statistics(
                station_id=station.id if station else None,
                date_from=date_from, date_to=date_to)

            self.selected = self.rows[0] if self.rows else None
            self.status_var.set(
                "Записів в архіві: {0}. Період: {1}.".format(
                    len(self.rows), self.statistics.period_text)
                if self.rows else "За обраних умов записів в архіві немає.")
            self.stats_var.set(self.statistics.summary_text)
            self.refresh_details()
            self.error_var.set("")
        except AppError as error:
            self.rows = []
            self.status_var.set("Помилка: {0}".format(error))
            self.error_var.set(str(error))

        if self.on_rows_changed is not None:
            self.on_rows_changed()

    # ------------------------------------------------------------------
    def select(self, measurement):
        """Показує деталі вибраного запису архіву (модель -> форма)."""
        self.selected = measurement
        self.refresh_details()

    def refresh_details(self):
        if self.selected is None:
            self.details_var.set("Оберіть рядок архіву, щоб переглянути деталі "
                                 "вимірювання.")
            return
        item = self.selected
        self.details_var.set(
            "{0} — {1}\nТемпература: {2} (відчувається {3})\n"
            "Вологість: {4} | Тиск: {5}\nВітер: {6} | Опади: {7}\n"
            "Стан неба: {8} | Умови: {9}\nНебезпечні явища: {10}".format(
                item.moment_text, item.station_name, item.temperature_text,
                item.feels_like_text, item.humidity_text, item.pressure_text,
                item.wind_text, item.precipitation_text, item.sky, item.comfort,
                item.warning_text))

    # ------------------------------------------------------------------
    def export(self, path):
        """Експортує поточну вибірку у файл CSV."""
        try:
            count = self.service.export_csv(path, self.rows)
            self.status_var.set("Звіт збережено: {0} ({1} рядків).".format(path, count))
            self.error_var.set("")
            return count
        except AppError as error:
            self.error_var.set(str(error))
            self.status_var.set("Помилка: {0}".format(error))
            return 0

    def summary_lines(self):
        """Рядки статистики для показу у вікні історії."""
        if self.statistics is None:
            return "Немає даних."
        return self.statistics.summary_text

    # ------------------------------------------------------------------
    def can_delete(self):
        """Чи може поточний користувач видаляти записи архіву."""
        return self.session.can("delete_measurement")

    def delete_selected(self):
        """Видаляє вибране вимірювання (модерація даних)."""
        try:
            if self.selected is None:
                raise AppError("Оберіть запис архіву для видалення.")
            self.service.delete_measurement(self.selected.id)
            removed = self.selected
            self.status_var.set(
                "Видалено вимірювання: {0}, {1}.".format(
                    removed.station_name, removed.moment_text))
            self.error_var.set("")
            self.load()
            return True
        except AppError as error:
            self.error_var.set(str(error))
            self.status_var.set("Помилка: {0}".format(error))
            return False


class AdminViewModel:
    """Модель подання панелі адміністрування: користувачі, станції, журнал."""

    ALL_ROLES = "Усі ролі"

    def __init__(self, root, service, session):
        self.service = service
        self.session = session

        self.user_query_var = tk.StringVar(master=root, value="")
        self.user_role_var = tk.StringVar(master=root, value=self.ALL_ROLES)
        self.station_query_var = tk.StringVar(master=root, value="")
        self.journal_query_var = tk.StringVar(master=root, value="")
        self.journal_text_var = tk.StringVar(master=root, value="")
        self.server_log_var = tk.StringVar(master=root, value="")
        self.summary_var = tk.StringVar(master=root, value="")
        self.status_var = tk.StringVar(master=root, value="")
        self.error_var = tk.StringVar(master=root, value="")

        self.users = []
        self.stations = []
        self.summary = {}
        self.journal_rows = 0

        # зворотні виклики, які перемальовують таблиці у вікні
        self.on_users_changed = None
        self.on_stations_changed = None

    # ------------------------------------------------------------------
    @property
    def current_user(self):
        return self.session.current_user

    def can_manage_users(self):
        return self.session.can("manage_users")

    def can_delete_station(self):
        return self.session.can("manage_users")

    # ------------------------------------------------------------------
    def load_users(self):
        """Завантажує перелік користувачів за фільтрами."""
        try:
            self.users = self.service.get_users(
                self.user_query_var.get().strip(),
                self.user_role_var.get())
            self.error_var.set("")
            self.status_var.set("Користувачів у вибірці: {0}.".format(
                len(self.users)))
        except AppError as error:
            self.users = []
            self.error_var.set(str(error))
            self.status_var.set("Помилка: {0}".format(error))

        if self.on_users_changed is not None:
            self.on_users_changed()

    def load_stations(self):
        """Завантажує перелік метеостанцій з кількістю вимірювань."""
        try:
            self.stations = self.service.get_stations_admin(
                self.station_query_var.get().strip())
            self.error_var.set("")
            self.status_var.set("Метеостанцій у вибірці: {0}.".format(
                len(self.stations)))
        except AppError as error:
            self.stations = []
            self.error_var.set(str(error))
            self.status_var.set("Помилка: {0}".format(error))

        if self.on_stations_changed is not None:
            self.on_stations_changed()

    def load_journal(self):
        """Завантажує журнал операцій бази даних."""
        try:
            lines = self.service.get_journal(self.journal_query_var.get().strip())
            self.journal_rows = len(lines)
            self.journal_text_var.set("\n".join(lines) if lines
                                      else "Журнал порожній.")
            self.error_var.set("")
            self.status_var.set("Записів у журналі операцій: {0}.".format(
                self.journal_rows))
        except AppError as error:
            self.journal_rows = 0
            self.journal_text_var.set("")
            self.error_var.set(str(error))

    def load_server_log(self):
        """Завантажує журнал TCP-обміну з консольного сервера."""
        try:
            lines = self.service.get_server_log(140)
            self.server_log_var.set("\n".join(lines) if lines
                                    else "Журнал сервера порожній.")
            self.error_var.set("")
        except AppError as error:
            self.server_log_var.set("")
            self.error_var.set(str(error))

    def load_summary(self):
        """Завантажує зведені показники системи."""
        try:
            self.summary = self.service.get_system_summary()
            self.summary_var.set(self.summary_text())
            self.error_var.set("")
        except AppError as error:
            self.summary_var.set("")
            self.error_var.set(str(error))

    def summary_text(self):
        """Формує текст огляду системи."""
        data = self.summary
        if not data:
            return "Немає даних."

        def moment(value):
            if not value:
                return "—"
            try:
                return datetime.fromisoformat(value).strftime("%d.%m.%Y %H:%M")
            except ValueError:
                return str(value)

        return (
            "Користувачі: {users_total}  (адміністраторів: {admins}, "
            "метеорологів: {meteorologists}, спостерігачів: {observers})\n"
            "Заблоковані облікові записи: {users_blocked}\n"
            "Метеостанції: {stations_total}  (працюють: {stations_active})\n"
            "Вимірювання в архіві: {measurements_total}\n"
            "Архів: з {first} до {last}\n"
            "Улюблені станції користувачів: {favorites_total}\n"
            "Записів у журналі операцій: {journal_total}".format(
                first=moment(data.get("first_moment")),
                last=moment(data.get("last_moment")),
                **{key: data.get(key, 0) for key in (
                    "users_total", "admins", "meteorologists", "observers",
                    "users_blocked", "stations_total", "stations_active",
                    "measurements_total", "favorites_total", "journal_total")}))

    # ------------------------------------------------------------------
    def toggle_user_block(self, user):
        """Блокує або розблоковує користувача."""
        try:
            if user is None:
                raise AppError("Оберіть користувача в таблиці.")
            blocked = self.service.set_user_blocked(user.id, not user.is_blocked)
            self.status_var.set("Користувача «{0}» {1}.".format(
                user.login, "заблоковано" if blocked else "розблоковано"))
            self.error_var.set("")
            self.load_users()
            self.load_summary()
            return True
        except AppError as error:
            self.error_var.set(str(error))
            self.status_var.set("Помилка: {0}".format(error))
            return False

    def reset_password(self, user, new_password):
        """Призначає користувачу новий пароль."""
        try:
            if user is None:
                raise AppError("Оберіть користувача в таблиці.")
            self.service.reset_password(user.id, new_password)
            self.status_var.set("Пароль користувача «{0}» змінено.".format(
                user.login))
            self.error_var.set("")
            return True
        except AppError as error:
            self.error_var.set(str(error))
            self.status_var.set("Помилка: {0}".format(error))
            return False

    def delete_user(self, user):
        """Видаляє обліковий запис."""
        try:
            if user is None:
                raise AppError("Оберіть користувача в таблиці.")
            self.service.delete_user(user.id)
            self.status_var.set("Користувача «{0}» видалено.".format(user.login))
            self.error_var.set("")
            self.load_users()
            self.load_summary()
            return True
        except AppError as error:
            self.error_var.set(str(error))
            self.status_var.set("Помилка: {0}".format(error))
            return False

    def toggle_station_active(self, station):
        """Увімкнює або вимикає метеостанцію."""
        try:
            if station is None:
                raise AppError("Оберіть метеостанцію в таблиці.")
            active = self.service.set_station_active(station.id, not station.is_active)
            self.status_var.set("Станцію «{0}» {1}.".format(
                station.city, "увімкнено" if active else "вимкнено"))
            self.error_var.set("")
            self.load_stations()
            self.load_summary()
            return True
        except AppError as error:
            self.error_var.set(str(error))
            self.status_var.set("Помилка: {0}".format(error))
            return False

    def delete_station(self, station):
        """Видаляє метеостанцію разом з її вимірюваннями."""
        try:
            if station is None:
                raise AppError("Оберіть метеостанцію в таблиці.")
            self.service.delete_station(station.id)
            self.status_var.set("Станцію «{0}» видалено.".format(station.city))
            self.error_var.set("")
            self.load_stations()
            self.load_summary()
            return True
        except AppError as error:
            self.error_var.set(str(error))
            self.status_var.set("Помилка: {0}".format(error))
            return False


class UserFormViewModel:
    """Модель подання діалогу створення/редагування користувача."""

    def __init__(self, root, service, user=None):
        self.service = service
        self.bindings = []
        self.is_new = user is None
        source = user or User(role=ROLE_OBSERVER)
        self.draft = User(source.id, source.full_name, source.email,
                          source.phone, source.login, "", source.role,
                          source.is_blocked, source.created_at)
        self.title = "Новий користувач" if self.is_new else "Картка користувача"

        self.full_name_var = tk.StringVar(master=root, value=self.draft.full_name)
        self.email_var = tk.StringVar(master=root, value=self.draft.email)
        self.phone_var = tk.StringVar(master=root, value=self.draft.phone)
        self.login_var = tk.StringVar(master=root, value=self.draft.login)
        self.role_var = tk.StringVar(master=root, value=self.draft.role)
        self.password_var = tk.StringVar(master=root, value="")
        self.confirm_var = tk.StringVar(master=root, value="")
        self.error_var = tk.StringVar(master=root, value="")

        self._bind(self.full_name_var, "full_name")
        self._bind(self.email_var, "email")
        self._bind(self.phone_var, "phone")
        self._bind(self.login_var, "login")
        self._bind(self.role_var, "role")

    @property
    def role_options(self):
        return list(ASSIGNABLE_ROLES)

    def _bind(self, variable, attribute):
        self.bindings.append(ModelBinding(variable, self.draft, attribute))

    # ------------------------------------------------------------------
    def save(self):
        """Перевіряє форму та зберігає користувача."""
        try:
            password = self.password_var.get()
            if self.is_new or password:
                if password != self.confirm_var.get():
                    raise AppError("Пароль та підтвердження не збігаються.")
                if len(password) < 6:
                    raise AppError("Пароль має містити не менше 6 символів.")

            if self.is_new:
                created = self.service.create_user(self.draft, password)
                self.error_var.set("")
                return created

            updated = self.service.update_user(self.draft)
            if password:
                self.service.reset_password(updated.id, password)
            self.error_var.set("")
            return updated
        except AppError as error:
            self.error_var.set(str(error))
            return None
        except ValueError as error:
            self.error_var.set(str(error))
            return None

    def unbind(self):
        for binding in self.bindings:
            binding.unbind()
        self.bindings = []


class StationFormViewModel:
    """Модель подання діалогу створення/редагування метеостанції."""

    def __init__(self, root, service, station=None):
        self.service = service
        self.bindings = []
        self.is_new = station is None
        source = station or Station()
        self.draft = Station(source.id, source.code, source.name, source.city,
                             source.region, source.latitude, source.longitude,
                             source.altitude, source.is_active)
        self.title = ("Нова метеостанція" if self.is_new
                      else "Картка метеостанції")

        self.code_var = tk.StringVar(master=root, value=self.draft.code)
        self.name_var = tk.StringVar(master=root, value=self.draft.name)
        self.city_var = tk.StringVar(master=root, value=self.draft.city)
        self.region_var = tk.StringVar(master=root, value=self.draft.region)
        self.latitude_var = tk.StringVar(master=root, value=str(
            self.draft.latitude))
        self.longitude_var = tk.StringVar(master=root, value=str(
            self.draft.longitude))
        self.altitude_var = tk.StringVar(master=root, value=str(
            self.draft.altitude))
        self.active_var = tk.BooleanVar(master=root, value=self.draft.is_active)
        self.error_var = tk.StringVar(master=root, value="")

        self._bind(self.code_var, "code")
        self._bind(self.name_var, "name")
        self._bind(self.city_var, "city")
        self._bind(self.region_var, "region")
        self._bind(self.latitude_var, "latitude")
        self._bind(self.longitude_var, "longitude")
        self._bind(self.altitude_var, "altitude")
        self._bind(self.active_var, "is_active")

    def _bind(self, variable, attribute):
        self.bindings.append(ModelBinding(variable, self.draft, attribute))

    # ------------------------------------------------------------------
    def save(self):
        """Перевіряє форму та зберігає метеостанцію."""
        try:
            saved = self.service.save_station(self.draft)
            self.error_var.set("")
            return saved
        except AppError as error:
            self.error_var.set(str(error))
            return None
        except ValueError as error:
            self.error_var.set(str(error))
            return None

    def unbind(self):
        for binding in self.bindings:
            binding.unbind()
        self.bindings = []
