-- db_preview.sql — контрольні запити до бази weather_lab для звіту.
SELECT VERSION() AS 'СУБД', DATABASE() AS 'База даних', NOW() AS 'Час';

SELECT id, login, full_name, role, is_blocked
FROM users ORDER BY id;

SELECT m.id, s.city AS station, m.moment, m.temperature, m.humidity,
       m.pressure, m.wind_speed, m.sky, m.observer
FROM measurements m
JOIN stations s ON s.id = m.station_id
ORDER BY m.id DESC LIMIT 1\G

SELECT (SELECT COUNT(*) FROM users)        AS users,
       (SELECT COUNT(*) FROM stations)     AS stations,
       (SELECT COUNT(*) FROM measurements) AS measurements,
       (SELECT COUNT(*) FROM journal)      AS journal_rows;
