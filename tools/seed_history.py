# -*- coding: utf-8 -*-
"""
seed_history.py — доповнює робочу базу демонстраційним архівом.

Звіряє наявні вимірювання з тим, що формує database.build_measurements()
(повний рік історії по 4 строки на добу для 10 станцій + знімок реальних
даних, що закінчується сьогодні), і вставляє лише відсутні моменти.
Повторний запуск нічого не дублює.

Запуск (сервер MySQL має бути запущено):
    python tools/seed_history.py
"""
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import (DEFAULT_DATABASE, STATIONS, Database, build_measurements)

INSERT = (
    "INSERT INTO measurements (station_id, moment, temperature, humidity, "
    "pressure, wind_speed, wind_direction, precipitation, sky, observer) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)")


def main():
    database = Database()
    try:
        ids = {row["code"]: row["id"]
               for row in database.query("SELECT id, code FROM stations")}
        missing = [station[0] for station in STATIONS if station[0] not in ids]
        if missing:
            print("У базі немає демонстраційних станцій: {0}".format(
                ", ".join(missing)), file=sys.stderr)
            return 1

        existing = {(row["station_id"], row["moment"])
                    for row in database.query(
                        "SELECT station_id, moment FROM measurements")}
        total_before = len(existing)

        rows = []
        for row in build_measurements():
            station_id = ids[STATIONS[row[0] - 1][0]]
            if (station_id, row[1]) in existing:
                continue
            rows.append((station_id,) + row[1:])

        if not rows:
            print("Архів уже актуальний: {0} вимірювань.".format(total_before))
            return 0

        for start in range(0, len(rows), 2000):
            database.execute_many(INSERT, rows[start:start + 2000])
        database.execute(
            "INSERT INTO journal (moment, record) VALUES (%s, %s)",
            (datetime.now(), "Демонстраційний архів доповнено: {0} вимірювань"
                             .format(len(rows))))
        database.commit()

        first = min(row[1] for row in rows).strftime("%d.%m.%Y")
        last = max(row[1] for row in rows).strftime("%d.%m.%Y")
        print("Додано {0} вимірювань за {1}–{2} у базу «{3}». "
              "Усього записів: {4}.".format(
                  len(rows), first, last, DEFAULT_DATABASE,
                  total_before + len(rows)))
        return 0
    finally:
        database.close()


if __name__ == "__main__":
    sys.exit(main())
