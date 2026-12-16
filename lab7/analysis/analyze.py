import csv
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import matplotlib.pyplot as plt
from openpyxl import Workbook
from openpyxl.chart import Reference, ScatterChart, Series
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from pymavlink import mavutil

ROOT = Path(__file__).resolve().parent.parent
LOGS = ROOT / "logs" / "Telemetry"
PLAN = ROOT / "mission" / "mission.plan"
RESULTS = ROOT / "results"

TARGET_SPEED = 4.0          # м/с, варіант 24
EARTH_RADIUS = 6371000      # м
CMD_WAYPOINT = 16           # MAV_CMD_NAV_WAYPOINT

# колонка, підпис на графіку, файл
CHARTS = [
    ("altitude", "Altitude, m", "altitude.png"),
    ("air_speed", "Air speed, m/s", "air_speed.png"),
    ("ground_speed", "Ground speed, m/s", "ground_speed.png"),
]
STAGE_LABELS = {"зліт": "takeoff", "горизонтальний політ": "horizontal flight", "посадка": "landing"}


def find_logs():
    """Останній CSV і перший .tlog, збережений після його початку."""
    csv_files = sorted(LOGS.glob("*.csv"))
    if not csv_files:
        raise SystemExit(f"У папці {LOGS} немає CSV-файлу")
    csv_file = csv_files[-1]
    start = csv_file.name[:19]
    tlogs = [f for f in sorted(LOGS.glob("*.tlog")) if f.name[:19] >= start]
    if not tlogs:
        raise SystemExit(f"Немає .tlog для {csv_file.name}. Натисніть Disconnect у QGroundControl")
    return csv_file, tlogs[0]


def read_csv(path):
    """Читає CSV до моменту вимкнення двигунів (і ще 5 с після)."""
    rows = []
    with open(path, encoding="utf-8") as file:
        for row in csv.DictReader(file):
            hours, minutes, seconds = map(int, row["flightTime"].split(":"))
            rows.append({
                "time": datetime.strptime(row["Timestamp"], "%Y-%m-%d %H:%M:%S.%f"),
                "altitude": float(row["altitudeRelative"]),
                "air_speed": float(row["airSpeed"]),
                "ground_speed": float(row["groundSpeed"]),
                "roll": float(row["roll"]),
                "lat": float(row["gps.lat"]),
                "lon": float(row["gps.lon"]),
                "flight_time": hours * 3600 + minutes * 60 + seconds,
            })
    for row in rows:
        row["t"] = (row["time"] - rows[0]["time"]).total_seconds()
    # після disarm лічильник flightTime зупиняється
    duration = rows[-1]["flight_time"]
    end = next(row["t"] for row in rows if row["flight_time"] == duration)
    return [row for row in rows if row["t"] <= end + 5]


def read_tlog(path):
    """Повертає зміни режиму та стану arm, номери команд місії і кількість повідомлень."""
    log = mavutil.mavlink_connection(str(path))
    states, commands, counts = [], [], {}
    while (message := log.recv_match()) is not None:
        if message.get_srcSystem() != 1:
            continue        # повідомлення від наземної станції
        kind = message.get_type()
        counts[kind] = counts.get(kind, 0) + 1
        if kind == "HEARTBEAT":
            armed = bool(message.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
            state = (mavutil.mode_string_v10(message).capitalize(), armed)
            if not states or states[-1][1:] != state:
                states.append((message._timestamp, *state))
        elif kind == "MISSION_CURRENT":
            if not commands or commands[-1][1] != message.seq:
                commands.append((message._timestamp, message.seq))
    return states, commands, counts


def read_target():
    """Висота, широта і довгота цільової точки з плану місії."""
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    for item in plan["mission"]["items"]:
        if item["command"] == CMD_WAYPOINT:
            return item["params"][6], item["params"][4], item["params"][5]
    raise SystemExit("У плані місії немає Waypoint")


def distance(lat1, lon1, lat2, lon2):
    """Відстань між двома точками в метрах. На малих відстанях Землю вважаємо пласкою."""
    north = math.radians(lat2 - lat1) * EARTH_RADIUS
    east = math.radians(lon2 - lon1) * EARTH_RADIUS * math.cos(math.radians(lat1))
    return math.hypot(north, east)


def find_stages(rows, commands):
    """Межі етапів: зліт, політ до точки, посадка (секунди від початку CSV)."""
    start = rows[0]["time"].replace(tzinfo=timezone.utc).timestamp()
    begins = {}
    for stamp, number in commands:
        if stamp >= start:
            begins.setdefault(number, stamp - start)
    takeoff = next(row["t"] for row in rows if row["altitude"] > 0)
    landed = next(row["t"] for row in reversed(rows) if row["altitude"] > 0) + 1
    return [
        ("зліт", takeoff, begins[2], "#e8f1fb"),
        ("горизонтальний політ", begins[2], begins[3], "#eef6e9"),
        ("посадка", begins[3], landed, "#fbf0e6"),
    ]


def make_summary(rows, states):
    """Показники з таблиці 7.4."""
    def arm(armed):
        return "armed" if armed else "disarmed"

    modes = []
    for _, mode, _ in states:
        if not modes or modes[-1] != mode:
            modes.append(mode)
    takeoff = next(row for row in rows if row["altitude"] > 0)
    first, last = rows[0], rows[-1]
    return [
        ("Час зльоту", f"{takeoff['time']:%H:%M:%S} (UTC)"),
        ("Найбільша висота", f"{max(r['altitude'] for r in rows):.1f} м"),
        ("Найбільша швидкість", f"{max(r['ground_speed'] for r in rows):.1f} м/с"),
        ("Час польоту", f"{last['flight_time']} с"),
        ("Початкова координата", f"{first['lat']:.7f}, {first['lon']:.7f}"),
        ("Кінцева координата", f"{last['lat']:.7f}, {last['lon']:.7f}"),
        ("Максимальний roll", f"{max(abs(r['roll']) for r in rows):.1f} град."),
        ("Режими польоту", " → ".join(modes)),
        ("Стан arm до та після місії",
         f"До місії: {arm(states[0][2])}. Після місії: {arm(states[-1][2])}"),
    ]


def make_comparison(rows):
    """Порівняння заданих значень із фактичними."""
    height, lat, lon = read_target()
    max_height = max(row["altitude"] for row in rows)
    max_speed = max(row["ground_speed"] for row in rows)
    miss = distance(lat, lon, rows[-1]["lat"], rows[-1]["lon"])
    return [
        ("Висота", f"{height:.1f} м", f"{max_height:.1f} м", f"{abs(max_height - height):.1f} м"),
        ("Швидкість", f"{TARGET_SPEED:.1f} м/с", f"{max_speed:.1f} м/с",
         f"{abs(max_speed - TARGET_SPEED):.1f} м/с"),
        ("Цільова точка", f"{lat:.7f}, {lon:.7f}",
         f"{rows[-1]['lat']:.7f}, {rows[-1]['lon']:.7f}", f"{miss:.2f} м"),
    ]


def save_charts(rows, stages):
    times = [row["t"] for row in rows]
    for key, label, filename in CHARTS:
        values = [row[key] for row in rows]
        top = max(values) * 1.2
        figure, axes = plt.subplots(figsize=(7.2, 3.1), dpi=200)
        for name, begin, end, color in stages:
            axes.axvspan(begin, end, color=color, lw=0)
            axes.text((begin + end) / 2, top * 0.94, STAGE_LABELS[name], ha="center", va="center", fontsize=9)
        axes.plot(times, values, color="#1f5fa8", lw=1.8)
        axes.set(xlim=(0, times[-1]), ylim=(0, top), xlabel="Time since arming, s", ylabel=label)
        axes.grid(color="#cccccc", lw=0.5)
        figure.tight_layout()
        figure.savefig(RESULTS / filename)
        plt.close(figure)


def add_table(sheet, title, rows):
    """Дописує на аркуш таблицю з рамками, перший рядок – заголовок."""
    side = Side(style="thin")
    sheet.append([title])
    sheet.cell(sheet.max_row, 1).font = Font(bold=True)
    for number, values in enumerate(rows):
        sheet.append(values)
        for cell in sheet[sheet.max_row][:len(values)]:
            cell.border = Border(left=side, right=side, top=side, bottom=side)
            cell.alignment = Alignment(wrap_text=True, vertical="center")
            if number == 0:
                cell.font = Font(bold=True)
                cell.fill = PatternFill("solid", fgColor="E7ECF3")
    sheet.append([])


def save_excel(rows, summary, comparison, stages):
    book = Workbook()
    result = book.active
    result.title = "Аналіз"
    add_table(result, "Результати аналізу телеметрії", [("Показник", "Значення"), *summary])
    add_table(result, "Порівняння із завданням",
              [("Параметр", "Задано", "Фактично", "Відхилення"), *comparison])
    add_table(result, "Етапи польоту", [("Етап", "Початок, с", "Кінець, с", "Тривалість, с"),
              *[(n, round(a, 1), round(b, 1), round(b - a, 1)) for n, a, b, _ in stages]])
    for column, width in zip("ABCD", (28, 40, 26, 15)):
        result.column_dimensions[column].width = width

    data = book.create_sheet("Телеметрія")
    keys = ["t", "altitude", "air_speed", "ground_speed", "roll", "lat", "lon"]
    data.append(["t, с", "Висота, м", "Повітряна швидкість, м/с", "Наземна швидкість, м/с",
                 "Roll, град.", "Широта", "Довгота"])
    for row in rows:
        data.append([row[key] for key in keys])
    for column in "ABCDEFG":
        data.column_dimensions[column].width = 18
    for row in data.iter_rows(min_row=2):
        row[0].number_format = "0.0"
        row[5].number_format = row[6].number_format = "0.0000000"
    data.freeze_panes = "A2"

    last = data.max_row
    for index, (_, label, _) in enumerate(CHARTS):
        chart = ScatterChart()
        chart.title, chart.legend = label, None
        chart.width, chart.height = 20, 8
        chart.x_axis.title, chart.y_axis.title = "Time since arming, s", label
        chart.x_axis.number_format = "0"
        chart.x_axis.scaling.min = chart.y_axis.scaling.min = 0
        for part in (chart, chart.x_axis, chart.y_axis):
            part.title.overlay = False
        chart.x_axis.delete = chart.y_axis.delete = False
        series = Series(Reference(data, min_col=index + 2, min_row=2, max_row=last),
                        Reference(data, min_col=1, min_row=2, max_row=last))
        series.marker.symbol = "none"
        series.smooth = False
        series.graphicalProperties.line.solidFill = "1F5FA8"
        chart.series.append(series)
        result.add_chart(chart, f"F{1 + index * 17}")
    book.save(RESULTS / "analysis.xlsx")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    RESULTS.mkdir(exist_ok=True)
    csv_file, tlog_file = find_logs()
    print(f"CSV:  {csv_file.name}\nTLOG: {tlog_file.name}\n")

    rows = read_csv(csv_file)
    states, commands, counts = read_tlog(tlog_file)
    stages = find_stages(rows, commands)
    summary = make_summary(rows, states)
    comparison = make_comparison(rows)

    for name, value in summary:
        print(f"{name:<28}{value}")
    print("\nПорівняння із завданням (задано / фактично / відхилення):")
    for row in comparison:
        print("  " + " | ".join(row))
    print("\nЕтапи польоту:")
    for name, begin, end, _ in stages:
        print(f"  {name:<22}{begin:6.1f} – {end:5.1f} с, тривалість {end - begin:.1f} с")
    print("\nКількість повідомлень MAVLink від автопілота:")
    for kind in ("HEARTBEAT", "GLOBAL_POSITION_INT", "ATTITUDE", "SYS_STATUS", "GPS_RAW_INT"):
        print(f"  {kind:<22}{counts.get(kind, 0)}")

    save_charts(rows, stages)
    save_excel(rows, summary, comparison, stages)
    print(f"\nГрафіки й таблицю збережено в {RESULTS}")


if __name__ == "__main__":
    main()
