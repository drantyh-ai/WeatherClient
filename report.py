# -*- coding: utf-8 -*-
"""report.py — формування CSV-звіту з вимірювань погоди (спільний модуль)."""
import csv

CSV_HEADER = ("Дата і час", "Станція", "Місто", "Температура, °C",
              "Вологість, %", "Тиск, гПа", "Вітер, м/с", "Напрямок",
              "Опади, мм", "Стан неба", "Хто записав")


def write_csv(path, measurements):
    """Записує перелік вимірювань у файл CSV із розділювачем «;»."""
    rows = list(measurements or [])
    if not rows:
        raise ValueError("Немає даних для експорту — спочатку виконайте пошук.")
    if not path or not str(path).strip():
        raise ValueError("Не вказано файл для збереження звіту.")

    with open(path, "w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream, delimiter=";")
        writer.writerow(CSV_HEADER)
        for item in rows:
            writer.writerow((
                item.moment_text, item.station_name, item.city,
                "{0:+.1f}".format(item.temperature), item.humidity,
                "{0:.1f}".format(item.pressure),
                "{0:.1f}".format(item.wind_speed), item.wind_direction,
                "{0:.1f}".format(item.precipitation), item.sky,
                item.observer))
    return len(rows)
