# -*- coding: utf-8 -*-
"""
server.py — консольна серверна частина (лабораторна робота № 3, варіант 17).

Сервер приймає TCP-з'єднання від клієнтської частини, розбирає повідомлення
протоколу (protocol.py), виконує операції з базою даних MySQL через
DataService та повертає результат. Кожен запит і відповідь друкується в
консоль і дописується у файл logs/server.log — це журнал обміну, який
використовується у звіті лабораторної роботи.

Запуск:
    python server.py                 # 127.0.0.1:5050, база weather_lab
    python server.py --reset         # перестворити базу й початкові дані
    python server.py --port 5060 --database weather_test
"""
import argparse
import os
import secrets
import socket
import sys
import threading
import traceback
from datetime import date, datetime

from database import DEFAULT_DATABASE
from protocol import (DEFAULT_HOST, DEFAULT_PORT, PROTOCOL_VERSION,
                      ProtocolError, decode_message, encode_message,
                      error_response, measurement_from_dict, ok_response,
                      station_from_dict, station_to_dict, statistics_to_dict,
                      user_from_dict, user_to_dict, measurement_to_dict)
from services import AppError, DataService, require_permission
from models import (PERMISSION_ADD_MEASUREMENT, PERMISSION_ADMIN_PANEL,
                    PERMISSION_DELETE_MEASUREMENT, PERMISSION_MANAGE_STATIONS,
                    PERMISSION_MANAGE_USERS, PERMISSION_VIEW_ARCHIVE,
                    PERMISSION_VIEW_JOURNAL, PERMISSION_VIEW_SERVER_LOG)

LOG_DIRECTORY = "logs"
SERVER_LOG_NAME = "server.log"

PUBLIC_METHODS = ("ping", "login", "register", "server_info", "logout")


class WeatherTCPServer:
    """Багатопоточний TCP-сервер системи моніторингу погоди."""

    def __init__(self, host=DEFAULT_HOST, port=DEFAULT_PORT, database=None,
                 reset=False):
        self.host = host
        self.port = int(port)
        self.database = database or DEFAULT_DATABASE
        self.reset = reset
        self.sessions = {}                 # token -> user_id
        self._sessions_lock = threading.Lock()
        self._stop = threading.Event()
        self._socket = None
        self._threads = []
        self.log_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), LOG_DIRECTORY,
            SERVER_LOG_NAME)
        os.makedirs(os.path.dirname(self.log_path), exist_ok=True)
        self._log_lock = threading.Lock()

    # ==================================================================
    # Журналювання
    # ==================================================================
    def log(self, text):
        """Друкує рядок у консоль і дописує його у файл журналу сервера."""
        stamp = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
        line = "[{0}] {1}".format(stamp, text)
        with self._log_lock:
            try:
                print(line, flush=True)
            except UnicodeEncodeError:
                print(line.encode("utf-8", "replace").decode("utf-8"),
                      flush=True)
            try:
                with open(self.log_path, "a", encoding="utf-8") as stream:
                    stream.write(line + "\n")
            except OSError:
                pass

    # ==================================================================
    # Життєвий цикл
    # ==================================================================
    def bind(self):
        """Готує базу даних і створює слухаючий сокет (порт 0 — вільний)."""
        self._prepare_database()
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._socket.bind((self.host, self.port))
        self._socket.listen(16)
        self.port = self._socket.getsockname()[1]
        return self.port

    def _prepare_database(self):
        """Створює схему й початкові дані до прийому першого клієнта."""
        bootstrap = DataService(self.database, self.reset)
        bootstrap.close()
        self.reset = False

    def start_background(self):
        """Запускає сервер у фоновому потоці (використовується тестами)."""
        self.bind()
        thread = threading.Thread(target=self._accept_loop, daemon=True)
        thread.start()
        self._threads.append(thread)
        return self.port

    def serve_forever(self):
        """Блокує потік і обслуговує клієнтів до зупинки сервера."""
        if self._socket is None:
            self.bind()
        self._banner()
        self._accept_loop()

    def _banner(self):
        self.log("=" * 70)
        self.log(" СЕРВЕР СИСТЕМИ МОНІТОРИНГУ ТА ВЕДЕННЯ ІСТОРІЇ ПОГОДИ")
        self.log(" Варіант 17 · протокол TCP · база даних MySQL «{0}»".format(
            self.database))
        self.log(" Адреса: {0}:{1} · журнал: {2}".format(
            self.host, self.port, self.log_path))
        self.log("=" * 70)

    def _accept_loop(self):
        while not self._stop.is_set():
            try:
                connection, address = self._socket.accept()
            except OSError:
                break
            self.log("КЛІЄНТ {0}:{1} підключився".format(*address))
            thread = threading.Thread(target=self._serve_client,
                                      args=(connection, address), daemon=True)
            thread.start()
            self._threads.append(thread)

    def shutdown(self):
        """Зупиняє сервер і закриває сокет."""
        self._stop.set()
        try:
            if self._socket is not None:
                self._socket.close()
        except OSError:
            pass
        self.log("Сервер зупинено")

    # ==================================================================
    # Обслуговування одного клієнта
    # ==================================================================
    def _serve_client(self, connection, address):
        service = None
        try:
            service = DataService(self.database, self.reset)
            self.reset = False          # початкові дані створюються один раз
            stream = connection.makefile("rwb")
            while not self._stop.is_set():
                raw = stream.readline()
                if not raw:
                    break
                response = self._handle_line(raw, service, address)
                stream.write(encode_message(response))
                stream.flush()
        except Exception as error:                       # noqa: BLE001
            self.log("ПОМИЛКА з'єднання {0}:{1}: {2}".format(
                address[0], address[1], error))
        finally:
            try:
                if service is not None:
                    service.close()
            except Exception:                            # noqa: BLE001
                pass
            try:
                connection.close()
            except OSError:
                pass
            self.log("КЛІЄНТ {0}:{1} відключився".format(*address))

    def _handle_line(self, raw, service, address):
        """Розбирає запит, виконує метод і формує відповідь."""
        request_id = 0
        try:
            request = decode_message(raw)
            if request is None:
                return error_response(0, "Порожнє повідомлення.")
            request_id = int(request.get("id") or 0)
            if int(request.get("v") or 0) != PROTOCOL_VERSION:
                raise AppError("Непідтримувана версія протоколу.")

            method = request.get("method") or ""
            params = request.get("params") or {}
            token = request.get("token")
            self.log("→ #{0} {1} {2} ({3}:{4})".format(
                request_id, method, self._mask(params), address[0], address[1]))

            actor = self._resolve_actor(service, token, method)
            result = self._dispatch(service, method, params, actor, token)
            self.log("← #{0} OK  {1}".format(
                request_id, self._summarize(method, result)))
            return ok_response(request_id, result)
        except AppError as error:
            self.log("← #{0} ВІДМОВА  {1}".format(request_id, error))
            return error_response(request_id, str(error))
        except ProtocolError as error:
            self.log("← #{0} ФОРМАТ  {1}".format(request_id, error))
            return error_response(
                request_id, "Порушено формат повідомлення: {0}".format(error))
        except Exception as error:                       # noqa: BLE001
            self.log("← #{0} ПОМИЛКА  {1}".format(request_id, error))
            traceback.print_exc()
            return error_response(request_id,
                                  "Внутрішня помилка сервера: {0}".format(error))

    @staticmethod
    def _mask(params):
        """Ховає пароль у журналі обміну."""
        if not isinstance(params, dict):
            return "{...}"
        safe = {}
        for key, value in params.items():
            if key.lower() == "password" or key == "new_password":
                safe[key] = "••••••"
            elif isinstance(value, dict):
                inner = {}
                for inner_key, inner_value in value.items():
                    inner[inner_key] = "••••••" if inner_key == "password" \
                        else inner_value
                safe[key] = inner
            else:
                safe[key] = value
        text = str(safe)
        return text if len(text) <= 220 else text[:217] + "…}"

    def _resolve_actor(self, service, token, method):
        """Визначає користувача за токеном сеансу."""
        if method in PUBLIC_METHODS:
            return None
        with self._sessions_lock:
            user_id = self.sessions.get(token)
        if not user_id:
            raise AppError("Сеанс недійсний. Увійдіть у систему повторно.")
        actor = service.get_user_by_id(user_id)
        if actor is None:
            with self._sessions_lock:
                self.sessions.pop(token, None)
            raise AppError("Обліковий запис не знайдено.")
        if actor.is_blocked:
            raise AppError("Обліковий запис заблоковано адміністратором.")
        return actor

    # ==================================================================
    # Маршрутизація методів
    # ==================================================================
    def _dispatch(self, service, method, params, actor, token):
        # ---------- публічні ----------
        if method == "ping":
            return {"pong": True, "server": "weather-17",
                    "protocol": PROTOCOL_VERSION}
        if method == "server_info":
            return {"database": self.database, "host": self.host,
                    "port": self.port}
        if method == "login":
            user = service.login(params.get("login", ""),
                                 params.get("password", ""))
            new_token = secrets.token_hex(12)
            with self._sessions_lock:
                self.sessions[new_token] = user.id
            service.write_journal("Сеанс TCP відкрито: {0} ({1})".format(
                user.login, user.role))
            return {"token": new_token, "user": user_to_dict(user)}
        if method == "register":
            created = service.register(user_from_dict(params.get("user") or {}))
            return {"user": user_to_dict(created)}
        if method == "logout":
            with self._sessions_lock:
                user_id = self.sessions.pop(token, None)
            if user_id:
                user = service.get_user_by_id(user_id)
                service.write_journal("Сеанс TCP закрито: {0}".format(
                    user.login if user else user_id))
            return {"closed": True}

        if actor is None:
            raise AppError("Потрібна авторизація в системі.")

        # ---------- архів погоди ----------
        if method == "get_regions":
            require_permission(actor, PERMISSION_VIEW_ARCHIVE)
            return service.get_regions()
        if method == "get_stations":
            require_permission(actor, PERMISSION_VIEW_ARCHIVE)
            stations = service.get_stations(
                params.get("query", ""), params.get("region", ""),
                bool(params.get("only_active")))
            return [station_to_dict(station) for station in stations]
        if method == "get_station":
            require_permission(actor, PERMISSION_VIEW_ARCHIVE)
            return station_to_dict(service.get_station(params.get("station_id")))
        if method == "get_station_options":
            require_permission(actor, PERMISSION_VIEW_ARCHIVE)
            return service.get_station_options()
        if method == "latest_measurement":
            require_permission(actor, PERMISSION_VIEW_ARCHIVE)
            latest = service.latest_measurement(params.get("station_id"))
            return measurement_to_dict(latest) if latest else None
        if method == "search_measurements":
            require_permission(actor, PERMISSION_VIEW_ARCHIVE)
            rows = service.search_measurements(
                query=params.get("query", ""),
                station_id=params.get("station_id"),
                date_from=self._parse_date(params.get("date_from")),
                date_to=self._parse_date(params.get("date_to")),
                only_warnings=bool(params.get("only_warnings")),
                observer=params.get("observer"),
                limit=params.get("limit"))
            return [measurement_to_dict(row) for row in rows]
        if method == "get_statistics":
            require_permission(actor, PERMISSION_VIEW_ARCHIVE)
            statistics = service.get_statistics(
                station_id=params.get("station_id"),
                date_from=self._parse_date(params.get("date_from")),
                date_to=self._parse_date(params.get("date_to")),
                query=params.get("query", ""))
            return statistics_to_dict(statistics)
        if method == "add_measurement":
            require_permission(actor, PERMISSION_ADD_MEASUREMENT)
            measurement = measurement_from_dict(params.get("measurement") or {})
            saved = service.add_measurement(measurement, actor)
            return {"measurement": measurement_to_dict(saved)}
        if method == "get_favorites":
            require_permission(actor, PERMISSION_VIEW_ARCHIVE)
            return [station_to_dict(station)
                    for station in service.get_favorites(actor.id)]
        if method == "toggle_favorite":
            require_permission(actor, PERMISSION_VIEW_ARCHIVE)
            station = service.get_station(params.get("station_id"))
            added = service.toggle_favorite(actor.id, station)
            return {"added": added}

        # ---------- журнали ----------
        if method == "get_journal":
            require_permission(actor, PERMISSION_VIEW_JOURNAL)
            return service.get_journal(actor, params.get("query", ""))
        if method == "get_server_log":
            require_permission(actor, PERMISSION_VIEW_SERVER_LOG)
            return self.read_server_log(int(params.get("limit") or 120))

        # ---------- адміністрування ----------
        if method == "get_users":
            require_permission(actor, PERMISSION_MANAGE_USERS)
            users = service.get_users(actor, params.get("query", ""),
                                      params.get("role"))
            return [user_to_dict(user) for user in users]
        if method == "create_user":
            require_permission(actor, PERMISSION_MANAGE_USERS)
            user = user_from_dict(params.get("user") or {})
            created = service.create_user(actor, user,
                                          params.get("password"))
            return {"user": user_to_dict(created)}
        if method == "update_user":
            require_permission(actor, PERMISSION_MANAGE_USERS)
            user = user_from_dict(params.get("user") or {})
            updated = service.update_user(actor, user)
            return {"user": user_to_dict(updated)}
        if method == "set_user_blocked":
            require_permission(actor, PERMISSION_MANAGE_USERS)
            return {"blocked": service.set_user_blocked(
                actor, params.get("user_id"), bool(params.get("blocked")))}
        if method == "reset_password":
            require_permission(actor, PERMISSION_MANAGE_USERS)
            return {"updated": service.reset_password(
                actor, params.get("user_id"), params.get("password", ""))}
        if method == "delete_user":
            require_permission(actor, PERMISSION_MANAGE_USERS)
            return {"deleted": service.delete_user(actor, params.get("user_id"))}
        if method == "get_stations_admin":
            require_permission(actor, PERMISSION_MANAGE_STATIONS)
            stations = service.get_stations_admin(actor, params.get("query", ""))
            return [station_to_dict(station) for station in stations]
        if method == "save_station":
            require_permission(actor, PERMISSION_MANAGE_STATIONS)
            station = station_from_dict(params.get("station") or {})
            saved = service.save_station(actor, station)
            return {"station": station_to_dict(saved)}
        if method == "set_station_active":
            require_permission(actor, PERMISSION_MANAGE_STATIONS)
            return {"active": service.set_station_active(
                actor, params.get("station_id"), bool(params.get("active")))}
        if method == "delete_station":
            require_permission(actor, PERMISSION_MANAGE_USERS)
            return {"deleted": service.delete_station(actor,
                                                      params.get("station_id"))}
        if method == "delete_measurement":
            require_permission(actor, PERMISSION_DELETE_MEASUREMENT)
            return {"deleted": service.delete_measurement(
                actor, params.get("measurement_id"))}
        if method == "get_system_summary":
            require_permission(actor, PERMISSION_ADMIN_PANEL)
            summary = service.get_system_summary(actor)
            summary["first_moment"] = self._iso(summary.get("first_moment"))
            summary["last_moment"] = self._iso(summary.get("last_moment"))
            return summary

        raise AppError("Невідомий метод «{0}».".format(method))

    # ==================================================================
    # Допоміжні
    # ==================================================================
    @staticmethod
    def _parse_date(value):
        if not value:
            return None
        if isinstance(value, date):
            return value
        return datetime.strptime(str(value), "%Y-%m-%d").date()

    @staticmethod
    def _iso(value):
        return value.isoformat() if hasattr(value, "isoformat") else None

    @staticmethod
    def _summarize(method, result):
        """Короткий опис результату для журналу обміну."""
        if isinstance(result, list):
            return "рядків: {0}".format(len(result))
        if method in ("login",) and isinstance(result, dict):
            user = result.get("user") or {}
            return "користувач {0} ({1}), токен {2}…".format(
                user.get("login"), user.get("role"),
                str(result.get("token"))[:8])
        if method == "add_measurement":
            item = (result or {}).get("measurement") or {}
            station = item.get("station") or {}
            return "збережено вимірювання id={0} ({1}, {2})".format(
                item.get("id"), station.get("city"), item.get("moment"))
        if method == "search_measurements":
            return "рядків: {0}".format(len(result or []))
        if method == "get_system_summary":
            return "користувачів: {0}, станцій: {1}, вимірювань: {2}".format(
                result.get("users_total"), result.get("stations_total"),
                result.get("measurements_total"))
        if isinstance(result, dict):
            return ", ".join("{0}={1}".format(key, value)
                             for key, value in list(result.items())[:3])
        return str(result)[:120]

    def read_server_log(self, limit=120):
        """Останні рядки журналу сервера (для панелі адміністрування)."""
        try:
            with open(self.log_path, "r", encoding="utf-8") as stream:
                lines = stream.readlines()
            return [line.rstrip("\n") for line in lines[-max(1, limit):]]
        except OSError as error:
            return ["Журнал сервера недоступний: {0}".format(error)]


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="TCP-сервер системи моніторингу та ведення історії погоди")
    parser.add_argument("--host", default=DEFAULT_HOST, help="адреса сервера")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT,
                        help="порт сервера (за замовчанням 5050)")
    parser.add_argument("--database", default=DEFAULT_DATABASE,
                        help="назва бази даних MySQL")
    parser.add_argument("--reset", action="store_true",
                        help="перестворити таблиці й початкові дані")
    arguments = parser.parse_args(argv)

    if os.name == "nt":
        os.system("chcp 65001 >nul")     # коректний вивід українських літер

    server = WeatherTCPServer(arguments.host, arguments.port,
                              arguments.database, arguments.reset)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nОтримано сигнал завершення.")
    finally:
        server.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
