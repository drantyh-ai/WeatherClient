# -*- coding: utf-8 -*-
"""
selftest_tcp.py — наскрізна самоперевірка клієнт-серверної взаємодії (ЛР 3).

Запуск (сервер MySQL має бути запущено):
    python selftest_tcp.py

Тест піднімає справжній WeatherTCPServer на вільному порту з тестовою базою
weather_test, підключається до нього трьома клієнтами RemoteService (різні
ролі) і перевіряє: рукостискання протоколу, авторизацію за токеном, спільний
доступ до бази, перевірку прав на сервері, адміністрування, журнали та
обробку некоректних повідомлень.
"""
import json
import os
import socket
import sys
from datetime import datetime, timedelta

from database import STATIONS, TEST_DATABASE, USERS
from models import (ROLE_ADMIN, ROLE_METEOROLOGIST, ROLE_OBSERVER, Measurement,
                    Station, User)
from protocol import PROTOCOL_VERSION, decode_message, encode_message
from remote_service import RemoteService
from server import WeatherTCPServer
from services import AppError

SERVER_LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs",
                          "server.log")


def check(title, condition, details=""):
    """Друкує результат однієї перевірки."""
    mark = "OK  " if condition else "ЗБІЙ"
    line = "  [{0}] {1}".format(mark, title)
    if details:
        line += " — {0}".format(details)
    print(line)
    return condition


class RawClient:
    """Клієнт «сирого» TCP, який дозволяє надсилати будь-які байти протоколу."""

    def __init__(self, port):
        self.socket = socket.create_connection(("127.0.0.1", port), timeout=5)
        self.socket.settimeout(5)
        self.stream = self.socket.makefile("rwb")

    def send_raw(self, payload):
        self.stream.write(payload)
        self.stream.flush()
        return decode_message(self.stream.readline())

    def request(self, method, params=None, token=None, request_id=1,
                version=PROTOCOL_VERSION):
        message = {"v": version, "id": request_id, "method": method,
                   "params": params or {}}
        if token:
            message["token"] = token
        return self.send_raw(encode_message(message))

    def close(self):
        try:
            self.stream.close()
            self.socket.close()
        except OSError:
            pass


def main():
    print("Наскрізна перевірка клієнт-серверної частини (варіант 17)")
    print("Транспорт: TCP, протокол: JSON-рядки, база: MySQL «{0}»\n".format(
        TEST_DATABASE))

    log_start = os.path.getsize(SERVER_LOG) if os.path.exists(SERVER_LOG) else 0
    server = WeatherTCPServer(host="127.0.0.1", port=0,
                              database=TEST_DATABASE, reset=True)
    port = server.start_background()
    print("Сервер слухає 127.0.0.1:{0}\n".format(port))

    results = []
    observer = RemoteService("127.0.0.1", port)
    meteor = RemoteService("127.0.0.1", port)
    admin = RemoteService("127.0.0.1", port)
    probe = RemoteService("127.0.0.1", port)
    raw = RawClient(port)

    try:
        # 1. Публічні методи й авторизація ------------------------------
        pong = observer.ping()
        results.append(check("Перевірка зв'язку (ping) без входу",
                             pong.get("pong") is True
                             and pong.get("protocol") == PROTOCOL_VERSION,
                             "сервер: {0}, протокол v{1}".format(
                                 pong.get("server"), pong.get("protocol"))))

        info = observer._call("server_info")
        results.append(check("Відомості про сервер (server_info)",
                             info.get("database") == TEST_DATABASE
                             and info.get("port") == port,
                             "база: {0}, порт: {1}".format(
                                 info.get("database"), info.get("port"))))

        try:
            observer.get_stations()
            results.append(check("Захищений метод без входу", False,
                                 "помилку не виявлено"))
        except AppError as error:
            results.append(check("Захищений метод без входу", True, str(error)))

        try:
            observer.login("observer", "wrong")
            results.append(check("Вхід із неправильним паролем через TCP", False,
                                 "помилку не виявлено"))
        except AppError as error:
            results.append(check("Вхід із неправильним паролем через TCP", True,
                                 str(error)))

        user = observer.login("observer", "123456")
        results.append(check("Вхід через TCP і видача токена",
                             user.role == ROLE_OBSERVER and bool(observer.token),
                             "токен: {0}…".format((observer.token or "")[:10])))

        # 2. Читання архіву через протокол -------------------------------
        stations = observer.get_stations()
        results.append(check("Перелік станцій через TCP",
                             len(stations) == len(STATIONS),
                             "станцій: {0}".format(len(stations))))

        rows = observer.search_measurements(limit=10)
        results.append(check("Пошук вимірювань через TCP",
                             len(rows) == 10
                             and all(rows[i].moment >= rows[i + 1].moment
                                     for i in range(len(rows) - 1)),
                             "отримано: {0}, найсвіжіше: {1}".format(
                                 len(rows), rows[0].moment_text)))

        statistics = observer.get_statistics(station_id=stations[0].id)
        results.append(check("Статистика через TCP", statistics.count > 0,
                             "вимірювань: {0}, середня: {1:+.1f} °C".format(
                                 statistics.count, statistics.avg_temperature)))

        # 3. Запис даних: один сервер — спільна база ---------------------
        station = observer.get_station(stations[0].id)
        moment = (datetime.now() - timedelta(hours=1)).replace(
            minute=11, second=0, microsecond=0)
        try:
            observer.add_measurement(Measurement(
                station=station, moment=moment, temperature=16.4, humidity=68,
                pressure=1009.2, wind_speed=4.1, wind_direction="Зх",
                precipitation=0.2, sky="Хмарно з проясненнями"))
            results.append(check("Спостерігач не додає вимірювання через TCP",
                                 False, "помилку не виявлено"))
        except AppError as error:
            results.append(check("Спостерігач не додає вимірювання через TCP",
                                 True, str(error)))

        meteor_user = meteor.login("meteor", "admin123")
        saved = meteor.add_measurement(Measurement(
            station=station, moment=moment, temperature=16.4, humidity=68,
            pressure=1009.2, wind_speed=4.1, wind_direction="Зх",
            precipitation=0.2, sky="Хмарно з проясненнями"))
        results.append(check("Додавання вимірювання через TCP", saved.id > 0,
                             "id={0}, {1}".format(saved.id, saved.moment_text)))
        results.append(check("Автор запису визначений сеансом сервера",
                             saved.observer == meteor_user.full_name,
                             saved.observer))

        try:
            meteor.add_measurement(Measurement(
                station=station, moment=moment, temperature=16.4, humidity=68,
                pressure=1009.2, wind_speed=4.1, wind_direction="Зх",
                precipitation=0.2, sky="Хмарно з проясненнями"))
            results.append(check("Повтор запису відхилено сервером", False,
                                 "помилку не виявлено"))
        except AppError as error:
            results.append(check("Повтор запису відхилено сервером", True,
                                 str(error)))

        shared = meteor.search_measurements(station_id=station.id,
                                            date_from=moment.date(),
                                            date_to=moment.date())
        results.append(check("Другий клієнт бачить запис першого",
                             any(item.id == saved.id for item in shared),
                             "за {0}: {1} вимірювань".format(
                                 moment.strftime("%d.%m.%Y"), len(shared))))

        # 4. Права ролей на сервері --------------------------------------
        try:
            observer.get_users()
            results.append(check("Спостерігач не читає користувачів через TCP",
                                 False, "помилку не виявлено"))
        except AppError as error:
            results.append(check("Спостерігач не читає користувачів через TCP",
                                 True, str(error)))

        try:
            observer.get_journal()
            results.append(check("Спостерігач не читає журнал через TCP", False,
                                 "помилку не виявлено"))
        except AppError as error:
            results.append(check("Спостерігач не читає журнал через TCP", True,
                                 str(error)))

        try:
            meteor.get_journal()
            results.append(check("Метеоролог не читає журнал через TCP", False,
                                 "помилку не виявлено"))
        except AppError as error:
            results.append(check("Метеоролог не читає журнал через TCP", True,
                                 str(error)))

        try:
            observer.delete_measurement(saved.id)
            results.append(check("Спостерігач не видаляє вимірювання", False,
                                 "помилку не виявлено"))
        except AppError as error:
            results.append(check("Спостерігач не видаляє вимірювання", True,
                                 str(error)))

        results.append(check("Метеоролог видаляє вимірювання (модерація)",
                             meteor.delete_measurement(saved.id)
                             and not any(item.id == saved.id
                                         for item in meteor.search_measurements(
                                             station_id=station.id,
                                             date_from=moment.date(),
                                             date_to=moment.date())),
                             "запис id={0} видалено".format(saved.id)))

        # 5. Адміністрування через TCP -----------------------------------
        admin_user = admin.login("admin", "admin123")
        results.append(check("Вхід адміністратора через TCP",
                             admin_user.role == ROLE_ADMIN,
                             "роль: {0}".format(admin_user.role)))

        users = admin.get_users()
        results.append(check("Адміністратор читає користувачів",
                             len(users) == len(USERS),
                             "користувачів: {0}".format(len(users))))

        journal = admin.get_journal()
        results.append(check("Адміністратор читає журнал операцій",
                             len(journal) >= 5
                             and any("Сеанс TCP відкрито" in line
                                     for line in journal),
                             "записів: {0}".format(len(journal))))

        created = admin.create_user(User(
            full_name="Тест Протокол", email="tcp@example.com",
            phone="+380671230000", login="tcp_user", password="tcpPass1",
            role=ROLE_METEOROLOGIST), password="tcpPass1")
        results.append(check("Створення користувача через TCP", created.id > 0,
                             "{0} · {1}".format(created.login, created.role)))

        admin.set_user_blocked(created.id, True)
        try:
            probe.login("tcp_user", "tcpPass1")
            results.append(check("Заблокований користувач не входить через TCP",
                                 False, "помилку не виявлено"))
        except AppError as error:
            results.append(check("Заблокований користувач не входить через TCP",
                                 True, str(error)))

        admin.set_user_blocked(created.id, False)
        results.append(check("Розблокування та повторний вхід",
                             probe.login("tcp_user", "tcpPass1").id == created.id,
                             "вхід поновлено"))

        results.append(check("Видалення користувача через TCP",
                             admin.delete_user(created.id)
                             and len(admin.get_users()) == len(USERS),
                             "залишилось: {0}".format(len(admin.get_users()))))

        test_station = admin.save_station(Station(
            code="TCP1", name="Тестова станція протоколу", city="Протокольне",
            region="Львівська", latitude=49.81, longitude=23.98, altitude=280))
        results.append(check("Створення станції через TCP", test_station.id > 0,
                             "{0} · {1}".format(test_station.name,
                                                test_station.code)))

        try:
            meteor.get_stations_admin()
            results.append(check("Метеоролог не має доступу до станцій "
                                 "через TCP", False, "помилку не виявлено"))
        except AppError as error:
            results.append(check("Метеоролог не має доступу до станцій "
                                 "через TCP", True, str(error)))

        results.append(check("Видалення станції адміністратором",
                             admin.delete_station(test_station.id),
                             "станцій: {0}".format(
                                 len(admin.get_stations_admin()))))

        summary = admin.get_system_summary()
        results.append(check("Зведення системи через TCP",
                             summary.get("users_total") == len(USERS)
                             and summary.get("stations_total") == len(STATIONS),
                             "користувачів: {0}, станцій: {1}".format(
                                 summary.get("users_total"),
                                 summary.get("stations_total"))))

        server_log = admin.get_server_log(limit=200)
        results.append(check("Журнал TCP-обміну доступний адміністратору",
                             any("→ #" in line for line in server_log)
                             and any("← #" in line for line in server_log),
                             "рядків: {0}".format(len(server_log))))

        try:
            meteor.get_server_log()
            results.append(check("Метеорологу журнал TCP-обміну закритий",
                                 False, "помилку не виявлено"))
        except AppError as error:
            results.append(check("Метеорологу журнал TCP-обміну закритий", True,
                                 str(error)))

        # 6. «Сирі» повідомлення та стійкість до помилок -----------------
        registration = raw.request("register", {"user": {
            "full_name": "Сирі Байти", "email": "raw@example.com",
            "phone": "+380671230001", "login": "raw_user",
            "password": "rawPass1", "role": ROLE_OBSERVER}})
        results.append(check("Реєстрація «сирим» запитом протоколу",
                             registration.get("ok") is True
                             and registration["result"]["user"]["role"]
                             == ROLE_OBSERVER,
                             "логін: raw_user, роль: спостерігач"))

        bad_json = raw.send_raw(b"this is not json\n")
        results.append(check("Некоректний JSON відхилено з поясненням",
                             bad_json.get("ok") is False
                             and "формат" in bad_json.get("error", "").lower(),
                             bad_json.get("error", "")))

        bad_version = raw.request("ping", version=99)
        results.append(check("Непідтримувана версія протоколу",
                             bad_version.get("ok") is False,
                             bad_version.get("error", "")))

        unknown = raw.request("launch_rocket", token=admin.token)
        results.append(check("Невідомий метод відхилено",
                             unknown.get("ok") is False,
                             unknown.get("error", "")))

        no_token = raw.request("get_stations")
        results.append(check("Запит без токена відхилено",
                             no_token.get("ok") is False,
                             no_token.get("error", "")))

        login_raw = raw.request("login", {"login": "observer",
                                          "password": "123456"}, request_id=9)
        raw_token = (login_raw.get("result") or {}).get("token")
        profile = raw.request("get_stations", token=raw_token, request_id=10)
        results.append(check("Запит із токеном із відповіді login працює",
                             profile.get("ok") is True
                             and len(profile.get("result") or []) == len(STATIONS),
                             "станцій: {0}".format(
                                 len(profile.get("result") or []))))

        logout = raw.request("logout", token=raw_token, request_id=11)
        after_logout = raw.request("get_stations", token=raw_token, request_id=12)
        results.append(check("Після logout токен недійсний",
                             logout.get("ok") is True
                             and after_logout.get("ok") is False,
                             after_logout.get("error", "")))

        # 7. Журнал сервера та завершення сеансу -------------------------
        with open(SERVER_LOG, "rb") as stream:
            stream.seek(log_start)
            log_text = stream.read().decode("utf-8", "replace")
        results.append(check("Файл logs/server.log ведеться",
                             "→ #" in log_text and "КЛІЄНТ" in log_text,
                             "рядків у журналі: {0}".format(
                                 log_text.count("\n"))))
        results.append(check("Пароль у журналі обміну замасковано",
                             "••••••" in log_text and "123456" not in log_text))

        observer.logout()
        try:
            observer.get_stations()
            results.append(check("Після logout сервер закриває доступ", False,
                                 "помилку не виявлено"))
        except AppError as error:
            results.append(check("Після logout сервер закриває доступ", True,
                                 str(error)))
    finally:
        for client in (observer, meteor, admin, probe):
            try:
                client.close()
            except AppError:
                pass
        raw.close()
        server.shutdown()

    # 8. Поведінка клієнта, коли сервер не запущено ----------------------
    offline = RemoteService("127.0.0.1", port, timeout=1.5)
    try:
        offline.ping()
        results.append(check("Клієнт повідомляє про відсутній сервер", False,
                             "помилку не виявлено"))
    except AppError as error:
        results.append(check("Клієнт повідомляє про відсутній сервер", True,
                             str(error)))
    offline.close()

    passed = sum(1 for r in results if r)
    print("\nПідсумок: {0} з {1} перевірок пройдено.".format(passed, len(results)))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
