from datetime import date, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, ValidationError

GROUPS = ["tea-curious", "gift-buyers", "daily-drinkers"]


class Subscriber(BaseModel):
    first_name: str
    last_name: str
    email: EmailStr
    group: Literal["tea-curious", "gift-buyers", "daily-drinkers"]
    joined_on: date
    consent: str = Field(min_length=1)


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


def our_rules_problem(subscriber: Subscriber, run_date: date) -> str:
    if not subscriber.email.endswith("@example.com"):
        return "email: must be an @example.com address"
    if subscriber.joined_on > run_date:
        return f"joined_on: {subscriber.joined_on} is after the run date {run_date}"
    return ""


def import_signups(path: str, run_date: date) -> tuple[list[Subscriber], list[tuple[str, str]]]:
    accepted = []
    rejected = []
    for row in read_rows(path):
        data = {
            "first_name": row[0],
            "last_name": row[1],
            "email": row[2],
            "group": row[3],
            "joined_on": row[4],
            "consent": row[5],
        }
        try:
            subscriber = Subscriber.model_validate(data)
            problem = our_rules_problem(subscriber, run_date)
            if problem:
                rejected.append((subscriber.first_name, problem))
            else:
                accepted.append(subscriber)
        except ValidationError as error:
            first_problem = error.errors()[0]
            reason = f"{first_problem['loc'][0]}: {first_problem['msg']}"
            rejected.append((row[0], reason))
    return accepted, rejected


def read_subscribers(path: str) -> list[Subscriber]:
    subscribers = []
    for row in read_rows(path):
        data = {
            "first_name": row[0],
            "last_name": row[1],
            "email": row[2],
            "group": row[3],
            "joined_on": row[4],
            "consent": row[5],
        }
        subscribers.append(Subscriber.model_validate(data))
    return subscribers
