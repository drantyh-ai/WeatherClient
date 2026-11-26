# -*- coding: utf-8 -*-
"""
services.py — робота з даними клієнтської частини.

DataService виконує запити до бази даних MySQL через модуль database.py:
авторизація та реєстрація користувачів, пошук вимірювань погоди, додавання
нових спостережень, статистика за період, улюблені станції та експорт звіту.

Усі операції обгорнуті в конструкцію try/except, а помилки перетворюються
на зрозумілі користувачу повідомлення (клас AppError).
"""
from datetime import datetime, time

import report
from database import Database
from models import (FROST_LIMIT, HEAT_LIMIT, HEAVY_RAIN_LIMIT,
                    PERMISSION_ADD_MEASUREMENT, PERMISSION_ADMIN_PANEL,
                    PERMISSION_DELETE_MEASUREMENT, PERMISSION_MANAGE_STATIONS,
                    PERMISSION_MANAGE_USERS, PERMISSION_TITLES,
                    PERMISSION_VIEW_JOURNAL, ROLE_ADMIN, ROLE_OBSERVER,
                    STORM_WIND_LIMIT, Measurement, Station, User,
                    WeatherStatistics)

ALL_REGIONS = "Усі області"
ALL_STATIONS = "Усі станції"

MEASUREMENT_COLUMNS = (
    "m.id, m.moment, m.temperature, m.humidity, m.pressure, m.wind_speed, "
    "m.wind_direction, m.precipitation, m.sky, m.observer, "
    "s.id AS station_id, s.code AS station_code, s.name AS station_name, "
    "s.city AS station_city, s.region AS station_region, "
    "s.latitude AS station_latitude, s.longitude AS station_longitude, "
    "s.altitude AS station_altitude, s.is_active AS station_active")

MEASUREMENT_FROM = "FROM measurements m JOIN stations s ON s.id = m.station_id"

CSV_HEADER = report.CSV_HEADER


class AppError(Exception):
    """Помилка бізнес-логіки (неправильний пароль, некоректні дані тощо)."""

    def __init__(self, message, cause=None):
        super().__init__(message)
        self.cause = cause


def require_permission(user, permission):
    """
    Перевіряє, що користувач авторизований, не заблокований і має дозвіл.
    Використовується серверною частиною перед кожною захищеною операцією.
    """
    if user is None:
        raise AppError("Потрібна авторизація в системі.")
    if user.is_blocked:
        raise AppError("Обліковий запис заблоковано адміністратором.")
    if not user.can(permission):
        raise AppError("Недостатньо прав для операції «{0}». Роль «{1}».".format(
            PERMISSION_TITLES.get(permission, permission), user.role))


class Session:
    """Поточний сеанс роботи користувача та його улюблені станції."""

    def __init__(self):
        self.current_user = None
        self.favorites = []
        self.token = None

    def clear(self):
        self.current_user = None
        self.favorites = []
        self.token = None

    @property
    def favorites_count(self):
        return len(self.favorites)

    def is_favorite(self, station_id):
        return any(station.id == station_id for station in self.favorites)

    def station_names(self):
        return [station.name for station in self.favorites]

    def can(self, permission):
        """Чи має поточний користувач дозвіл (для рольового інтерфейсу)."""
        return self.current_user is not None and self.current_user.can(permission)


class DataService:
    """
    Сервіс даних клієнтської частини.
    Працює з базою даних MySQL (база weather_lab).
    """

    def __init__(self, database=None, reset=False):
        self.db = Database(database, reset)

    # ======================================================================
    # Користувачі
    # ======================================================================
    def login(self, login, password):
        """Авторизація користувача (перевірка облікових даних у базі)."""
        try:
            if not login.strip() or not password.strip():
                raise AppError("Введіть логін та пароль.")

            row = self.db.query_one(
                "SELECT id, full_name, email, phone, login, password, role, "
                "is_blocked, created_at FROM users WHERE login = %s", (login,))

            if row is None:
                raise AppError("Користувача з таким логіном не знайдено.")
            if row["password"] != password:
                raise AppError("Неправильний пароль. Спробуйте ще раз.")
            if row["is_blocked"]:
                raise AppError("Обліковий запис заблоковано адміністратором.")

            user = self._row_to_user(row)
            self._add_journal("Вхід у систему: {0} ({1})".format(
                user.login, user.role))
            return user
        except AppError:
            raise
        except Exception as error:                       # noqa: BLE001
            raise AppError("Не вдалося виконати вхід у систему.", error)

    def get_user_by_id(self, user_id):
        """Дані користувача за ідентифікатором (для сеансів сервера)."""
        try:
            row = self.db.query_one(
                "SELECT id, full_name, email, phone, login, password, role, "
                "is_blocked, created_at FROM users WHERE id = %s", (user_id,))
            return self._row_to_user(row) if row else None
        except Exception as error:                       # noqa: BLE001
            raise AppError("Не вдалося прочитати дані користувача.", error)

    def register(self, user):
        """Реєстрація нового користувача (запис у таблицю users)."""
        try:
            if user is None:
                raise AppError("Не передано дані для реєстрації.")

            user.validate()      # перевірка заповнення полів
            # самопостійна реєстрація завжди створює спостерігача:
            # підвищити роль може лише адміністратор
            user.role = ROLE_OBSERVER

            exists = self.db.query_one(
                "SELECT COUNT(*) AS cnt FROM users WHERE login = %s",
                (user.login,))["cnt"]
            if exists:
                raise AppError("Користувач з таким логіном уже зареєстрований.")

            user.id = self.db.execute(
                "INSERT INTO users (full_name, email, phone, login, password, role, "
                "is_blocked) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (user.full_name, user.email, user.phone, user.login,
                 user.password, user.role, 0))
            self.db.commit()
            self._add_journal("Зареєстровано користувача: {0} ({1})".format(
                user.login, user.role))
            return user
        except AppError:
            raise
        except ValueError as error:
            raise AppError(str(error), error)
        except Exception as error:                       # noqa: BLE001
            raise AppError("Не вдалося зареєструвати користувача.", error)

    # ======================================================================
    # Метеостанції
    # ======================================================================
    def get_stations(self, query="", region="", only_active=False):
        """Пошук станцій за назвою, містом або областю."""
        try:
            sql = ("SELECT id, code, name, city, region, latitude, longitude, "
                   "altitude, is_active FROM stations WHERE 1 = 1")
            parameters = []

            if query.strip():
                text = "%" + query.strip().lower() + "%"
                sql += " AND (name_lower LIKE %s OR LOWER(city) LIKE %s)"
                parameters.extend([text, text])

            if region and region != ALL_REGIONS:
                sql += " AND region = %s"
                parameters.append(region)

            if only_active:
                sql += " AND is_active = 1"

            sql += " ORDER BY city"
            rows = self.db.query(sql, parameters)
            return [self._row_to_station(row) for row in rows]
        except Exception as error:                       # noqa: BLE001
            raise AppError("Помилка пошуку метеостанцій.", error)

    def get_station(self, station_id):
        """Дані однієї станції за ідентифікатором."""
        try:
            row = self.db.query_one(
                "SELECT id, code, name, city, region, latitude, longitude, "
                "altitude, is_active FROM stations WHERE id = %s", (station_id,))
            if row is None:
                raise AppError("Метеостанцію не знайдено в базі даних.")
            return self._row_to_station(row)
        except AppError:
            raise
        except Exception as error:                       # noqa: BLE001
            raise AppError("Не вдалося отримати дані метеостанції.", error)

    def get_regions(self):
        """Перелік областей для випадаючого списку."""
        try:
            rows = self.db.query(
                "SELECT DISTINCT region FROM stations ORDER BY region")
            return [ALL_REGIONS] + [row["region"] for row in rows]
        except Exception as error:                       # noqa: BLE001
            raise AppError("Не вдалося отримати перелік областей.", error)

    def get_station_options(self):
        """Пункти випадаючого списку станцій: «Усі станції» + назви."""
        try:
            stations = self.get_stations()
            return [ALL_STATIONS] + [station.name for station in stations]
        except AppError:
            raise
        except Exception as error:                       # noqa: BLE001
            raise AppError("Не вдалося сформувати перелік станцій.", error)

    def latest_measurement(self, station_id):
        """Найсвіжіше вимірювання станції (для картки станції)."""
        measurements = self.search_measurements(station_id=station_id, limit=1)
        return measurements[0] if measurements else None

    # ======================================================================
    # Вимірювання погоди
    # ======================================================================
    def search_measurements(self, query="", station_id=None, date_from=None,
                            date_to=None, only_warnings=False, observer=None,
                            limit=None):
        """
        Пошук вимірювань за текстом (місто або назва станції), станцією,
        періодом, наявністю небезпечних явищ та автором запису.
        """
        try:
            sql = "SELECT " + MEASUREMENT_COLUMNS + " " + MEASUREMENT_FROM + \
                  " WHERE 1 = 1"
            parameters = []

            if query.strip():
                text = "%" + query.strip().lower() + "%"
                sql += (" AND (s.name_lower LIKE %s OR LOWER(s.city) LIKE %s "
                        "OR LOWER(m.sky) LIKE %s)")
                parameters.extend([text, text, text])

            if station_id:
                sql += " AND s.id = %s"
                parameters.append(station_id)

            if date_from:
                sql += " AND m.moment >= %s"
                parameters.append(datetime.combine(date_from, time.min))

            if date_to:
                sql += " AND m.moment <= %s"
                parameters.append(datetime.combine(date_to, time.max))

            if only_warnings:
                sql += (" AND (m.temperature <= %s OR m.temperature >= %s "
                        "OR m.wind_speed >= %s OR m.precipitation >= %s)")
                parameters.extend([FROST_LIMIT, HEAT_LIMIT, STORM_WIND_LIMIT,
                                   HEAVY_RAIN_LIMIT])

            if observer:
                sql += " AND m.observer = %s"
                parameters.append(observer)

            sql += " ORDER BY m.moment DESC, s.city"
            if limit:
                sql += " LIMIT %s"
                parameters.append(int(limit))

            rows = self.db.query(sql, parameters)
            return [self._row_to_measurement(row) for row in rows]
        except Exception as error:                       # noqa: BLE001
            raise AppError("Помилка пошуку вимірювань погоди.", error)

    def add_measurement(self, measurement, user=None):
        """
        Збереження нового вимірювання: перевірка діапазонів, перевірка
        станції та запис у базу даних в одній транзакції.
        """
        try:
            if measurement is None:
                raise AppError("Не передано дані вимірювання.")
            if user is not None:
                require_permission(user, PERMISSION_ADD_MEASUREMENT)

            measurement.validate()

            station_row = self.db.query_one(
                "SELECT id, is_active FROM stations WHERE id = %s",
                (measurement.station.id,))
            if station_row is None:
                raise AppError("Метеостанцію «{0}» не знайдено в базі.".format(
                    measurement.station.name))
            if not station_row["is_active"]:
                raise AppError("Станція «{0}» не працює — вимірювання не "
                               "приймаються.".format(measurement.station.name))

            duplicate = self.db.query_one(
                "SELECT COUNT(*) AS cnt FROM measurements "
                "WHERE station_id = %s AND moment = %s",
                (measurement.station.id, measurement.moment))["cnt"]
            if duplicate:
                raise AppError("На цю дату й час вимірювання вже збережено.")

            if user is not None and not measurement.observer:
                measurement.observer = user.full_name

            measurement.id = self.db.execute(
                "INSERT INTO measurements (station_id, moment, temperature, "
                "humidity, pressure, wind_speed, wind_direction, precipitation, "
                "sky, observer) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (measurement.station.id, measurement.moment,
                 measurement.temperature, measurement.humidity,
                 measurement.pressure, measurement.wind_speed,
                 measurement.wind_direction, measurement.precipitation,
                 measurement.sky, measurement.observer))
            self.db.commit()

            self._add_journal("Додано вимірювання: {0}, {1}, {2}".format(
                measurement.station.city, measurement.moment_text,
                measurement.temperature_text))
            return measurement
        except AppError:
            self._safe_rollback()
            raise
        except ValueError as error:
            self._safe_rollback()
            raise AppError(str(error), error)
        except Exception as error:                       # noqa: BLE001
            self._safe_rollback()
            raise AppError("Не вдалося зберегти вимірювання.", error)

    # ======================================================================
    # Статистика та звіт
    # ======================================================================
    def get_statistics(self, station_id=None, date_from=None, date_to=None,
                       query=""):
        """Зведені показники за фільтрами пошуку."""
        try:
            sql = ("SELECT COUNT(*) AS n, MIN(m.temperature) AS t_min, "
                   "MAX(m.temperature) AS t_max, AVG(m.temperature) AS t_avg, "
                   "AVG(m.humidity) AS h_avg, AVG(m.pressure) AS p_avg, "
                   "SUM(m.precipitation) AS rain_sum, MAX(m.wind_speed) AS w_max "
                   + MEASUREMENT_FROM + " WHERE 1 = 1")
            parameters = []

            if station_id:
                sql += " AND s.id = %s"
                parameters.append(station_id)
            if query.strip():
                text = "%" + query.strip().lower() + "%"
                sql += " AND (s.name_lower LIKE %s OR LOWER(s.city) LIKE %s)"
                parameters.extend([text, text])
            if date_from:
                sql += " AND m.moment >= %s"
                parameters.append(datetime.combine(date_from, time.min))
            if date_to:
                sql += " AND m.moment <= %s"
                parameters.append(datetime.combine(date_to, time.max))

            row = self.db.query_one(sql, parameters)
            if row is None or not row["n"]:
                return WeatherStatistics(period_text=self._period_text(date_from, date_to))

            return WeatherStatistics(
                count=row["n"],
                min_temperature=float(row["t_min"]),
                max_temperature=float(row["t_max"]),
                avg_temperature=float(row["t_avg"]),
                avg_humidity=float(row["h_avg"]),
                avg_pressure=float(row["p_avg"]),
                total_precipitation=float(row["rain_sum"] or 0),
                max_wind=float(row["w_max"] or 0),
                period_text=self._period_text(date_from, date_to))
        except Exception as error:                       # noqa: BLE001
            raise AppError("Не вдалося обчислити статистику.", error)

    def export_csv(self, path, measurements):
        """Експорт переліку вимірювань у файл CSV (звіт)."""
        try:
            rows = list(measurements or [])
            if not rows:
                raise AppError("Немає даних для експорту — спочатку виконайте пошук.")
            if not path or not str(path).strip():
                raise AppError("Не вказано файл для збереження звіту.")

            count = report.write_csv(path, rows)
            self._add_journal("Експортовано звіт ({0} рядків) у файл {1}".format(
                count, path))
            return count
        except AppError:
            raise
        except OSError as error:
            raise AppError("Не вдалося записати файл звіту: {0}".format(error), error)
        except Exception as error:                       # noqa: BLE001
            raise AppError("Не вдалося сформувати звіт.", error)

    # ======================================================================
    # Улюблені станції користувача
    # ======================================================================
    def get_favorites(self, user_id):
        """Улюблені станції конкретного користувача."""
        try:
            rows = self.db.query(
                "SELECT s.id, s.code, s.name, s.city, s.region, s.latitude, "
                "s.longitude, s.altitude, s.is_active "
                "FROM favorites f JOIN stations s ON s.id = f.station_id "
                "WHERE f.user_id = %s ORDER BY s.city", (user_id,))
            return [self._row_to_station(row) for row in rows]
        except Exception as error:                       # noqa: BLE001
            raise AppError("Не вдалося отримати улюблені станції.", error)

    def toggle_favorite(self, user_id, station):
        """Додає станцію в улюблені або прибирає її. Повертає новий стан."""
        try:
            if not user_id:
                raise AppError("Не визначено користувача.")
            if station is None or not station.id:
                raise AppError("Не обрано метеостанцію.")

            existing = self.db.query_one(
                "SELECT id FROM favorites WHERE user_id = %s AND station_id = %s",
                (user_id, station.id))
            if existing:
                self.db.execute("DELETE FROM favorites WHERE id = %s",
                                (existing["id"],))
                self.db.commit()
                self._add_journal("Прибрано з улюблених: " + station.name)
                return False

            self.db.execute(
                "INSERT INTO favorites (user_id, station_id) VALUES (%s, %s)",
                (user_id, station.id))
            self.db.commit()
            self._add_journal("Додано до улюблених: " + station.name)
            return True
        except AppError:
            self._safe_rollback()
            raise
        except Exception as error:                       # noqa: BLE001
            self._safe_rollback()
            raise AppError("Не вдалося оновити улюблені станції.", error)

    # ======================================================================
    # Адміністрування: користувачі
    # ======================================================================
    def get_users(self, actor, query="", role=None):
        """Перелік користувачів для панелі адміністрування."""
        try:
            require_permission(actor, PERMISSION_MANAGE_USERS)
            sql = ("SELECT id, full_name, email, phone, login, '' AS password, "
                   "role, is_blocked, created_at FROM users WHERE 1 = 1")
            parameters = []
            if query.strip():
                text = "%" + query.strip().lower() + "%"
                sql += (" AND (LOWER(full_name) LIKE %s OR LOWER(login) LIKE %s "
                        "OR LOWER(email) LIKE %s)")
                parameters.extend([text, text, text])
            if role and role != "Усі ролі":
                sql += " AND role = %s"
                parameters.append(role)
            sql += " ORDER BY role DESC, full_name"
            return [self._row_to_user(row) for row in self.db.query(sql, parameters)]
        except AppError:
            raise
        except Exception as error:                       # noqa: BLE001
            raise AppError("Не вдалося отримати перелік користувачів.", error)

    def create_user(self, actor, user, password=None):
        """Створення облікового запису з довільною роллю (лише адміністратор)."""
        try:
            require_permission(actor, PERMISSION_MANAGE_USERS)
            if user is None:
                raise AppError("Не передано дані користувача.")
            if password is not None:
                user.password = password
            user.validate_for_admin()
            if len(user.password) < 6:
                raise AppError("Пароль має містити не менше 6 символів.")

            exists = self.db.query_one(
                "SELECT COUNT(*) AS cnt FROM users WHERE login = %s",
                (user.login,))["cnt"]
            if exists:
                raise AppError("Користувач з таким логіном уже існує.")

            user.id = self.db.execute(
                "INSERT INTO users (full_name, email, phone, login, password, "
                "role, is_blocked) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (user.full_name, user.email, user.phone, user.login,
                 user.password, user.role, 1 if user.is_blocked else 0))
            self.db.commit()
            self._add_journal("Адміністратор {0} створив користувача {1} ({2})".format(
                actor.login, user.login, user.role))
            return user
        except AppError:
            self._safe_rollback()
            raise
        except ValueError as error:
            self._safe_rollback()
            raise AppError(str(error), error)
        except Exception as error:                       # noqa: BLE001
            self._safe_rollback()
            raise AppError("Не вдалося створити користувача.", error)

    def update_user(self, actor, user):
        """Зміна даних і ролі користувача."""
        try:
            require_permission(actor, PERMISSION_MANAGE_USERS)
            if user is None or not user.id:
                raise AppError("Не обрано користувача.")
            user.validate_for_admin()
            if user.id == actor.id and user.role != ROLE_ADMIN:
                raise AppError("Не можна змінити власну роль адміністратора.")

            stored = self.db.query_one(
                "SELECT id, login, role FROM users WHERE id = %s", (user.id,))
            if stored is None:
                raise AppError("Користувача не знайдено в базі.")

            duplicate = self.db.query_one(
                "SELECT COUNT(*) AS cnt FROM users WHERE login = %s AND id <> %s",
                (user.login, user.id))["cnt"]
            if duplicate:
                raise AppError("Логін «{0}» уже зайнятий.".format(user.login))

            self.db.execute(
                "UPDATE users SET full_name = %s, email = %s, phone = %s, "
                "login = %s, role = %s WHERE id = %s",
                (user.full_name, user.email, user.phone, user.login,
                 user.role, user.id))
            self.db.commit()
            self._add_journal(
                "Адміністратор {0} змінив користувача {1}: роль {2} → {3}".format(
                    actor.login, stored["login"], stored["role"], user.role))
            return user
        except AppError:
            self._safe_rollback()
            raise
        except ValueError as error:
            self._safe_rollback()
            raise AppError(str(error), error)
        except Exception as error:                       # noqa: BLE001
            self._safe_rollback()
            raise AppError("Не вдалося зберегти дані користувача.", error)

    def set_user_blocked(self, actor, user_id, blocked):
        """Блокування або розблокування облікового запису."""
        try:
            require_permission(actor, PERMISSION_MANAGE_USERS)
            if user_id == actor.id:
                raise AppError("Не можна заблокувати власний обліковий запис.")
            target = self.db.query_one(
                "SELECT id, login, role FROM users WHERE id = %s", (user_id,))
            if target is None:
                raise AppError("Користувача не знайдено в базі.")
            if blocked and target["role"] == ROLE_ADMIN:
                active_admins = self.db.query_one(
                    "SELECT COUNT(*) AS cnt FROM users "
                    "WHERE role = %s AND is_blocked = 0", (ROLE_ADMIN,))["cnt"]
                if active_admins <= 1:
                    raise AppError("Не можна заблокувати єдиного адміністратора.")

            self.db.execute("UPDATE users SET is_blocked = %s WHERE id = %s",
                            (1 if blocked else 0, user_id))
            self.db.commit()
            self._add_journal("Адміністратор {0} {1} користувача {2}".format(
                actor.login, "заблокував" if blocked else "розблокував",
                target["login"]))
            return bool(blocked)
        except AppError:
            self._safe_rollback()
            raise
        except Exception as error:                       # noqa: BLE001
            self._safe_rollback()
            raise AppError("Не вдалося змінити стан облікового запису.", error)

    def reset_password(self, actor, user_id, new_password):
        """Призначення нового пароля користувачу."""
        try:
            require_permission(actor, PERMISSION_MANAGE_USERS)
            if len((new_password or "").strip()) < 6:
                raise AppError("Пароль має містити не менше 6 символів.")
            target = self.db.query_one(
                "SELECT login FROM users WHERE id = %s", (user_id,))
            if target is None:
                raise AppError("Користувача не знайдено в базі.")

            self.db.execute("UPDATE users SET password = %s WHERE id = %s",
                            (new_password, user_id))
            self.db.commit()
            self._add_journal("Адміністратор {0} змінив пароль користувача {1}".format(
                actor.login, target["login"]))
            return True
        except AppError:
            self._safe_rollback()
            raise
        except Exception as error:                       # noqa: BLE001
            self._safe_rollback()
            raise AppError("Не вдалося змінити пароль.", error)

    def delete_user(self, actor, user_id):
        """Видалення облікового запису (разом з улюбленими станціями)."""
        try:
            require_permission(actor, PERMISSION_MANAGE_USERS)
            if user_id == actor.id:
                raise AppError("Не можна видалити власний обліковий запис.")
            target = self.db.query_one(
                "SELECT id, login, role FROM users WHERE id = %s", (user_id,))
            if target is None:
                raise AppError("Користувача не знайдено в базі.")
            if target["role"] == ROLE_ADMIN:
                admins = self.db.query_one(
                    "SELECT COUNT(*) AS cnt FROM users WHERE role = %s",
                    (ROLE_ADMIN,))["cnt"]
                if admins <= 1:
                    raise AppError("Не можна видалити єдиного адміністратора.")

            self.db.execute("DELETE FROM users WHERE id = %s", (user_id,))
            self.db.commit()
            self._add_journal("Адміністратор {0} видалив користувача {1}".format(
                actor.login, target["login"]))
            return True
        except AppError:
            self._safe_rollback()
            raise
        except Exception as error:                       # noqa: BLE001
            self._safe_rollback()
            raise AppError("Не вдалося видалити користувача.", error)

    # ======================================================================
    # Адміністрування: метеостанції
    # ======================================================================
    def get_stations_admin(self, actor, query=""):
        """Метеостанції разом з кількістю вимірювань (панель адміністрування)."""
        try:
            require_permission(actor, PERMISSION_MANAGE_STATIONS)
            sql = ("SELECT s.id, s.code, s.name, s.city, s.region, s.latitude, "
                   "s.longitude, s.altitude, s.is_active, "
                   "(SELECT COUNT(*) FROM measurements m "
                   " WHERE m.station_id = s.id) AS measurements_count "
                   "FROM stations s WHERE 1 = 1")
            parameters = []
            if query.strip():
                text = "%" + query.strip().lower() + "%"
                sql += (" AND (s.name_lower LIKE %s OR LOWER(s.city) LIKE %s "
                        "OR LOWER(s.region) LIKE %s OR s.code LIKE %s)")
                parameters.extend([text, text, text, text])
            sql += " ORDER BY s.city"
            return [self._row_to_station(row) for row in self.db.query(sql, parameters)]
        except AppError:
            raise
        except Exception as error:                       # noqa: BLE001
            raise AppError("Не вдалося отримати перелік метеостанцій.", error)

    def save_station(self, actor, station):
        """Створення або редагування метеостанції."""
        try:
            require_permission(actor, PERMISSION_MANAGE_STATIONS)
            if station is None:
                raise AppError("Не передано дані метеостанції.")
            station.validate()

            duplicate = self.db.query_one(
                "SELECT COUNT(*) AS cnt FROM stations WHERE code = %s AND id <> %s",
                (station.code, station.id or 0))["cnt"]
            if duplicate:
                raise AppError("Станція з кодом «{0}» уже існує.".format(station.code))

            values = (station.code, station.name, station.name.lower(),
                      station.city, station.region, station.latitude,
                      station.longitude, station.altitude,
                      1 if station.is_active else 0)
            if station.id:
                self.db.execute(
                    "UPDATE stations SET code = %s, name = %s, name_lower = %s, "
                    "city = %s, region = %s, latitude = %s, longitude = %s, "
                    "altitude = %s, is_active = %s WHERE id = %s",
                    values + (station.id,))
                action = "змінив"
            else:
                station.id = self.db.execute(
                    "INSERT INTO stations (code, name, name_lower, city, region, "
                    "latitude, longitude, altitude, is_active) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)", values)
                action = "створив"
            self.db.commit()
            self._add_journal(
                "Адміністратор {0} {1} метеостанцію «{2}» ({3})".format(
                    actor.login, action, station.name, station.city))
            return station
        except AppError:
            self._safe_rollback()
            raise
        except ValueError as error:
            self._safe_rollback()
            raise AppError(str(error), error)
        except Exception as error:                       # noqa: BLE001
            self._safe_rollback()
            raise AppError("Не вдалося зберегти метеостанцію.", error)

    def set_station_active(self, actor, station_id, active):
        """Увімкнення або вимкнення метеостанції."""
        try:
            require_permission(actor, PERMISSION_MANAGE_STATIONS)
            station = self.db.query_one(
                "SELECT name, city FROM stations WHERE id = %s", (station_id,))
            if station is None:
                raise AppError("Метеостанцію не знайдено в базі.")
            self.db.execute("UPDATE stations SET is_active = %s WHERE id = %s",
                            (1 if active else 0, station_id))
            self.db.commit()
            self._add_journal(
                "{0} {1} метеостанцію «{2}»".format(
                    actor.login, "увімкнув" if active else "вимкнув",
                    station["name"]))
            return bool(active)
        except AppError:
            self._safe_rollback()
            raise
        except Exception as error:                       # noqa: BLE001
            self._safe_rollback()
            raise AppError("Не вдалося змінити стан метеостанції.", error)

    def delete_station(self, actor, station_id):
        """Видалення станції разом з усіма її вимірюваннями (лише адміністратор)."""
        try:
            require_permission(actor, PERMISSION_MANAGE_USERS)
            station = self.db.query_one(
                "SELECT id, name, city, (SELECT COUNT(*) FROM measurements m "
                "WHERE m.station_id = stations.id) AS cnt "
                "FROM stations WHERE id = %s", (station_id,))
            if station is None:
                raise AppError("Метеостанцію не знайдено в базі.")

            self.db.execute("DELETE FROM stations WHERE id = %s", (station_id,))
            self.db.commit()
            self._add_journal(
                "Адміністратор {0} видалив метеостанцію «{1}» ({2}), "
                "вимірювань: {3}".format(actor.login, station["name"],
                                         station["city"], station["cnt"]))
            return True
        except AppError:
            self._safe_rollback()
            raise
        except Exception as error:                       # noqa: BLE001
            self._safe_rollback()
            raise AppError("Не вдалося видалити метеостанцію.", error)

    # ======================================================================
    # Адміністрування: вимірювання та зведення
    # ======================================================================
    def delete_measurement(self, actor, measurement_id):
        """Видалення запису архіву (модерація даних)."""
        try:
            require_permission(actor, PERMISSION_DELETE_MEASUREMENT)
            row = self.db.query_one(
                "SELECT m.moment, s.city FROM measurements m "
                "JOIN stations s ON s.id = m.station_id WHERE m.id = %s",
                (measurement_id,))
            if row is None:
                raise AppError("Вимірювання не знайдено в базі.")

            self.db.execute("DELETE FROM measurements WHERE id = %s",
                            (measurement_id,))
            self.db.commit()
            self._add_journal("{0} ({1}) видалив вимірювання: {2}, {3}".format(
                actor.full_name, actor.role, row["city"],
                row["moment"].strftime("%d.%m.%Y %H:%M")))
            return True
        except AppError:
            self._safe_rollback()
            raise
        except Exception as error:                       # noqa: BLE001
            self._safe_rollback()
            raise AppError("Не вдалося видалити вимірювання.", error)

    def get_system_summary(self, actor):
        """Зведені показники системи для панелі адміністрування."""
        try:
            require_permission(actor, PERMISSION_ADMIN_PANEL)
            users = self.db.query_one(
                "SELECT COUNT(*) AS total, "
                "SUM(is_blocked = 1) AS blocked, "
                "SUM(role = %s) AS admins, SUM(role = %s) AS meteos, "
                "SUM(role = %s) AS observers FROM users",
                (ROLE_ADMIN, "Метеоролог", ROLE_OBSERVER))
            stations = self.db.query_one(
                "SELECT COUNT(*) AS total, SUM(is_active = 1) AS active "
                "FROM stations")
            measurements = self.db.query_one(
                "SELECT COUNT(*) AS total, MIN(moment) AS first_moment, "
                "MAX(moment) AS last_moment FROM measurements")
            favorites = self.db.query_one("SELECT COUNT(*) AS total FROM favorites")
            journal = self.db.query_one("SELECT COUNT(*) AS total FROM journal")
            return {
                "users_total": int(users["total"] or 0),
                "users_blocked": int(users["blocked"] or 0),
                "admins": int(users["admins"] or 0),
                "meteorologists": int(users["meteos"] or 0),
                "observers": int(users["observers"] or 0),
                "stations_total": int(stations["total"] or 0),
                "stations_active": int(stations["active"] or 0),
                "measurements_total": int(measurements["total"] or 0),
                "first_moment": measurements["first_moment"],
                "last_moment": measurements["last_moment"],
                "favorites_total": int(favorites["total"] or 0),
                "journal_total": int(journal["total"] or 0),
            }
        except AppError:
            raise
        except Exception as error:                       # noqa: BLE001
            raise AppError("Не вдалося обчислити зведення системи.", error)

    # ======================================================================
    # Журнал операцій
    # ======================================================================
    def get_journal(self, actor, query=""):
        """Журнал операцій (доступний метеорологу та адміністратору)."""
        try:
            require_permission(actor, PERMISSION_VIEW_JOURNAL)
            sql = "SELECT moment, record FROM journal"
            parameters = []
            if query.strip():
                sql += " WHERE LOWER(record) LIKE %s"
                parameters.append("%" + query.strip().lower() + "%")
            sql += " ORDER BY id DESC LIMIT 400"
            rows = self.db.query(sql, parameters)
            return ["{0} — {1}".format(
                row["moment"].strftime("%d.%m.%Y %H:%M:%S"), row["record"])
                for row in rows]
        except AppError:
            raise
        except Exception as error:                       # noqa: BLE001
            raise AppError("Не вдалося прочитати журнал операцій.", error)

    def write_journal(self, record):
        """Публічний запис у журнал (використовується сервером)."""
        self._add_journal(record)

    def _add_journal(self, record):
        try:
            self.db.execute(
                "INSERT INTO journal (moment, record) VALUES (%s, %s)",
                (datetime.now(), record))
            self.db.commit()
        except Exception:                                # noqa: BLE001
            pass

    def _safe_rollback(self):
        try:
            self.db.rollback()
        except Exception:                                # noqa: BLE001
            pass

    @staticmethod
    def _period_text(date_from, date_to):
        """Текстовий опис періоду для панелі статистики."""
        left = date_from.strftime("%d.%m.%Y") if date_from else "початок архіву"
        right = date_to.strftime("%d.%m.%Y") if date_to else "сьогодні"
        return "{0} — {1}".format(left, right)

    def close(self):
        """Закриває з'єднання з базою даних."""
        self.db.close()

    # ======================================================================
    # Перетворення рядків бази даних у моделі
    # ======================================================================
    @staticmethod
    def _row_to_user(row):
        return User(row["id"], row["full_name"], row["email"], row["phone"],
                    row["login"], row["password"], row["role"],
                    bool(row.get("is_blocked", False)),
                    row.get("created_at"))

    @staticmethod
    def _row_to_station(row):
        station = Station(row["id"], row["code"], row["name"], row["city"],
                          row["region"], float(row["latitude"]),
                          float(row["longitude"]), int(row["altitude"]),
                          bool(row["is_active"]))
        station.measurements_count = int(row.get("measurements_count") or 0)
        return station

    @staticmethod
    def _row_to_measurement(row):
        station = Station(
            row["station_id"], row["station_code"], row["station_name"],
            row["station_city"], row["station_region"],
            float(row["station_latitude"]), float(row["station_longitude"]),
            int(row["station_altitude"]), bool(row["station_active"]))
        return Measurement(
            row["id"], station, row["moment"], float(row["temperature"]),
            int(row["humidity"]), float(row["pressure"]),
            float(row["wind_speed"]), row["wind_direction"],
            float(row["precipitation"]), row["sky"], row["observer"])
