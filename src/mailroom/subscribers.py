from datetime import date, datetime, timedelta

GROUPS = ["tea-curious", "gift-buyers", "daily-drinkers"]


def read_rows(path: str) -> list[list[str]]:
    file = open(path)
    lines = file.readlines()
    file.close()

    rows = []
    for line in lines[1:]:
        line = line.strip()
        if line:
            rows.append(line.split(","))
    return rows


def count_subscribers(path: str) -> int:
    return len(read_rows(path))


def count_in_group(path: str, group: str) -> int:
    count = 0
    for row in read_rows(path):
        if row[3] == group:
            count += 1
    return count


def parse_date(text: str) -> date:
    return datetime.strptime(text, "%Y-%m-%d").date()


def count_since(path: str, run_date: date, days: int) -> int:
    count = 0
    for row in read_rows(path):
        joined = parse_date(row[4])
        if 0 <= (run_date - joined).days <= days:
            count += 1
    return count


def next_send_date(run_date: date) -> date:
    if run_date.month == 12:
        next_month = date(run_date.year + 1, 1, 1)
    else:
        next_month = date(run_date.year, run_date.month + 1, 1)

    while next_month.weekday() != 0:
        next_month += timedelta(days=1)
    return next_month
