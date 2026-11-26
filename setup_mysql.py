# -*- coding: utf-8 -*-
"""
setup_mysql.py — підготовка сервера MySQL для клієнтської частини.

Скрипт підключається до сервера MySQL від імені адміністратора (root),
створює робочу базу даних weather_lab, тестову базу weather_test
(для selftest.py) та користувача weather, від імені якого надалі працює
застосунок (див. database.py). Виконується один раз.

Запуск (сервер MySQL має бути запущено):
    python setup_mysql.py

Якщо в root є пароль, його передають змінною середовища:
    Windows:  set MYSQL_ROOT_PASSWORD=пароль
              python setup_mysql.py
    macOS:    MYSQL_ROOT_PASSWORD=пароль python3 setup_mysql.py
"""
import os
import sys

import pymysql

from database import (DEFAULT_DATABASE, HOST, PASSWORD, TEST_DATABASE, USER)

DATABASES = (DEFAULT_DATABASE, TEST_DATABASE)
HOSTS = ("localhost", "127.0.0.1")
ROOT_PASSWORD = os.environ.get("MYSQL_ROOT_PASSWORD", "")


def connect_as_admin():
    """Підключення від імені root: спочатку через сокет, потім через TCP."""
    attempts = []
    if sys.platform != "win32":
        attempts.append({"host": "localhost", "user": "root",
                         "password": ROOT_PASSWORD,
                         "unix_socket": "/tmp/mysql.sock"})
    attempts.append({"host": HOST, "user": "root", "password": ROOT_PASSWORD})
    last_error = None
    for params in attempts:
        try:
            return pymysql.connect(charset="utf8mb4", **params)
        except pymysql.MySQLError as error:
            last_error = error
    raise RuntimeError(
        "Не вдалося підключитися до сервера MySQL від імені root: {0}\n"
        "Перевірте, що сервер MySQL запущено. Якщо в root є пароль, "
        "задайте його змінною MYSQL_ROOT_PASSWORD.".format(last_error))


def already_ready():
    """Перевіряє, чи бази й користувач застосунку вже доступні."""
    for database in DATABASES:
        try:
            connection = pymysql.connect(host=HOST, user=USER,
                                         password=PASSWORD, database=database,
                                         charset="utf8mb4")
        except pymysql.MySQLError:
            return False
        connection.close()
    return True


def main():
    if already_ready():
        print("Бази {0} і користувач «{1}» вже створені — підготовка "
              "не потрібна.".format(
                  " і ".join("«{0}»".format(name) for name in DATABASES), USER))
        print("Запускайте сервер (python server.py) і клієнт (python app.py).")
        return 0

    try:
        admin = connect_as_admin()
    except RuntimeError as error:
        print(error, file=sys.stderr)
        return 1

    try:
        with admin.cursor() as cursor:
            for database in DATABASES:
                cursor.execute(
                    "CREATE DATABASE IF NOT EXISTS {0} "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci".format(
                        database))
                for host in HOSTS:
                    cursor.execute(
                        "CREATE USER IF NOT EXISTS '{0}'@'{1}' "
                        "IDENTIFIED BY '{2}'".format(USER, host, PASSWORD))
                    cursor.execute(
                        "GRANT ALL PRIVILEGES ON {0}.* TO '{1}'@'{2}'".format(
                            database, USER, host))
            cursor.execute("FLUSH PRIVILEGES")
        admin.commit()
    finally:
        admin.close()

    print("Бази даних {0} та користувача «{1}» підготовлено.".format(
        " і ".join("«{0}»".format(name) for name in DATABASES), USER))
    print("Таблиці буде створено автоматично під час першого запуску застосунку.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
