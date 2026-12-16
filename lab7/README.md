# Лабораторна робота №7

Обмін телеметрією за протоколом MAVLink між ArduPilot SITL і QGroundControl.
Gazebo Harmonic, ArduCopter 4.6.3, QGroundControl 5.0.8 у Docker.

## Варіант 24

| Параметр | Значення |
|---|---|
| Висота зльоту | 30 м |
| Швидкість | 4 м/с (`WPNAV_SPEED` = 400 см/с) |
| Цільова точка | -35.3625934, 149.1639310 |

Місія: Takeoff → Waypoint → Land.

## Запуск

1. Один раз зібрати образ: `docker compose build`
2. Запустити `scripts/start.bat` і дочекатися Ready To Fly
3. У QGroundControl поставити `WPNAV_SPEED` = 400, відкрити `/mission/mission.plan`, натиснути Upload
4. На вкладці Fly запустити місію повзунком
5. Після посадки запустити `scripts/save_log.bat` і натиснути Disconnect, щоб зберігся .tlog
6. Зупинити все: `scripts/stop.bat`

## Аналіз телеметрії

```
pip install -r analysis/requirements.txt
python analysis/analyze.py
```

Скрипт бере останній політ із `logs/Telemetry` і оновлює файли в `results`.

## Структура

- `docker-compose.yml`, `docker/Dockerfile` – середовище
- `scripts/` – запуск, збереження журналу, зупинка
- `mission/mission.plan` – план місії
- `logs/Telemetry/` – журнали .tlog і .csv
- `analysis/analyze.py` – аналіз телеметрії
- `results/` – графіки та `analysis.xlsx`
