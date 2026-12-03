import sys
from datetime import date, datetime, timedelta

GROUPS = ["tea-curious", "gift-buyers", "daily-drinkers"]


def read_rows(path):
    file = open(path)
    lines = file.readlines()
    file.close()

    rows = []
    for line in lines[1:]:
        line = line.strip()
        if line:
            rows.append(line.split(","))
    return rows


def count_subscribers(path):
    return len(read_rows(path))


def count_in_group(path, group):
    count = 0
    for row in read_rows(path):
        if row[3] == group:
            count += 1
    return count


def parse_date(text):
    return datetime.strptime(text, "%Y-%m-%d").date()


def count_since(path, run_date, days):
    count = 0
    for row in read_rows(path):
        joined = parse_date(row[4])
        if 0 <= (run_date - joined).days <= days:
            count += 1
    return count


def next_send_date(run_date):
    if run_date.month == 12:
        next_month = date(run_date.year + 1, 1, 1)
    else:
        next_month = date(run_date.year, run_date.month + 1, 1)

    while next_month.weekday() != 0:
        next_month += timedelta(days=1)
    return next_month


def get_option(args, name):
    if name in args:
        index = args.index(name)
        return args[index + 1]
    return None


if __name__ == "__main__":
    args = sys.argv[1:]
    command = args[0]
    path = "data/subscribers.csv"

    run_date_text = get_option(args, "--run-date")
    if run_date_text:
        run_date = parse_date(run_date_text)
    else:
        run_date = date.today()

    if command == "subscribers":
        since_days_text = get_option(args, "--since-days")
        if since_days_text:
            days = int(since_days_text)
            print(f"Subscribers in the last {days} days: {count_since(path, run_date, days)}")
        else:
            print(f"Total subscribers: {count_subscribers(path)}")
            for group in GROUPS:
                print(f"{group}: {count_in_group(path, group)}")
    elif command == "next-send":
        print(f"Next send: {next_send_date(run_date)}")
