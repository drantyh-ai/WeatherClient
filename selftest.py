# -*- coding: utf-8 -*-
"""
selftest.py — самоперевірка логіки застосунку без графічного інтерфейсу.

Запуск:
    python3 selftest.py

Перевіряються: авторизація та реєстрація спостерігачів, пошук метеостанцій,
фільтри архіву погоди (станція, період, небезпечні явища, автор запису),
додавання вимірювання з перевіркою діапазонів, статистика за період,
улюблені станції, експорт звіту в CSV, журнал операцій та збереження даних
у MySQL після повторного підключення.

Очікувані значення не «зашиті» в текст перевірок, а обчислюються з того самого
переліку початкових даних (database.build_measurements), який записує в базу
модуль database.py — тому тест залишається коректним після зміни обсягу архіву.
"""
import csv
import os
import sys
import tempfile
from datetime import date, datetime, timedelta

from database import (FAVORITES, SEED_DAYS, SEED_HOURS, STATIONS, TEST_DATABASE,
                      USERS, build_measurements)
from models import (FROST_LIMIT, HEAT_LIMIT, HEAVY_RAIN_LIMIT,
                    ROLE_ADMIN, ROLE_METEOROLOGIST, ROLE_OBSERVER,
                    STORM_WIND_LIMIT, Measurement, Station, User)
from services import ALL_REGIONS, ALL_STATIONS, AppError, DataService, Session

# архів вимірювань, який database.py записує в базу під час створення схеми
SEED_ROWS = build_measurements()
STATIONS_BY_INDEX = {index: station for index, station in enumerate(STATIONS, start=1)}


def check(title, condition, details=""):
    """Друкує результат однієї перевірки."""
    mark = "OK  " if condition else "ЗБІЙ"
    line = "  [{0}] {1}".format(mark, title)
    if details:
        line += " — {0}".format(details)
    print(line)
    return condition


def is_warning(row):
    """Чи є рядок архіву спостереженням із небезпечним явищем."""
    temperature, wind_speed, precipitation = row[2], row[5], row[7]
    return (temperature <= FROST_LIMIT or temperature >= HEAT_LIMIT
            or wind_speed >= STORM_WIND_LIMIT or precipitation >= HEAVY_RAIN_LIMIT)


def most_common_sky():
    """Найпоширеніший стан неба в архіві — для перевірки пошуку за явищем."""
    counts = {}
    for row in SEED_ROWS:
        counts[row[8]] = counts.get(row[8], 0) + 1
    return max(counts, key=counts.get)


def select_rows(station_index=None, date_from=None, date_to=None, observer=None,
                warnings=False, query=None):
    """Частина архіву за тими самими умовами, які застосовує DataService."""
    needle = query.strip().lower() if query else ""
    result = []
    for row in SEED_ROWS:
        station = STATIONS_BY_INDEX[row[0]]
        if station_index and row[0] != station_index:
            continue
        day = row[1].date()
        if date_from and day < date_from:
            continue
        if date_to and day > date_to:
            continue
        if observer and row[9] != observer:
            continue
        if warnings and not is_warning(row):
            continue
        if needle and not (needle in station[1].lower() or needle in station[2].lower()
                           or needle in row[8].lower()):
            continue
        result.append(row)
    return result


def main():
    print("Самоперевірка логіки клієнтської частини (варіант 17, моніторинг погоди)")
    print("База даних: MySQL (окрема тестова база {0})".format(TEST_DATABASE))
    print("Архів: {0} станцій × {1} днів × {2} строки = {3} вимірювань\n".format(
        len(STATIONS), SEED_DAYS, len(SEED_HOURS), len(SEED_ROWS)))

    results = []
    # для перевірки використовуємо окрему тестову базу, щоб не змінювати
    # робочу базу weather_lab
    service = DataService(database=TEST_DATABASE, reset=True)
    session = Session()

    # 1. Авторизація -----------------------------------------------------
    user = service.login("observer", "123456")
    session.current_user = user
    results.append(check("Вхід з правильними даними", user is not None,
                         "спостерігач: {0} (id={1})".format(user.full_name, user.id)))

    try:
        service.login("observer", "wrong")
        results.append(check("Вхід з неправильним паролем", False, "помилку не виявлено"))
    except AppError as error:
        results.append(check("Вхід з неправильним паролем", True, str(error)))

    try:
        service.login("", "")
        results.append(check("Порожні поля входу", False, "помилку не виявлено"))
    except AppError as error:
        results.append(check("Порожні поля входу", True, str(error)))

    try:
        service.login("nobody", "123456")
        results.append(check("Вхід з неіснуючим логіном", False, "помилку не виявлено"))
    except AppError as error:
        results.append(check("Вхід з неіснуючим логіном", True, str(error)))

    # 2. Реєстрація ------------------------------------------------------
    new_user = User(full_name="Стефаник Олег", email="stefanyk@example.com",
                    phone="+380674445566", login="oleg_st", password="pass1234")
    created = service.register(new_user)
    results.append(check("Реєстрація нового спостерігача", created.id > 0,
                         "id={0}, логін={1}".format(created.id, created.login)))

    try:
        service.register(User(full_name="Дубль Дубль", email="d@example.com",
                              phone="+380670000000", login="oleg_st",
                              password="pass1234"))
        results.append(check("Реєстрація з зайнятим логіном", False, "помилку не виявлено"))
    except AppError as error:
        results.append(check("Реєстрація з зайнятим логіном", True, str(error)))

    try:
        service.register(User(full_name="Короткий Пароль", email="k@example.com",
                              phone="+380670000001", login="shorty", password="123"))
        results.append(check("Реєстрація з коротким паролем", False, "помилку не виявлено"))
    except AppError as error:
        results.append(check("Реєстрація з коротким паролем", True, str(error)))

    relogged = service.login("oleg_st", "pass1234")
    results.append(check("Вхід після реєстрації", relogged is not None,
                         "користувач: {0}".format(relogged.full_name)))

    # 3. Метеостанції та довідники ---------------------------------------
    stations = service.get_stations()
    results.append(check("Перелік метеостанцій", len(stations) == len(STATIONS),
                         "у базі: {0}, у початкових даних: {1}".format(
                             len(stations), len(STATIONS))))

    lviv = service.get_stations(query="львів")
    expected_lviv = [s for s in STATIONS
                     if "львів" in s[1].lower() or "львів" in s[2].lower()]
    results.append(check("Пошук станцій за назвою/містом", len(lviv) == len(expected_lviv),
                         "знайдено: {0} ({1})".format(
                             len(lviv), ", ".join(s.city for s in lviv))))

    only_active = service.get_stations(only_active=True)
    results.append(check("Фільтр «лише діючі станції»",
                         len(only_active) == sum(1 for s in STATIONS if s[7]),
                         "діючих: {0} із {1}".format(len(only_active), len(STATIONS))))

    regions = service.get_regions()
    expected_regions = len({s[3] for s in STATIONS}) + 1
    results.append(check("Перелік областей", regions[0] == ALL_REGIONS
                         and len(regions) == expected_regions,
                         "областей: {0}".format(len(regions) - 1)))

    options = service.get_station_options()
    results.append(check("Пункти списку станцій", options[0] == ALL_STATIONS
                         and len(options) == len(STATIONS) + 1,
                         "пунктів: {0}".format(len(options))))

    first = stations[0]
    # станції впорядковані за містом, тому позицію в початкових даних шукаємо
    # за кодом станції, а не за порядком у списку
    first_index = next(index for index, station in STATIONS_BY_INDEX.items()
                       if station[0] == first.code)
    same = service.get_station(first.id)
    results.append(check("Дані однієї станції", same.code == first.code
                         and same.city == first.city,
                         "{0} · {1}".format(same.name, same.coordinates_text)))

    try:
        service.get_station(999999)
        results.append(check("Станція з неіснуючим id", False, "помилку не виявлено"))
    except AppError as error:
        results.append(check("Станція з неіснуючим id", True, str(error)))

    # 4. Пошук вимірювань ------------------------------------------------
    all_rows = service.search_measurements()
    results.append(check("Увесь архів погоди", len(all_rows) == len(SEED_ROWS),
                         "вимірювань: {0}".format(len(all_rows))))

    by_query = service.search_measurements(query="львів")
    results.append(check("Пошук за містом/станцією",
                         len(by_query) == len(select_rows(query="львів")),
                         "знайдено: {0}".format(len(by_query))))

    sky_term = most_common_sky().lower()
    by_sky = service.search_measurements(query=sky_term)
    results.append(check("Пошук за станом неба",
                         len(by_sky) == len(select_rows(query=sky_term)),
                         "запит «{0}»: знайдено {1}".format(sky_term, len(by_sky))))

    station_id = first.id
    by_station = service.search_measurements(station_id=station_id)
    results.append(check("Фільтр за станцією",
                         len(by_station) == len(select_rows(station_index=first_index)),
                         "{0}: {1} вимірювань".format(first.city, len(by_station))))

    today = date.today()
    week_ago = today - timedelta(days=7)
    by_period = service.search_measurements(date_from=week_ago, date_to=today)
    results.append(check("Фільтр за періодом (останні 7 днів)",
                         len(by_period) == len(select_rows(date_from=week_ago,
                                                           date_to=today)),
                         "вимірювань: {0}".format(len(by_period))))

    results.append(check("Усі вимірювання періоду належать вікну",
                         all(week_ago <= item.moment.date() <= today
                             for item in by_period)))

    warnings = service.search_measurements(only_warnings=True)
    expected_warnings = select_rows(warnings=True)
    results.append(check("Фільтр «лише небезпечні явища»",
                         len(warnings) == len(expected_warnings),
                         "вимірювань: {0}".format(len(warnings))))

    results.append(check("У відібраних рядках справді є небезпечне явище",
                         all(item.has_warning for item in warnings)))

    observer_rows = service.search_measurements(observer="Ковальчук Оксана")
    results.append(check("Фільтр за автором запису",
                         len(observer_rows) == len(select_rows(observer="Ковальчук Оксана")),
                         "вимірювань: {0}".format(len(observer_rows))))

    limited = service.search_measurements(limit=25)
    results.append(check("Обмеження кількості рядків (LIMIT)", len(limited) == 25,
                         "повернуто: {0}".format(len(limited))))

    results.append(check("Результати впорядковані за спаданням часу",
                         all(limited[i].moment >= limited[i + 1].moment
                             for i in range(len(limited) - 1))))

    latest = service.latest_measurement(station_id)
    expected_latest = max(row[1] for row in select_rows(station_index=first_index))
    results.append(check("Найсвіжіше вимірювання станції",
                         latest is not None and latest.moment == expected_latest,
                         "{0}".format(latest.moment_text if latest else "немає даних")))

    empty = service.search_measurements(query="абракадабра")
    results.append(check("Пошук без результатів", len(empty) == 0,
                         "знайдено: {0}".format(len(empty))))

    # 5. Статистика ------------------------------------------------------
    station_rows = select_rows(station_index=first_index)
    statistics = service.get_statistics(station_id=station_id)
    temperatures = [row[2] for row in station_rows]
    expected_avg = sum(temperatures) / len(temperatures)
    results.append(check("Статистика: кількість вимірювань",
                         statistics.count == len(station_rows),
                         "вимірювань: {0}".format(statistics.count)))
    results.append(check("Статистика: мінімум і максимум температури",
                         abs(statistics.min_temperature - min(temperatures)) < 0.01
                         and abs(statistics.max_temperature - max(temperatures)) < 0.01,
                         "від {0:+.1f} до {1:+.1f} °C".format(
                             statistics.min_temperature, statistics.max_temperature)))
    results.append(check("Статистика: середня температура",
                         abs(statistics.avg_temperature - expected_avg) < 0.05,
                         "середня: {0:+.2f} °C (очікувано {1:+.2f})".format(
                             statistics.avg_temperature, expected_avg)))
    results.append(check("Статистика: сума опадів і максимальний вітер",
                         abs(statistics.total_precipitation
                             - sum(row[7] for row in station_rows)) < 0.5
                         and abs(statistics.max_wind
                                 - max(row[5] for row in station_rows)) < 0.01,
                         "опади: {0:.1f} мм, вітер: {1:.1f} м/с".format(
                             statistics.total_precipitation, statistics.max_wind)))
    results.append(check("Статистика: амплітуда температур",
                         abs(statistics.amplitude
                             - (statistics.max_temperature
                                - statistics.min_temperature)) < 0.01,
                         "амплітуда: {0:.1f} °C".format(statistics.amplitude)))
    results.append(check("Статистика: текст періоду", bool(statistics.period_text),
                         statistics.period_text))
    results.append(check("Статистика порожньої вибірки",
                         service.get_statistics(query="абракадабра").count == 0,
                         "вимірювань: 0"))

    # 6. Додавання вимірювання -------------------------------------------
    moment = (datetime.now() - timedelta(hours=1)).replace(minute=5, second=0,
                                                           microsecond=0)
    try:
        service.add_measurement(Measurement(
            station=first, moment=moment, temperature=17.5, humidity=64,
            pressure=1008.4, wind_speed=5.2, wind_direction="Пд-Зх",
            precipitation=0.4, sky="Малохмарно"), user)
        results.append(check("Спостерігач не може додавати вимірювання", False,
                             "помилку не виявлено"))
    except AppError as error:
        results.append(check("Спостерігач не може додавати вимірювання", True,
                             str(error)))

    editor = service.login("meteor", "admin123")
    added = service.add_measurement(Measurement(
        station=first, moment=moment, temperature=17.5, humidity=64,
        pressure=1008.4, wind_speed=5.2, wind_direction="Пд-Зх",
        precipitation=0.4, sky="Малохмарно"), editor)
    results.append(check("Додавання нового вимірювання", added.id > 0,
                         "id={0}, {1}, {2}".format(added.id, added.moment_text,
                                                    added.temperature_text)))

    results.append(check("Автор запису підставлено з сеансу користувача",
                         added.observer == editor.full_name, added.observer))

    after_add = service.search_measurements(station_id=station_id,
                                            date_from=moment.date(),
                                            date_to=moment.date())
    results.append(check("Додане вимірювання видно в пошуку",
                         len(after_add) == len(select_rows(
                             station_index=first_index, date_from=moment.date(),
                             date_to=moment.date())) + 1,
                         "за {0}: {1} вимірювань".format(
                             moment.strftime("%d.%m.%Y"), len(after_add))))

    try:
        service.add_measurement(Measurement(station=first, moment=moment,
                                            temperature=17.5, humidity=64,
                                            pressure=1008.4, wind_speed=5.2,
                                            wind_direction="Пд-Зх",
                                            precipitation=0.4, sky="Малохмарно"))
        results.append(check("Дублікат дати й часу", False, "помилку не виявлено"))
    except AppError as error:
        results.append(check("Дублікат дати й часу", True, str(error)))

    try:
        service.add_measurement(Measurement(station=first,
                                            moment=moment - timedelta(hours=2),
                                            temperature=999.0, humidity=64,
                                            pressure=1008.4, wind_speed=5.2,
                                            wind_direction="Пд-Зх",
                                            precipitation=0.4, sky="Малохмарно"))
        results.append(check("Температура поза діапазоном", False, "помилку не виявлено"))
    except AppError as error:
        results.append(check("Температура поза діапазоном", True, str(error)))

    try:
        service.add_measurement(Measurement(station=first,
                                            moment=moment - timedelta(hours=3),
                                            temperature=12.0, humidity=164,
                                            pressure=1008.4, wind_speed=5.2,
                                            wind_direction="Пд-Зх",
                                            precipitation=0.4, sky="Малохмарно"))
        results.append(check("Вологість поза діапазоном", False, "помилку не виявлено"))
    except AppError as error:
        results.append(check("Вологість поза діапазоном", True, str(error)))

    try:
        service.add_measurement(Measurement(station=first,
                                            moment=moment - timedelta(hours=4),
                                            temperature=12.0, humidity=64,
                                            pressure=1008.4, wind_speed=5.2,
                                            wind_direction="Північний захід",
                                            precipitation=0.4, sky="Малохмарно"))
        results.append(check("Невідомий напрямок вітру", False, "помилку не виявлено"))
    except AppError as error:
        results.append(check("Невідомий напрямок вітру", True, str(error)))

    try:
        service.add_measurement(Measurement(
            station=first, moment=datetime.now() + timedelta(days=1),
            temperature=12.0, humidity=64, pressure=1008.4, wind_speed=5.2,
            wind_direction="Пд-Зх", precipitation=0.4, sky="Малохмарно"))
        results.append(check("Вимірювання датоване майбутнім", False,
                             "помилку не виявлено"))
    except AppError as error:
        results.append(check("Вимірювання датоване майбутнім", True, str(error)))

    inactive = next(s for s in STATIONS if not s[7])
    inactive_station = service.get_stations(query=inactive[2])[0]
    try:
        service.add_measurement(Measurement(
            station=inactive_station, moment=moment - timedelta(hours=5),
            temperature=12.0, humidity=64, pressure=1008.4, wind_speed=5.2,
            wind_direction="Пд-Зх", precipitation=0.4, sky="Малохмарно"))
        results.append(check("Вимірювання для недіючої станції", False,
                             "помилку не виявлено"))
    except AppError as error:
        results.append(check("Вимірювання для недіючої станції", True, str(error)))

    # 7. Улюблені станції -------------------------------------------------
    favorites = service.get_favorites(user.id)
    expected_favorites = len([f for f in FAVORITES if f[0] == user.id])
    results.append(check("Улюблені станції користувача",
                         len(favorites) == expected_favorites,
                         "станцій: {0} ({1})".format(
                             len(favorites), ", ".join(s.city for s in favorites))))

    session.favorites = favorites
    results.append(check("Сеанс зберігає улюблені станції",
                         session.favorites_count == expected_favorites
                         and session.is_favorite(favorites[0].id),
                         "у сеансі: {0}".format(session.favorites_count)))

    other = next(s for s in stations if not session.is_favorite(s.id))
    added_favorite = service.toggle_favorite(user.id, other)
    results.append(check("Додавання станції в улюблені", added_favorite is True,
                         "станція: {0}".format(other.name)))
    removed_favorite = service.toggle_favorite(user.id, other)
    results.append(check("Видалення станції з улюблених", removed_favorite is False,
                         "улюблених стало: {0}".format(
                             len(service.get_favorites(user.id)))))

    try:
        service.toggle_favorite(user.id, None)
        results.append(check("Улюблені без обраної станції", False, "помилку не виявлено"))
    except AppError as error:
        results.append(check("Улюблені без обраної станції", True, str(error)))

    results.append(check("Улюблені станції іншого користувача порожні",
                         len(service.get_favorites(created.id)) == 0,
                         "станцій: 0"))

    # 8. Експорт звіту у CSV ----------------------------------------------
    report_rows = service.search_measurements(station_id=station_id, limit=40)
    report_path = os.path.join(tempfile.gettempdir(), "weather_selftest_report.csv")
    exported = service.export_csv(report_path, report_rows)
    with open(report_path, "r", encoding="utf-8-sig", newline="") as stream:
        written = list(csv.reader(stream, delimiter=";"))
    results.append(check("Експорт звіту у CSV", exported == len(report_rows)
                         and len(written) == len(report_rows) + 1,
                         "рядків у файлі: {0} (разом із заголовком)".format(len(written))))
    results.append(check("Перший рядок звіту збігається з вибіркою",
                         written[1][0] == report_rows[0].moment_text
                         and written[1][1] == report_rows[0].station_name,
                         "{0}; {1}".format(written[1][0], written[1][1])))
    os.remove(report_path)

    try:
        service.export_csv(report_path, [])
        results.append(check("Експорт порожньої вибірки", False, "помилку не виявлено"))
    except AppError as error:
        results.append(check("Експорт порожньої вибірки", True, str(error)))

    # 9. Ролі користувачів і права -----------------------------------------
    results.append(check("Новий зареєстрований користувач — спостерігач",
                         created.role == ROLE_OBSERVER
                         and not created.can("add_measurement")
                         and not created.can("manage_users"),
                         "роль: {0}".format(created.role)))

    meteor = service.login("meteor", "admin123")
    admin = service.login("admin", "admin123")
    results.append(check("Вхід метеоролога й адміністратора",
                         meteor.role == ROLE_METEOROLOGIST
                         and admin.role == ROLE_ADMIN,
                         "{0}: {1}; {2}: {3}".format(
                             meteor.login, meteor.role, admin.login, admin.role)))

    results.append(check("Матриця прав ролей",
                         not user.can("add_measurement")
                         and not user.can("view_history")
                         and meteor.can("add_measurement")
                         and meteor.can("view_history")
                         and admin.can("add_measurement")
                         and meteor.can("delete_measurement")
                         and not meteor.can("manage_stations")
                         and not meteor.can("view_journal")
                         and not meteor.can("admin_panel")
                         and not meteor.can("manage_users")
                         and admin.can("manage_users")
                         and admin.can("manage_stations")
                         and admin.can("view_journal")
                         and admin.can("view_server_log"),
                         "додають і модерують лише метеоролог і адміністратор; "
                         "історія погоди — лише метеоролог і адміністратор; "
                         "панель адміністрування, станції та журнали — лише "
                         "адміністратор"))

    try:
        service.login("blocked", "123456")
        results.append(check("Вхід заблокованого користувача", False,
                             "помилку не виявлено"))
    except AppError as error:
        results.append(check("Вхід заблокованого користувача", True, str(error)))

    try:
        service.get_users(user)
        results.append(check("Спостерігач не має доступу до користувачів", False,
                             "помилку не виявлено"))
    except AppError as error:
        results.append(check("Спостерігач не має доступу до користувачів", True,
                             str(error)))

    try:
        service.get_journal(user)
        results.append(check("Спостерігач не має доступу до журналу", False,
                             "помилку не виявлено"))
    except AppError as error:
        results.append(check("Спостерігач не має доступу до журналу", True,
                             str(error)))

    users = service.get_users(admin)
    # у базі, крім початкових користувачів, є зареєстрований вище oleg_st
    expected_users = len(USERS) + 1
    results.append(check("Перелік користувачів для адміністратора",
                         len(users) == expected_users,
                         "користувачів: {0}".format(len(users))))
    only_meteor = service.get_users(admin, role=ROLE_METEOROLOGIST)
    results.append(check("Фільтр користувачів за роллю",
                         len(only_meteor) == 1
                         and only_meteor[0].role == ROLE_METEOROLOGIST,
                         "метеорологів: {0}".format(len(only_meteor))))

    # 10. Адміністрування користувачів ------------------------------------
    new_meteor = service.create_user(admin, User(
        full_name="Гаврилюк Марта", email="havryliuk@example.com",
        phone="+380675556677", login="marta_met", password="metpass1",
        role=ROLE_METEOROLOGIST))
    results.append(check("Створення користувача з роллю", new_meteor.id > 0,
                         "id={0}, роль={1}".format(new_meteor.id, new_meteor.role)))

    try:
        service.create_user(admin, User(
            full_name="Дубль Марта", email="dup@example.com",
            phone="+380670000002", login="marta_met", password="pass1234",
            role=ROLE_OBSERVER))
        results.append(check("Створення з зайнятим логіном", False,
                             "помилку не виявлено"))
    except AppError as error:
        results.append(check("Створення з зайнятим логіном", True, str(error)))

    try:
        service.create_user(meteor, User(
            full_name="Без Прав", email="np@example.com", phone="+380670000003",
            login="noperm", password="pass1234", role=ROLE_OBSERVER))
        results.append(check("Метеоролог не створює користувачів", False,
                             "помилку не виявлено"))
    except AppError as error:
        results.append(check("Метеоролог не створює користувачів", True, str(error)))

    new_meteor.role = ROLE_OBSERVER
    updated = service.update_user(admin, new_meteor)
    results.append(check("Зміна ролі користувача", updated.role == ROLE_OBSERVER,
                         "{0}: {1}".format(updated.login, updated.role)))

    self_demote = User(user_id=admin.id, full_name=admin.full_name,
                       email=admin.email, phone=admin.phone, login=admin.login,
                       password="", role=ROLE_OBSERVER)
    try:
        service.update_user(admin, self_demote)
        results.append(check("Захист власної ролі адміністратора", False,
                             "помилку не виявлено"))
    except AppError as error:
        results.append(check("Захист власної ролі адміністратора", True, str(error)))

    service.set_user_blocked(admin, new_meteor.id, True)
    try:
        service.login("marta_met", "metpass1")
        results.append(check("Блокування користувача", False, "помилку не виявлено"))
    except AppError as error:
        results.append(check("Блокування користувача", True, str(error)))

    service.set_user_blocked(admin, new_meteor.id, False)
    results.append(check("Розблокування користувача",
                         service.login("marta_met", "metpass1").is_blocked is False,
                         "вхід відновлено"))

    results.append(check("Призначення нового пароля",
                         service.reset_password(admin, new_meteor.id, "newpass7")
                         and service.login("marta_met", "newpass7").id == new_meteor.id,
                         "вхід із новим паролем працює"))

    try:
        service.delete_user(admin, admin.id)
        results.append(check("Захист від самовидалення", False, "помилку не виявлено"))
    except AppError as error:
        results.append(check("Захист від самовидалення", True, str(error)))

    results.append(check("Видалення користувача",
                         service.delete_user(admin, new_meteor.id)
                         and len(service.get_users(admin)) == expected_users,
                         "залишилось: {0}".format(len(service.get_users(admin)))))

    # 11. Адміністрування метеостанцій ------------------------------------
    stations_admin = service.get_stations_admin(admin)
    results.append(check("Станції з кількістю вимірювань",
                         len(stations_admin) == len(STATIONS)
                         and all(s.measurements_count >= 0 for s in stations_admin),
                         "станцій: {0}".format(len(stations_admin))))

    try:
        service.get_stations_admin(meteor)
        results.append(check("Метеоролог не має панелі адміністрування", False,
                             "помилку не виявлено"))
    except AppError as error:
        results.append(check("Метеоролог не має панелі адміністрування", True,
                             str(error)))

    test_station = service.save_station(admin, Station(
        code="TST1", name="Тестова метеостанція", city="Тестове",
        region="Львівська", latitude=49.9, longitude=24.1, altitude=310))
    results.append(check("Створення метеостанції", test_station.id > 0,
                         "{0} · {1}".format(test_station.name, test_station.code)))

    service.set_station_active(admin, test_station.id, False)
    results.append(check("Вимкнення метеостанції",
                         not service.get_station(test_station.id).is_active,
                         "стан: недіюча"))

    results.append(check("Видалення станції адміністратором",
                         service.delete_station(admin, test_station.id)
                         and len(service.get_stations_admin(admin)) == len(STATIONS),
                         "станцій: {0}".format(len(service.get_stations_admin(admin)))))

    summary = service.get_system_summary(admin)
    results.append(check("Зведення системи для адміністратора",
                         summary.get("users_total", 0) == expected_users
                         and summary.get("stations_total", 0) == len(STATIONS),
                         "користувачів: {0}, станцій: {1}, вимірювань: {2}".format(
                             summary.get("users_total"),
                             summary.get("stations_total"),
                             summary.get("measurements_total"))))

    # 12. Модерація архіву та журнал операцій ------------------------------
    victim = next(item for item in service.search_measurements(station_id=station_id,
                                                               limit=5)
                  if item.id != added.id)
    try:
        service.delete_measurement(user, victim.id)
        results.append(check("Спостерігач не видаляє записи", False,
                             "помилку не виявлено"))
    except AppError as error:
        results.append(check("Спостерігач не видаляє записи", True, str(error)))

    before = len(service.search_measurements(station_id=station_id))
    results.append(check("Видалення вимірювання метеорологом",
                         service.delete_measurement(meteor, victim.id)
                         and len(service.search_measurements(
                             station_id=station_id)) == before - 1,
                         "записів стало: {0}".format(
                             len(service.search_measurements(station_id=station_id)))))

    try:
        service.get_journal(meteor)
        results.append(check("Метеоролог не бачить журнал операцій", False,
                             "помилку не виявлено"))
    except AppError as error:
        results.append(check("Метеоролог не бачить журнал операцій", True,
                             str(error)))

    journal = service.get_journal(admin)
    results.append(check("Журнал операцій", len(journal) >= 10,
                         "записів: {0}".format(len(journal))))
    results.append(check("У журналі є запис про додане вимірювання",
                         any("Додано вимірювання" in line for line in journal)))
    results.append(check("У журналі є записи про адміністрування",
                         any("створив користувача" in line for line in journal)
                         and any("змінив користувача" in line for line in journal)
                         and any("видалив користувача" in line for line in journal)
                         and any("видалив вимірювання" in line for line in journal)))

    filtered_journal = service.get_journal(admin, query="marta_met")
    results.append(check("Пошук у журналі",
                         0 < len(filtered_journal) < len(journal),
                         "записів про marta_met: {0}".format(len(filtered_journal))))

    # 13. Збереження даних після повторного підключення ---------------------
    service.close()
    reopened = DataService(database=TEST_DATABASE)
    try:
        persisted = reopened.login("oleg_st", "pass1234")
        persisted_measurement = reopened.search_measurements(
            station_id=station_id, date_from=moment.date(), date_to=moment.date())
        found = any(item.moment == moment for item in persisted_measurement)
    except AppError:
        persisted, found = None, False

    results.append(check("Дані зберігаються в базі після повторного підключення",
                         persisted is not None and found,
                         "користувач: {0}; вимірювання {1} {2}".format(
                             persisted.full_name if persisted else "не знайдено",
                             moment.strftime("%d.%m.%Y %H:%M"),
                             "на місці" if found else "відсутнє")))
    reopened.close()

    passed = sum(1 for r in results if r)
    print("\nПідсумок: {0} з {1} перевірок пройдено.".format(passed, len(results)))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
