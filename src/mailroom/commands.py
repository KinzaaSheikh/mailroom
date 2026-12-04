import sys
from datetime import date

from mailroom.subscribers import GROUPS, count_subscribers, count_in_group, count_since, parse_date, next_send_date, import_signups


def get_option(args: list[str], name: str) -> str | None:
    if name in args:
        index = args.index(name)
        return args[index + 1]
    return None


def main() -> None:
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
    elif command == "import":
        accepted, rejected = import_signups(args[1], run_date)
        for subscriber in accepted:
            print(f"accepted: {subscriber.first_name} {subscriber.last_name}")
        for name, reason in rejected:
            print(f"rejected: {name} ({reason})")
