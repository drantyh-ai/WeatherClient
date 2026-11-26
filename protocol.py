# -*- coding: utf-8 -*-
"""
protocol.py — протокол обміну між клієнтом і сервером (лабораторна робота № 3).

Клієнт і сервер обмінюються повідомленнями у форматі JSON, кожне повідомлення
завершується символом переводу рядка (newline-delimited JSON). Формат запиту:

    {"v": 1, "id": 12, "method": "search_measurements",
     "token": "…", "params": {"query": "львів", "limit": 50}}

Формат відповіді:

    {"v": 1, "id": 12, "ok": true, "result": {...}}
    {"v": 1, "id": 12, "ok": false, "error": "текст помилки"}

Параметр `token` видає сервер після успішного входу; за ним сервер визначає
користувача й перевіряє його права. Модуль також перетворює моделі даних
(Measurement, Station, User, WeatherStatistics) у словники та назад.
"""
import json
from datetime import datetime

from models import (Measurement, Station, User, WeatherStatistics)

PROTOCOL_VERSION = 1
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 5050
MAX_LINE_BYTES = 32 * 1024 * 1024


class ProtocolError(Exception):
    """Помилка формату повідомлення протоколу."""


# ==========================================================================
# Перетворення моделей у словники (сервер -> клієнт)
# ==========================================================================
def station_to_dict(station):
    return {
        "id": station.id,
        "code": station.code,
        "name": station.name,
        "city": station.city,
        "region": station.region,
        "latitude": station.latitude,
        "longitude": station.longitude,
        "altitude": station.altitude,
        "is_active": station.is_active,
        "measurements_count": station.measurements_count,
    }


def user_to_dict(user, include_password=False):
    data = {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "phone": user.phone,
        "login": user.login,
        "role": user.role,
        "is_blocked": user.is_blocked,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }
    if include_password:
        data["password"] = user.password
    return data


def measurement_to_dict(measurement):
    return {
        "id": measurement.id,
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
    }


def statistics_to_dict(statistics):
    return {
        "count": statistics.count,
        "min_temperature": statistics.min_temperature,
        "max_temperature": statistics.max_temperature,
        "avg_temperature": statistics.avg_temperature,
        "avg_humidity": statistics.avg_humidity,
        "avg_pressure": statistics.avg_pressure,
        "total_precipitation": statistics.total_precipitation,
        "max_wind": statistics.max_wind,
        "period_text": statistics.period_text,
    }


# ==========================================================================
# Зворотне перетворення (клієнт отримує моделі)
# ==========================================================================
def station_from_dict(data):
    station = Station(
        data.get("id", 0), data.get("code", ""), data.get("name", ""),
        data.get("city", ""), data.get("region", ""),
        float(data.get("latitude") or 0), float(data.get("longitude") or 0),
        int(data.get("altitude") or 0), bool(data.get("is_active", True)))
    station.measurements_count = int(data.get("measurements_count") or 0)
    return station


def user_from_dict(data):
    created_at = data.get("created_at")
    return User(
        data.get("id", 0), data.get("full_name", ""), data.get("email", ""),
        data.get("phone", ""), data.get("login", ""),
        data.get("password", ""), data.get("role", "Спостерігач"),
        bool(data.get("is_blocked", False)),
        datetime.fromisoformat(created_at) if created_at else None)


def measurement_from_dict(data):
    return Measurement(
        data.get("id", 0), station_from_dict(data.get("station") or {}),
        datetime.fromisoformat(data["moment"]), float(data.get("temperature") or 0),
        int(data.get("humidity") or 0), float(data.get("pressure") or 0),
        float(data.get("wind_speed") or 0), data.get("wind_direction", "Пн"),
        float(data.get("precipitation") or 0), data.get("sky", "Ясно"),
        data.get("observer", ""))


def statistics_from_dict(data):
    data = data or {}
    return WeatherStatistics(
        int(data.get("count") or 0), float(data.get("min_temperature") or 0),
        float(data.get("max_temperature") or 0),
        float(data.get("avg_temperature") or 0),
        float(data.get("avg_humidity") or 0),
        float(data.get("avg_pressure") or 0),
        float(data.get("total_precipitation") or 0),
        float(data.get("max_wind") or 0), data.get("period_text", ""))


# ==========================================================================
# Кадрування повідомлень
# ==========================================================================
def encode_message(message):
    """Перетворює словник у рядок JSON, завершений переводом рядка."""
    try:
        return (json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8")
    except (TypeError, ValueError) as error:
        raise ProtocolError("Не вдалося закодувати повідомлення: {0}".format(error))


def decode_message(raw):
    """Розбирає рядок JSON у словник; порожній рядок — це None."""
    if not raw:
        return None
    if len(raw) > MAX_LINE_BYTES:
        raise ProtocolError("Повідомлення перевищує допустимий розмір.")
    try:
        message = json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
    except (UnicodeDecodeError, ValueError) as error:
        raise ProtocolError("Некоректний формат JSON: {0}".format(error))
    if not isinstance(message, dict):
        raise ProtocolError("Повідомлення має бути JSON-об'єктом.")
    return message


def make_request(method, params=None, token=None, request_id=0):
    """Формує словник запиту клієнта."""
    request = {
        "v": PROTOCOL_VERSION,
        "id": int(request_id),
        "method": method,
        "params": params or {},
    }
    if token:
        request["token"] = token
    return request


def ok_response(request_id, result=None):
    return {"v": PROTOCOL_VERSION, "id": request_id, "ok": True,
            "result": result}


def error_response(request_id, message):
    return {"v": PROTOCOL_VERSION, "id": request_id, "ok": False,
            "error": str(message)}
