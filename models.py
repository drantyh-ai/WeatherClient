# -*- coding: utf-8 -*-
"""
models.py — класи моделей даних клієнтської частини.

Кожне поле класу закрите (ім'я починається з підкреслення) і доступне
лише через методи GET та SET, які в Python реалізовано властивостями
(@property та @<ім'я>.setter) — це точний аналог конструкцій
get { return _name; } та set { _name = value; } у C#.

Моделі системи моніторингу погоди:
  User            — користувач системи (спостерігач, метеоролог, адміністратор);
  Station         — метеостанція (пункт спостереження);
  Measurement     — одне вимірювання погоди на станції;
  WeatherStatistics — зведені показники за період.

Ролі та дозволи описано в цьому ж модулі: PERMISSIONS визначає, які дії
доступні кожній ролі. Серверна частина перевіряє дозволи перед виконанням
кожної операції, а клієнтська — ховає недоступні елементи інтерфейсу.
"""
from datetime import datetime

# --------------------------------------------------------------------------
# РОЛІ КОРИСТУВАЧІВ ТА ЇХНІ ДОЗВОЛИ
# --------------------------------------------------------------------------
ROLE_ADMIN = "Адміністратор"
ROLE_METEOROLOGIST = "Метеоролог"
ROLE_OBSERVER = "Спостерігач"

ROLES = (ROLE_OBSERVER, ROLE_METEOROLOGIST, ROLE_ADMIN)
ASSIGNABLE_ROLES = (ROLE_OBSERVER, ROLE_METEOROLOGIST, ROLE_ADMIN)

PERMISSION_VIEW_ARCHIVE = "view_archive"
PERMISSION_VIEW_HISTORY = "view_history"
PERMISSION_ADD_MEASUREMENT = "add_measurement"
PERMISSION_DELETE_MEASUREMENT = "delete_measurement"
PERMISSION_MANAGE_STATIONS = "manage_stations"
PERMISSION_MANAGE_USERS = "manage_users"
PERMISSION_VIEW_JOURNAL = "view_journal"
PERMISSION_VIEW_SERVER_LOG = "view_server_log"
PERMISSION_ADMIN_PANEL = "admin_panel"

PERMISSION_TITLES = {
    PERMISSION_VIEW_ARCHIVE: "перегляд архіву погоди",
    PERMISSION_VIEW_HISTORY: "перегляд історії погоди",
    PERMISSION_ADD_MEASUREMENT: "додавання вимірювань",
    PERMISSION_DELETE_MEASUREMENT: "видалення вимірювань",
    PERMISSION_MANAGE_STATIONS: "керування метеостанціями",
    PERMISSION_MANAGE_USERS: "керування користувачами",
    PERMISSION_VIEW_JOURNAL: "перегляд журналу операцій",
    PERMISSION_VIEW_SERVER_LOG: "перегляд журналу сервера",
    PERMISSION_ADMIN_PANEL: "доступ до панелі адміністрування",
}

PERMISSIONS = {
    ROLE_OBSERVER: frozenset({
        PERMISSION_VIEW_ARCHIVE,
    }),
    ROLE_METEOROLOGIST: frozenset({
        PERMISSION_VIEW_ARCHIVE,
        PERMISSION_VIEW_HISTORY,
        PERMISSION_ADD_MEASUREMENT,
        PERMISSION_DELETE_MEASUREMENT,
    }),
    ROLE_ADMIN: frozenset(PERMISSION_TITLES.keys()),
}

# Напрямки вітру, які використовує інтерфейс і довідник бази даних.
WIND_DIRECTIONS = ("Пн", "Пн-Сх", "Сх", "Пд-Сх", "Пд", "Пд-Зх", "Зх", "Пн-Зх")

# Стани неба (хмарність / явища) для випадаючого списку.
SKY_CONDITIONS = ("Ясно", "Малохмарно", "Хмарно з проясненнями", "Похмуро",
                  "Дощ", "Злива", "Сніг", "Туман")

# Пороги небезпечних явищ — використовуються для позначки «тривожних» записів.
FROST_LIMIT = -10.0
HEAT_LIMIT = 35.0
STORM_WIND_LIMIT = 20.0
HEAVY_RAIN_LIMIT = 15.0


class User:
    """Користувач системи з роллю та станом облікового запису."""

    def __init__(self, user_id=0, full_name="", email="", phone="",
                 login="", password="", role=ROLE_OBSERVER, is_blocked=False,
                 created_at=None):
        # закриті поля
        self._id = user_id
        self._full_name = full_name
        self._email = email
        self._phone = phone
        self._login = login
        self._password = password
        self._role = role
        self._is_blocked = bool(is_blocked)
        self._created_at = created_at

    # ------------------------- GET та SET -------------------------
    @property
    def id(self):
        return self._id

    @id.setter
    def id(self, value):
        self._id = value

    @property
    def full_name(self):
        return self._full_name

    @full_name.setter
    def full_name(self, value):
        self._full_name = value

    @property
    def email(self):
        return self._email

    @email.setter
    def email(self, value):
        self._email = value

    @property
    def phone(self):
        return self._phone

    @phone.setter
    def phone(self, value):
        self._phone = value

    @property
    def login(self):
        return self._login

    @login.setter
    def login(self, value):
        self._login = value

    @property
    def password(self):
        return self._password

    @password.setter
    def password(self, value):
        self._password = value

    @property
    def role(self):
        return self._role

    @role.setter
    def role(self, value):
        self._role = value or ROLE_OBSERVER

    @property
    def is_blocked(self):
        return self._is_blocked

    @is_blocked.setter
    def is_blocked(self, value):
        self._is_blocked = bool(value)

    @property
    def created_at(self):
        return self._created_at

    @created_at.setter
    def created_at(self, value):
        self._created_at = value

    # ------------------------- службові методи -------------------------
    @property
    def is_admin(self):
        return self._role == ROLE_ADMIN

    @property
    def is_meteorologist(self):
        return self._role == ROLE_METEOROLOGIST

    @property
    def is_observer(self):
        return self._role == ROLE_OBSERVER

    @property
    def status_text(self):
        return "заблокований" if self._is_blocked else "активний"

    @property
    def permissions(self):
        """Перелік дозволів ролі користувача."""
        return PERMISSIONS.get(self._role, PERMISSIONS[ROLE_OBSERVER])

    def can(self, permission):
        """Чи має користувач дозвіл на виконання операції."""
        if self._is_blocked:
            return False
        return permission in self.permissions

    @property
    def role_caption(self):
        """Роль із поясненням кількості прав (для картки користувача)."""
        return "{0} · {1} дозволів".format(self._role, len(self.permissions))

    @property
    def created_text(self):
        if not self._created_at:
            return "—"
        return self._created_at.strftime("%d.%m.%Y")

    def validate(self):
        """Перевіряє заповнення обов'язкових полів форми реєстрації."""
        if not self._full_name.strip():
            raise ValueError("Не заповнено прізвище та ім'я.")
        if "@" not in self._email:
            raise ValueError("Вказано некоректну адресу електронної пошти.")
        if not self._phone.strip():
            raise ValueError("Не заповнено номер телефону.")
        if len(self._login.strip()) < 4:
            raise ValueError("Логін має містити не менше 4 символів.")
        if len(self._password) < 6:
            raise ValueError("Пароль має містити не менше 6 символів.")
        if self._role not in ROLES:
            raise ValueError("Невідома роль користувача.")

    def validate_for_admin(self):
        """Перевірка даних, які адміністратор змінює у картці користувача."""
        if not self._full_name.strip():
            raise ValueError("Не заповнено прізвище та ім'я.")
        if "@" not in self._email:
            raise ValueError("Вказано некоректну адресу електронної пошти.")
        if not self._phone.strip():
            raise ValueError("Не заповнено номер телефону.")
        if len(self._login.strip()) < 4:
            raise ValueError("Логін має містити не менше 4 символів.")
        if self._role not in ROLES:
            raise ValueError("Невідома роль користувача.")

    @property
    def short_name(self):
        """Ім'я та перша літера прізвища — для панелі користувача."""
        parts = self._full_name.split()
        if len(parts) >= 2:
            return "{0} {1}.".format(parts[1], parts[0][0].upper())
        return self._full_name or self._login

    def __repr__(self):
        return "User({0}, {1}, {2})".format(self._id, self._login, self._role)


class Station:
    """Метеостанція (пункт спостереження за погодою)."""

    def __init__(self, station_id=0, code="", name="", city="", region="",
                 latitude=0.0, longitude=0.0, altitude=0, is_active=True):
        self._id = station_id
        self._code = code
        self._name = name
        self._city = city
        self._region = region
        self._latitude = latitude
        self._longitude = longitude
        self._altitude = altitude
        self._is_active = is_active
        self._measurements_count = 0    # заповнюється адміністративною вибіркою

    # ------------------------- GET та SET -------------------------
    @property
    def measurements_count(self):
        return self._measurements_count

    @measurements_count.setter
    def measurements_count(self, value):
        self._measurements_count = int(value)

    @property
    def id(self):
        return self._id

    @id.setter
    def id(self, value):
        self._id = value

    @property
    def code(self):
        return self._code

    @code.setter
    def code(self, value):
        self._code = value

    @property
    def name(self):
        return self._name

    @name.setter
    def name(self, value):
        self._name = value

    @property
    def city(self):
        return self._city

    @city.setter
    def city(self, value):
        self._city = value

    @property
    def region(self):
        return self._region

    @region.setter
    def region(self, value):
        self._region = value

    @property
    def latitude(self):
        return self._latitude

    @latitude.setter
    def latitude(self, value):
        self._latitude = float(value)

    @property
    def longitude(self):
        return self._longitude

    @longitude.setter
    def longitude(self, value):
        self._longitude = float(value)

    @property
    def altitude(self):
        return self._altitude

    @altitude.setter
    def altitude(self, value):
        self._altitude = int(value)

    @property
    def is_active(self):
        return self._is_active

    @is_active.setter
    def is_active(self, value):
        self._is_active = bool(value)

    # ------------------------- похідні властивості -------------------------
    @property
    def location_text(self):
        """Місто та область одним рядком."""
        return "{0}, {1}".format(self._city, self._region)

    @property
    def coordinates_text(self):
        """Географічні координати станції."""
        return "{0:.4f}° пн. ш., {1:.4f}° сх. д.".format(self._latitude, self._longitude)

    @property
    def status_text(self):
        return "працює" if self._is_active else "не працює"

    @property
    def title(self):
        return "{0} ({1})".format(self._name, self._code)

    def validate(self):
        """Перевіряє дані картки метеостанції (форма адміністратора)."""
        if not self._code.strip():
            raise ValueError("Не заповнено код станції.")
        if not self._name.strip():
            raise ValueError("Не заповнено назву станції.")
        if not self._city.strip():
            raise ValueError("Не заповнено місто.")
        if not self._region.strip():
            raise ValueError("Не заповнено область.")
        if not -90.0 <= self._latitude <= 90.0:
            raise ValueError("Широта має бути в межах від −90 до +90 градусів.")
        if not -180.0 <= self._longitude <= 180.0:
            raise ValueError("Довгота має бути в межах від −180 до +180 градусів.")
        if not -100 <= self._altitude <= 9000:
            raise ValueError("Висота над рівнем моря має бути в межах від −100 до 9000 м.")

    def __repr__(self):
        return "Station({0}, {1})".format(self._code, self._city)


class Measurement:
    """
    Одне вимірювання погоди. Саме до властивостей цього класу прив'язані
    елементи форм (Data Binding).
    """

    def __init__(self, measurement_id=0, station=None, moment=None,
                 temperature=0.0, humidity=0, pressure=0.0, wind_speed=0.0,
                 wind_direction="Пн", precipitation=0.0, sky="Ясно",
                 observer=""):
        self._id = measurement_id
        self._station = station if station is not None else Station()
        self._moment = moment if moment else datetime.now()
        self._temperature = temperature
        self._humidity = humidity
        self._pressure = pressure
        self._wind_speed = wind_speed
        self._wind_direction = wind_direction
        self._precipitation = precipitation
        self._sky = sky
        self._observer = observer

    # ------------------------- GET та SET -------------------------
    @property
    def id(self):
        return self._id

    @id.setter
    def id(self, value):
        self._id = value

    @property
    def station(self):
        return self._station

    @station.setter
    def station(self, value):
        self._station = value if value is not None else Station()

    @property
    def moment(self):
        return self._moment

    @moment.setter
    def moment(self, value):
        self._moment = value

    @property
    def temperature(self):
        return self._temperature

    @temperature.setter
    def temperature(self, value):
        self._temperature = float(value)

    @property
    def humidity(self):
        return self._humidity

    @humidity.setter
    def humidity(self, value):
        self._humidity = int(value)

    @property
    def pressure(self):
        return self._pressure

    @pressure.setter
    def pressure(self, value):
        self._pressure = float(value)

    @property
    def wind_speed(self):
        return self._wind_speed

    @wind_speed.setter
    def wind_speed(self, value):
        self._wind_speed = float(value)

    @property
    def wind_direction(self):
        return self._wind_direction

    @wind_direction.setter
    def wind_direction(self, value):
        self._wind_direction = value

    @property
    def precipitation(self):
        return self._precipitation

    @precipitation.setter
    def precipitation(self, value):
        self._precipitation = float(value)

    @property
    def sky(self):
        return self._sky

    @sky.setter
    def sky(self, value):
        self._sky = value

    @property
    def observer(self):
        return self._observer

    @observer.setter
    def observer(self, value):
        self._observer = value

    # ------------------------- похідні властивості -------------------------
    @property
    def station_name(self):
        return self._station.name or self._station.city

    @property
    def city(self):
        return self._station.city

    @property
    def moment_text(self):
        """Дата і час вимірювання у форматі для таблиці."""
        return self._moment.strftime("%d.%m.%Y %H:%M")

    @property
    def date_text(self):
        return self._moment.strftime("%d.%m.%Y")

    @property
    def time_text(self):
        return self._moment.strftime("%H:%M")

    @property
    def temperature_text(self):
        return "{0:+.1f} °C".format(self._temperature)

    @property
    def humidity_text(self):
        return "{0} %".format(self._humidity)

    @property
    def pressure_text(self):
        return "{0:.0f} гПа".format(self._pressure)

    @property
    def wind_text(self):
        return "{0}, {1:.1f} м/с".format(self._wind_direction, self._wind_speed)

    @property
    def precipitation_text(self):
        return "{0:.1f} мм".format(self._precipitation)

    @property
    def feels_like(self):
        """
        Відчутна температура: за сильного вітру та морозу — охолодження
        вітром (wind chill), за спеки та високої вологості — індекс спеки.
        """
        temperature = self._temperature
        wind = max(self._wind_speed, 0.0)

        if temperature <= 10.0 and wind >= 1.3:
            power = wind ** 0.16
            return round(13.12 + 0.6215 * temperature - 11.37 * power
                         + 0.3965 * temperature * power, 1)

        if temperature >= 27.0:
            humidity = max(min(self._humidity, 100), 0) / 100.0
            return round(temperature + 0.5 * (temperature * humidity - 4.0), 1)

        return round(temperature, 1)

    @property
    def feels_like_text(self):
        return "{0:+.1f} °C".format(self.feels_like)

    @property
    def comfort(self):
        """Словесна оцінка умов погоди за температурою."""
        temperature = self._temperature
        if temperature <= FROST_LIMIT:
            return "Сильний мороз"
        if temperature < 0.0:
            return "Морозно"
        if temperature < 10.0:
            return "Прохолодно"
        if temperature < 20.0:
            return "Помірно тепло"
        if temperature < 27.0:
            return "Тепло"
        if temperature < HEAT_LIMIT:
            return "Спекотно"
        return "Сильна спека"

    @property
    def warnings(self):
        """Перелік небезпечних явищ у цьому вимірюванні."""
        found = []
        if self._temperature <= FROST_LIMIT:
            found.append("сильний мороз ({0})".format(self.temperature_text))
        if self._temperature >= HEAT_LIMIT:
            found.append("сильна спека ({0})".format(self.temperature_text))
        if self._wind_speed >= STORM_WIND_LIMIT:
            found.append("штормовий вітер ({0:.1f} м/с)".format(self._wind_speed))
        if self._precipitation >= HEAVY_RAIN_LIMIT:
            found.append("сильні опади ({0})".format(self.precipitation_text))
        return found

    @property
    def has_warning(self):
        return len(self.warnings) > 0

    @property
    def warning_text(self):
        return "; ".join(self.warnings) if self.warnings else "—"

    @property
    def summary_text(self):
        """Короткий рядок для таблиці та підпису графіка."""
        return "{0}, {1}, {2}, вітер {3}".format(
            self.temperature_text, self._sky.lower(),
            self.humidity_text, self.wind_text)

    def validate(self):
        """Перевіряє діапазони значень форми додавання вимірювання."""
        if not self._station or not self._station.id:
            raise ValueError("Оберіть метеостанцію.")
        if not -60.0 <= self._temperature <= 60.0:
            raise ValueError("Температура має бути в межах від −60 до +60 °C.")
        if not 0 <= self._humidity <= 100:
            raise ValueError("Вологість має бути в межах від 0 до 100 %.")
        if not 850.0 <= self._pressure <= 1100.0:
            raise ValueError("Тиск має бути в межах від 850 до 1100 гПа.")
        if not 0.0 <= self._wind_speed <= 60.0:
            raise ValueError("Швидкість вітру має бути в межах від 0 до 60 м/с.")
        if self._precipitation < 0.0 or self._precipitation > 300.0:
            raise ValueError("Кількість опадів має бути в межах від 0 до 300 мм.")
        if self._wind_direction not in WIND_DIRECTIONS:
            raise ValueError("Невідомий напрямок вітру.")
        if self._sky not in SKY_CONDITIONS:
            raise ValueError("Невідомий стан неба.")
        if self._moment > datetime.now():
            raise ValueError("Вимірювання не може бути датоване майбутнім.")

    def __repr__(self):
        return "Measurement({0}, {1}, {2})".format(
            self._id, self.station_name, self.moment_text)


class WeatherStatistics:
    """Зведені показники погоди за період (для панелі статистики та звіту)."""

    def __init__(self, count=0, min_temperature=0.0, max_temperature=0.0,
                 avg_temperature=0.0, avg_humidity=0.0, avg_pressure=0.0,
                 total_precipitation=0.0, max_wind=0.0, period_text=""):
        self._count = count
        self._min_temperature = min_temperature
        self._max_temperature = max_temperature
        self._avg_temperature = avg_temperature
        self._avg_humidity = avg_humidity
        self._avg_pressure = avg_pressure
        self._total_precipitation = total_precipitation
        self._max_wind = max_wind
        self._period_text = period_text

    # ------------------------- GET та SET -------------------------
    @property
    def count(self):
        return self._count

    @count.setter
    def count(self, value):
        self._count = int(value)

    @property
    def min_temperature(self):
        return self._min_temperature

    @min_temperature.setter
    def min_temperature(self, value):
        self._min_temperature = float(value)

    @property
    def max_temperature(self):
        return self._max_temperature

    @max_temperature.setter
    def max_temperature(self, value):
        self._max_temperature = float(value)

    @property
    def avg_temperature(self):
        return self._avg_temperature

    @avg_temperature.setter
    def avg_temperature(self, value):
        self._avg_temperature = float(value)

    @property
    def avg_humidity(self):
        return self._avg_humidity

    @avg_humidity.setter
    def avg_humidity(self, value):
        self._avg_humidity = float(value)

    @property
    def avg_pressure(self):
        return self._avg_pressure

    @avg_pressure.setter
    def avg_pressure(self, value):
        self._avg_pressure = float(value)

    @property
    def total_precipitation(self):
        return self._total_precipitation

    @total_precipitation.setter
    def total_precipitation(self, value):
        self._total_precipitation = float(value)

    @property
    def max_wind(self):
        return self._max_wind

    @max_wind.setter
    def max_wind(self, value):
        self._max_wind = float(value)

    @property
    def period_text(self):
        return self._period_text

    @period_text.setter
    def period_text(self, value):
        self._period_text = value

    # ------------------------- похідні властивості -------------------------
    @property
    def amplitude(self):
        """Амплітуда температури за період."""
        return round(self._max_temperature - self._min_temperature, 1)

    @property
    def summary_text(self):
        """Текст для панелі статистики (кілька рядків)."""
        if not self._count:
            return "За обраний період вимірювань не знайдено."
        return ("Вимірювань: {0}\n"
                "Температура: від {1:+.1f} °C до {2:+.1f} °C (середня {3:+.1f} °C)\n"
                "Амплітуда: {4} °C\n"
                "Середня вологість: {5:.0f} %\n"
                "Середній тиск: {6:.0f} гПа\n"
                "Сума опадів: {7:.1f} мм\n"
                "Найбільший вітер: {8:.1f} м/с").format(
            self._count, self._min_temperature, self._max_temperature,
            self._avg_temperature, self.amplitude, self._avg_humidity,
            self._avg_pressure, self._total_precipitation, self._max_wind)

    @property
    def csv_line(self):
        """Один рядок CSV-звіту."""
        return "{0};{1:+.2f};{2:+.2f};{3:+.2f};{4:.1f};{5:.1f};{6:.1f};{7:.1f}".format(
            self._period_text, self._min_temperature, self._max_temperature,
            self._avg_temperature, self._avg_humidity, self._avg_pressure,
            self._total_precipitation, self._max_wind)

    def __repr__(self):
        return "WeatherStatistics(n={0}, {1})".format(self._count, self._period_text)
