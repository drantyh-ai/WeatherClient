# -*- coding: utf-8 -*-
"""
database.py — робота з базою даних MySQL.

Модуль підключається до сервера MySQL, створює таблиці предметної області
та заповнює їх початковими даними. Усі запити виконуються мовою SQL, тому
застосунок працює зі справжньою базою даних, а не зі списками в пам'яті.

Таблиці:
    users        — користувачі системи (спостерігачі погоди);
    stations     — метеостанції (пункти спостереження);
    measurements — вимірювання погоди (кожне належить станції);
    favorites    — улюблені станції користувача;
    journal      — журнал операцій клієнтської частини.

Перед першим запуском застосунку потрібно один раз виконати setup_mysql.py,
який створює бази даних та користувача MySQL.

Архів вимірювань заповнюється РЕАЛЬНИМИ погодними даними, які зберігаються у
модулі real_weather.py (знімок Open-Meteo). Вони прив'язані до відносних
«днів тому», тому архів завжди завершується поточною датою і не потребує
звернення до мережі під час роботи застосунку.
"""
from datetime import date, datetime, time, timedelta
import math
import random

import pymysql
from pymysql.cursors import DictCursor

import real_weather
from models import SKY_CONDITIONS

HOST = "127.0.0.1"
PORT = 3306
USER = "weather"
PASSWORD = "weather_pass"

DEFAULT_DATABASE = "weather_lab"
TEST_DATABASE = "weather_test"

SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS users (
        id         INT AUTO_INCREMENT PRIMARY KEY,
        full_name  VARCHAR(120) NOT NULL,
        email      VARCHAR(120) NOT NULL,
        phone      VARCHAR(40)  NOT NULL,
        login      VARCHAR(60)  NOT NULL UNIQUE,
        password   VARCHAR(120) NOT NULL,
        role       VARCHAR(40)  NOT NULL DEFAULT 'Спостерігач',
        is_blocked TINYINT(1)   NOT NULL DEFAULT 0,
        created_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    """
    CREATE TABLE IF NOT EXISTS stations (
        id        INT AUTO_INCREMENT PRIMARY KEY,
        code      VARCHAR(20) NOT NULL UNIQUE,
        name      VARCHAR(160) NOT NULL,
        name_lower VARCHAR(160) NOT NULL,
        city      VARCHAR(120) NOT NULL,
        region    VARCHAR(120) NOT NULL,
        latitude  DECIMAL(9, 5) NOT NULL,
        longitude DECIMAL(9, 5) NOT NULL,
        altitude  INT NOT NULL DEFAULT 0,
        is_active TINYINT(1) NOT NULL DEFAULT 1
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    """
    CREATE TABLE IF NOT EXISTS measurements (
        id             INT AUTO_INCREMENT PRIMARY KEY,
        station_id     INT NOT NULL,
        moment         DATETIME NOT NULL,
        temperature    DECIMAL(5, 2) NOT NULL,
        humidity       INT NOT NULL,
        pressure       DECIMAL(6, 1) NOT NULL,
        wind_speed     DECIMAL(5, 2) NOT NULL,
        wind_direction VARCHAR(8) NOT NULL,
        precipitation  DECIMAL(5, 1) NOT NULL,
        sky            VARCHAR(40) NOT NULL,
        observer       VARCHAR(120) NOT NULL DEFAULT 'автоматичний пост',
        CONSTRAINT fk_measurements_station FOREIGN KEY (station_id)
            REFERENCES stations (id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    """
    CREATE TABLE IF NOT EXISTS favorites (
        id         INT AUTO_INCREMENT PRIMARY KEY,
        user_id    INT NOT NULL,
        station_id INT NOT NULL,
        CONSTRAINT fk_favorites_user FOREIGN KEY (user_id)
            REFERENCES users (id) ON DELETE CASCADE,
        CONSTRAINT fk_favorites_station FOREIGN KEY (station_id)
            REFERENCES stations (id) ON DELETE CASCADE,
        CONSTRAINT uq_favorites UNIQUE (user_id, station_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    """
    CREATE TABLE IF NOT EXISTS journal (
        id     INT AUTO_INCREMENT PRIMARY KEY,
        moment DATETIME NOT NULL,
        record VARCHAR(255) NOT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
]

# порядок видалення таблиць — зворотний до порядку створення (зовнішні ключі)
DROP_ORDER = ["favorites", "measurements", "journal", "stations", "users"]

# --------------------------------------------------------------------------
# Початкові дані: користувачі
# --------------------------------------------------------------------------
USERS = [
    ("Ковальчук Оксана", "kovalchuk@example.com", "+380671112233",
     "observer", "123456", "Спостерігач", False),
    ("Мельник Андрій", "melnyk@example.com", "+380672223344",
     "andrii", "qwerty", "Спостерігач", False),
    ("Демченко Ірина", "demchenko@example.com", "+380673334455",
     "meteor", "admin123", "Метеоролог", False),
    ("Скробач Дарина", "skrobach@example.com", "+380674445577",
     "admin", "admin123", "Адміністратор", False),
    ("Гнатюк Петро", "hnatyuk@example.com", "+380675556688",
     "blocked", "123456", "Спостерігач", True),
]

# --------------------------------------------------------------------------
# Початкові дані: метеостанції
# (код, назва, місто, область, широта, довгота, висота, чи працює,
#  середньорічна температура, континентальність)
# --------------------------------------------------------------------------
STATIONS = [
    ("33345", "Метеостанція «Львів-Аеропорт»", "Львів", "Львівська",
     49.8125, 23.9561, 316, True, 8.6, 1.0),
    ("33837", "Метеостанція «Київ-Оболонь»", "Київ", "Київська",
     50.4501, 30.5234, 179, True, 9.4, 1.1),
    ("34607", "Метеостанція «Харків»", "Харків", "Харківська",
     49.9935, 36.2304, 152, True, 9.1, 1.3),
    ("33865", "Метеостанція «Одеса-Порт»", "Одеса", "Одеська",
     46.4825, 30.7233, 26, True, 11.2, 0.8),
    ("33527", "Метеостанція «Дніпро»", "Дніпро", "Дніпропетровська",
     48.4647, 35.0462, 124, True, 10.1, 1.2),
    ("33658", "Метеостанція «Івано-Франківськ»", "Івано-Франківськ",
     "Івано-Франківська", 48.9226, 24.7111, 286, True, 8.4, 1.0),
    ("33791", "Метеостанція «Вінниця»", "Вінниця", "Вінницька",
     49.2331, 28.4682, 299, True, 8.8, 1.1),
    ("34300", "Метеостанція «Запоріжжя»", "Запоріжжя", "Запорізька",
     47.8388, 35.1396, 84, True, 10.4, 1.2),
    ("33393", "Гірський пост «Плай»", "Славське", "Львівська",
     48.8333, 23.4500, 610, True, 5.9, 1.4),
    ("33231", "Метеостанція «Луцьк»", "Луцьк", "Волинська",
     50.7472, 25.3254, 174, False, 8.2, 1.0),
]

# --------------------------------------------------------------------------
# Початкові дані: улюблені станції першого користувача (позиції у STATIONS)
# --------------------------------------------------------------------------
FAVORITES = [(1, 1), (1, 6), (1, 9)]

# Параметри архіву вимірювань — беруться зі знімка реальних даних.
SEED_DAYS = real_weather.DAYS
SEED_HOURS = real_weather.HOURS

# Додатковий демонстраційний архів: повний рік спостережень перед початком
# реального знімка — по одному вимірюванню на кожен строк SEED_HOURS
# (10 станцій × 365 днів × 4 строки = 14 600 рядків).
HISTORY_DAYS = 365

WIND_DIRECTIONS = ("Пн", "Пн-Сх", "Сх", "Пд-Сх", "Пд", "Пд-Зх", "Зх", "Пн-Зх")


def build_measurements(stations=None, days=SEED_DAYS, hours=SEED_HOURS,
                       anchor=None):
    """
    Формує архів вимірювань: РЕАЛЬНІ погодні дані (real_weather.py — знімок
    Open-Meteo за координатами станцій) плюс історичні демонстраційні
    вимірювання з build_history() перед початком цього знімка.

    Дані збережено як відносні «днів тому», тому вони відтворювані й завжди
    закінчуються поточною датою (`anchor`). selftest.py вираховує статистику з
    цього самого переліку, тож очікування й дані бази завжди узгоджені.

    Кожен рядок: (station_index, moment, температура, вологість, тиск,
    швидкість вітру, напрямок вітру, опади, стан неба, автор).
    """
    stations = stations if stations is not None else STATIONS
    anchor = anchor or date.today()
    hours = tuple(hours)

    source_hours = real_weather.HOURS
    per_day = len(source_hours)
    hour_positions = [i for i, hour in enumerate(source_hours) if hour in hours]

    rows = []
    for index, station in enumerate(stations, start=1):
        series = real_weather.DATA.get(station[0])
        if not series:
            continue
        observer = "автоматичний пост" if index % 3 else "Ковальчук Оксана"

        total_days = len(series) // per_day
        keep_days = min(days, total_days)
        for day_pos in range(total_days - keep_days, total_days):
            # day_pos=0 — найдавніший день; days_ago рахуємо від сьогодні
            days_ago = total_days - 1 - day_pos
            day = anchor - timedelta(days=days_ago)
            for position in hour_positions:
                (temperature, humidity, pressure, wind_speed,
                 wind_index, precipitation, sky_index) = series[day_pos * per_day
                                                                + position]
                moment = datetime.combine(day, time(hour=source_hours[position]))
                rows.append((index, moment, temperature, humidity, pressure,
                             wind_speed, WIND_DIRECTIONS[wind_index],
                             precipitation, SKY_CONDITIONS[sky_index], observer))

    rows.extend(build_history(stations, anchor=anchor))
    return rows


def build_history(stations=None, days=HISTORY_DAYS, end=None, anchor=None):
    """
    Формує додатковий демонстраційний архів: по одному вимірюванню на кожен
    строк SEED_HOURS для кожної станції за `days` днів до початку реального
    знімка. Значення детерміновані (фіксований генератор) і формуються з
    кліматичних параметрів станції та добового ходу температури, тому архів
    однаковий у базі й у selftest.py.

    `end` — останній день історії; за замовчуванням це день перед початком
    реального знімка. Кожен рядок має той самий формат, що й в
    build_measurements().
    """
    stations = stations if stations is not None else STATIONS
    anchor = anchor or date.today()
    if end is None:
        end = anchor - timedelta(days=SEED_DAYS - 1) - timedelta(days=1)
    start = end - timedelta(days=days - 1)

    rng = random.Random(17)
    rows = []
    for index, station in enumerate(stations, start=1):
        average, continental = station[8], station[9]
        observer = "Ковальчук Оксана" if index % 3 == 0 else "автоматичний пост"
        for day_offset in range(days):
            day = start + timedelta(days=day_offset)
            phase = (day.timetuple().tm_yday - 200) / 365 * 2 * math.pi
            season = math.cos(phase)
            for hour in SEED_HOURS:
                # добовий хід: максимум опівдні, мінімум опівночі
                diurnal = math.cos((hour - 12) * math.pi / 12)
                temperature = round(average + 9.5 * continental * season
                                    + 3.4 * diurnal + rng.uniform(-2.5, 2.5), 1)
                humidity = int(min(97, max(35, 76 - 12 * season - 9 * diurnal
                                           + rng.uniform(-9, 9))))
                pressure = round(1009 + 4 * season
                                 + 1.2 * math.cos((hour - 10) * math.pi / 12)
                                 + rng.uniform(-9, 9), 1)
                wind_speed = round(max(0.4, min(12.0, rng.gauss(3.6, 1.9))), 1)
                direction = WIND_DIRECTIONS[rng.randrange(len(WIND_DIRECTIONS))]
                if rng.random() < 0.68:
                    precipitation = 0.0
                    sky = rng.choice(("Ясно", "Малохмарно",
                                      "Хмарно з проясненнями", "Похмуро"))
                else:
                    precipitation = round(rng.uniform(0.3, 7.0), 1)
                    if temperature <= 0:
                        sky = "Сніг"
                    else:
                        sky = "Злива" if precipitation >= 4 else "Дощ"
                rows.append((index, datetime.combine(day, time(hour=hour)),
                             temperature, humidity, pressure, wind_speed,
                             direction, precipitation, sky, observer))
    return rows


class Database:
    """
    Обгортка над з'єднанням MySQL: створення схеми, початкові дані та
    три методи для запитів (query, query_one, execute).
    """

    def __init__(self, database=None, reset=False):
        self.database = database or DEFAULT_DATABASE
        try:
            self.connection = pymysql.connect(
                host=HOST, port=PORT, user=USER, password=PASSWORD,
                database=self.database, charset="utf8mb4",
                cursorclass=DictCursor,
                # кожен клієнт сервера бачить зміни, зафіксовані іншими
                # клієнтами, навіть у межах довгого з'єднання
                init_command="SET SESSION TRANSACTION ISOLATION LEVEL "
                             "READ COMMITTED")
        except pymysql.MySQLError as error:
            raise RuntimeError(
                "Не вдалося підключитися до MySQL ({0}:{1}, база «{2}»).\n"
                "Перевірте, що сервер запущено (brew services start mysql)\n"
                "і що виконано setup_mysql.py. Деталі: {3}".format(
                    HOST, PORT, self.database, error))

        if reset:
            self._drop_schema()
        self._create_schema()
        self._migrate_schema()
        self._seed_if_empty()

    # ======================================================================
    # API запитів
    # ======================================================================
    def query(self, sql, parameters=None):
        """Повертає усі рядки результату запиту як словники."""
        with self.connection.cursor() as cursor:
            cursor.execute(sql, parameters)
            return cursor.fetchall()

    def query_one(self, sql, parameters=None):
        """Повертає перший рядок результату запиту або None."""
        with self.connection.cursor() as cursor:
            cursor.execute(sql, parameters)
            return cursor.fetchone()

    def execute(self, sql, parameters=None):
        """Виконує зміну даних і повертає id останнього доданого рядка."""
        with self.connection.cursor() as cursor:
            cursor.execute(sql, parameters)
            return cursor.lastrowid

    def execute_many(self, sql, rows):
        """Пакетне вставлення рядків (використовується для архіву погоди)."""
        with self.connection.cursor() as cursor:
            cursor.executemany(sql, rows)
            return cursor.rowcount

    def commit(self):
        self.connection.commit()

    def rollback(self):
        self.connection.rollback()

    def close(self):
        try:
            self.connection.close()
        except Exception:                                # noqa: BLE001
            pass

    # ======================================================================
    # Схема та початкові дані
    # ======================================================================
    def _drop_schema(self):
        with self.connection.cursor() as cursor:
            cursor.execute("SET FOREIGN_KEY_CHECKS = 0")
            for table in DROP_ORDER:
                cursor.execute("DROP TABLE IF EXISTS " + table)
            cursor.execute("SET FOREIGN_KEY_CHECKS = 1")
        self.connection.commit()

    def _create_schema(self):
        with self.connection.cursor() as cursor:
            for statement in SCHEMA:
                cursor.execute(statement)
        self.connection.commit()

    def _migrate_schema(self):
        """
        Додає нові колонки в уже створену базу (адміністрування ролей).
        CREATE TABLE IF NOT EXISTS не змінює наявні таблиці, тому стан
        облікового запису й дата реєстрації додаються окремо.
        """
        self._ensure_column("users", "is_blocked",
                            "TINYINT(1) NOT NULL DEFAULT 0")
        self._ensure_column("users", "created_at",
                            "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP")

    def _ensure_column(self, table, column, definition):
        row = self.query_one(
            "SELECT COUNT(*) AS n FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s AND COLUMN_NAME = %s",
            (self.database, table, column))
        if row and not row["n"]:
            with self.connection.cursor() as cursor:
                cursor.execute("ALTER TABLE {0} ADD COLUMN {1} {2}".format(
                    table, column, definition))
            self.connection.commit()

    def _seed_if_empty(self):
        """Заповнює таблиці початковими даними, якщо база порожня."""
        if self.query_one("SELECT COUNT(*) AS n FROM users")["n"] == 0:
            for user in USERS:
                self.execute(
                    "INSERT INTO users (full_name, email, phone, login, password, "
                    "role, is_blocked) VALUES (%s, %s, %s, %s, %s, %s, %s)", user)
        else:
            self._ensure_admin()

        if self.query_one("SELECT COUNT(*) AS n FROM stations")["n"] == 0:
            for (code, name, city, region, latitude, longitude, altitude,
                 is_active, _average, _continental) in STATIONS:
                self.execute(
                    "INSERT INTO stations (code, name, name_lower, city, region, "
                    "latitude, longitude, altitude, is_active) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (code, name, name.lower(), city, region, latitude,
                     longitude, altitude, 1 if is_active else 0))

        if self.query_one("SELECT COUNT(*) AS n FROM measurements")["n"] == 0:
            self.execute_many(
                "INSERT INTO measurements (station_id, moment, temperature, "
                "humidity, pressure, wind_speed, wind_direction, precipitation, "
                "sky, observer) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                build_measurements())

        if self.query_one("SELECT COUNT(*) AS n FROM favorites")["n"] == 0:
            for (user_position, station_position) in FAVORITES:
                user_id = self.query_one(
                    "SELECT id FROM users WHERE login = %s",
                    (USERS[user_position - 1][3],))["id"]
                station_id = self.query_one(
                    "SELECT id FROM stations WHERE code = %s",
                    (STATIONS[station_position - 1][0],))["id"]
                self.execute(
                    "INSERT INTO favorites (user_id, station_id) VALUES (%s, %s)",
                    (user_id, station_id))

        if self.query_one("SELECT COUNT(*) AS n FROM journal")["n"] == 0:
            self.execute(
                "INSERT INTO journal (moment, record) VALUES (%s, %s)",
                (datetime.now(), "База даних створена та заповнена початковими даними"))

        self.connection.commit()

    def _ensure_admin(self):
        """
        Гарантує наявність облікового запису адміністратора в базі, яка була
        створена до появи ролей (щоб адміністрування було доступне одразу).
        """
        admin = next(user for user in USERS
                     if user[5] == "Адміністратор")
        row = self.query_one("SELECT id, role FROM users WHERE login = %s",
                             (admin[3],))
        if row is None:
            self.execute(
                "INSERT INTO users (full_name, email, phone, login, password, "
                "role, is_blocked) VALUES (%s, %s, %s, %s, %s, %s, %s)", admin)
        elif row["role"] != admin[5]:
            self.execute("UPDATE users SET role = %s WHERE id = %s",
                         (admin[5], row["id"]))
        else:
            return
        self.execute(
            "INSERT INTO journal (moment, record) VALUES (%s, %s)",
            (datetime.now(), "Створено обліковий запис адміністратора admin"))
        self.connection.commit()
