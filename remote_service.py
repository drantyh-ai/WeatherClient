# -*- coding: utf-8 -*-
"""
remote_service.py — клієнтська частина, що працює через TCP (лабораторна № 3).

RemoteService повторює інтерфейс DataService, але не підключається до MySQL:
кожен виклик перетворюється на запит протоколу (protocol.py), надсилається
консольному серверу (server.py) і повертає моделі даних клієнтській частині.
Сеанс користувача на сервері позначається токеном, який видається під час входу.
"""
import socket
import threading

import report
from protocol import (DEFAULT_HOST, DEFAULT_PORT, ProtocolError, decode_message,
                      encode_message, make_request, measurement_from_dict,
                      station_from_dict, station_to_dict, statistics_from_dict,
                      user_from_dict, user_to_dict)
from services import AppError

CONNECTION_HINT = ("Перевірте, що консольний сервер запущено: python server.py "
                   "(адреса {0}:{1}).")


class RemoteService:
    """Проксі сервісу даних: усі операції виконуються на TCP-сервері."""

    def __init__(self, host=DEFAULT_HOST, port=DEFAULT_PORT, timeout=8.0):
        self.host = host
        self.port = int(port)
        self.timeout = timeout
        self.token = None
        self._socket = None
        self._stream = None
        self._lock = threading.Lock()
        self._request_id = 0

    # ==================================================================
    # Транспорт
    # ==================================================================
    def connect(self):
        """Встановлює TCP-з'єднання із сервером."""
        with self._lock:
            self._connect_locked()

    def _connect_locked(self):
        try:
            self._socket = socket.create_connection((self.host, self.port),
                                                    self.timeout)
            self._socket.settimeout(self.timeout)
            self._stream = self._socket.makefile("rwb")
        except OSError as error:
            self._close_locked()
            raise AppError("Немає зв'язку з сервером. {0} Причина: {1}".format(
                CONNECTION_HINT.format(self.host, self.port), error), error)

    def _close_locked(self):
        for target in (self._stream, self._socket):
            try:
                if target is not None:
                    target.close()
            except OSError:
                pass
        self._stream = None
        self._socket = None

    def close(self):
        try:
            if self.token:
                self._call("logout")
        except AppError:
            pass
        with self._lock:
            self._close_locked()
        self.token = None

    def _call(self, method, params=None):
        """Надсилає запит і повертає поле result відповіді."""
        with self._lock:
            if self._stream is None:
                self._connect_locked()

            self._request_id += 1
            request = make_request(method, params or {}, self.token,
                                   self._request_id)
            try:
                self._stream.write(encode_message(request))
                self._stream.flush()
                raw = self._stream.readline()
            except (OSError, ValueError) as error:
                self._close_locked()
                raise AppError("Зв'язок із сервером втрачено. {0} Причина: {1}".format(
                    CONNECTION_HINT.format(self.host, self.port), error), error)

            if not raw:
                self._close_locked()
                raise AppError("Сервер закрив з'єднання. Запустіть його повторно "
                               "командою python server.py.")

            try:
                response = decode_message(raw)
            except ProtocolError as error:
                raise AppError("Некоректна відповідь сервера: {0}".format(error), error)

            if response.get("id") != request["id"]:
                raise AppError("Порушено порядок відповідей протоколу.")
            if not response.get("ok"):
                raise AppError(response.get("error") or "Невідома помилка сервера.")
            return response.get("result")

    def ping(self):
        """Перевіряє доступність сервера."""
        try:
            return self._call("ping")
        except AppError:
            raise
        except Exception as error:                       # noqa: BLE001
            raise AppError("Сервер не відповідає. {0}".format(
                CONNECTION_HINT.format(self.host, self.port)), error)

    # ==================================================================
    # Користувачі та сеанс
    # ==================================================================
    def login(self, login, password):
        result = self._call("login", {"login": login, "password": password})
        self.token = result.get("token")
        return user_from_dict(result.get("user") or {})

    def register(self, user):
        result = self._call("register", {"user": user_to_dict(user, True)})
        return user_from_dict(result.get("user") or {})

    def logout(self):
        try:
            self._call("logout")
        except AppError:
            pass
        self.token = None

    # ==================================================================
    # Архів погоди
    # ==================================================================
    def get_regions(self):
        return list(self._call("get_regions") or [])

    def get_stations(self, query="", region="", only_active=False):
        result = self._call("get_stations", {
            "query": query, "region": region, "only_active": only_active})
        return [station_from_dict(item) for item in result or []]

    def get_station(self, station_id):
        return station_from_dict(self._call("get_station",
                                            {"station_id": station_id}) or {})

    def get_station_options(self):
        return list(self._call("get_station_options") or [])

    def latest_measurement(self, station_id):
        result = self._call("latest_measurement", {"station_id": station_id})
        return measurement_from_dict(result) if result else None

    def search_measurements(self, query="", station_id=None, date_from=None,
                            date_to=None, only_warnings=False, observer=None,
                            limit=None):
        result = self._call("search_measurements", {
            "query": query,
            "station_id": station_id,
            "date_from": date_from.isoformat() if date_from else None,
            "date_to": date_to.isoformat() if date_to else None,
            "only_warnings": bool(only_warnings),
            "observer": observer,
            "limit": limit,
        })
        return [measurement_from_dict(item) for item in result or []]

    def add_measurement(self, measurement, user=None):
        """Зберігає вимірювання; автор визначається сеансом на сервері."""
        result = self._call("add_measurement", {
            "measurement": {
                "station": station_to_dict(measurement.station),
                "moment": measurement.moment.isoformat(),
                "temperature": measurement.temperature,
                "humidity": measurement.humidity,
                "pressure": measurement.pressure,
                "wind_speed": measurement.wind_speed,
                "wind_direction": measurement.wind_direction,
                "precipitation": measurement.precipitation,
                "sky": measurement.sky,
                "observer": measurement.observer,
            }})
        saved = measurement_from_dict((result or {}).get("measurement") or {})
        measurement.id = saved.id
        return saved

    def get_statistics(self, station_id=None, date_from=None, date_to=None,
                       query=""):
        result = self._call("get_statistics", {
            "station_id": station_id,
            "date_from": date_from.isoformat() if date_from else None,
            "date_to": date_to.isoformat() if date_to else None,
            "query": query,
        })
        return statistics_from_dict(result)

    def export_csv(self, path, measurements):
        """Експорт виконується на клієнті: у звіті немає даних інших сеансів."""
        try:
            return report.write_csv(path, measurements)
        except ValueError as error:
            raise AppError(str(error), error)
        except OSError as error:
            raise AppError("Не вдалося записати файл звіту: {0}".format(error), error)

    # ==================================================================
    # Улюблені станції
    # ==================================================================
    def get_favorites(self, user_id=None):
        return [station_from_dict(item)
                for item in self._call("get_favorites") or []]

    def toggle_favorite(self, user_id, station):
        if station is None or not station.id:
            raise AppError("Не обрано метеостанцію.")
        result = self._call("toggle_favorite", {"station_id": station.id})
        return bool((result or {}).get("added"))

    # ==================================================================
    # Журнали
    # ==================================================================
    def get_journal(self, query=""):
        return list(self._call("get_journal", {"query": query}) or [])

    def get_server_log(self, limit=120):
        return list(self._call("get_server_log", {"limit": limit}) or [])

    # ==================================================================
    # Адміністрування
    # ==================================================================
    def get_users(self, query="", role=None):
        result = self._call("get_users", {"query": query, "role": role})
        return [user_from_dict(item) for item in result or []]

    def create_user(self, user, password=None):
        result = self._call("create_user", {
            "user": user_to_dict(user, True),
            "password": password or user.password})
        return user_from_dict((result or {}).get("user") or {})

    def update_user(self, user):
        result = self._call("update_user", {"user": user_to_dict(user)})
        return user_from_dict((result or {}).get("user") or {})

    def set_user_blocked(self, user_id, blocked):
        result = self._call("set_user_blocked", {
            "user_id": user_id, "blocked": bool(blocked)})
        return bool((result or {}).get("blocked"))

    def reset_password(self, user_id, password):
        return bool((self._call("reset_password", {
            "user_id": user_id, "password": password}) or {}).get("updated"))

    def delete_user(self, user_id):
        return bool((self._call("delete_user",
                                {"user_id": user_id}) or {}).get("deleted"))

    def get_stations_admin(self, query=""):
        result = self._call("get_stations_admin", {"query": query})
        return [station_from_dict(item) for item in result or []]

    def save_station(self, station):
        result = self._call("save_station", {"station": station_to_dict(station)})
        return station_from_dict((result or {}).get("station") or {})

    def set_station_active(self, station_id, active):
        return bool((self._call("set_station_active", {
            "station_id": station_id, "active": bool(active)}) or {}).get("active"))

    def delete_station(self, station_id):
        return bool((self._call("delete_station",
                                {"station_id": station_id}) or {}).get("deleted"))

    def delete_measurement(self, measurement_id):
        return bool((self._call("delete_measurement", {
            "measurement_id": measurement_id}) or {}).get("deleted"))

    def get_system_summary(self):
        return dict(self._call("get_system_summary") or {})
