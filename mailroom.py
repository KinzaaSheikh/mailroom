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


def check_subject(issue_text):
    problems = []
    parts = issue_text.split("Subject:", 1)
    if len(parts) < 2:
        problems.append("missing")
        return problems

    line = parts[1].split("\n")[0]
    subject = line.strip()
    if subject == "":
        problems.append("empty")
    elif len(subject) > 50:
        problems.append("too long")
    return problems


def check_issue(issue_text):
    problems = []

    for problem in check_subject(issue_text):
        problems.append(problem)

    preview_parts = issue_text.split("Preview:", 1)
    if len(preview_parts) == 2:
        preview_line = preview_parts[1].split("\n")[0]
        preview = preview_line.strip()
        if len(preview) > 90:
            problems.append("preview is too long")

    if "{{first_name}}" not in issue_text:
        problems.append("missing greeting")

    link_count = len(issue_text.split("](http")) - 1
    if link_count != 1:
        problems.append("must have exactly one link")

    has_signoff_line = "You're getting this because" in issue_text
    has_unsubscribe = "Unsubscribe: {{unsubscribe_url}}" in issue_text
    if not has_signoff_line or not has_unsubscribe:
        problems.append("missing footer")

    return problems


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
