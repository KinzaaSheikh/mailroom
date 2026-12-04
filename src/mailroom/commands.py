import asyncio
import os
import sys
import time
from datetime import date

import httpx

from mailroom.checks import check_issue, read_issue
from mailroom.sending import Plan, server_settings, send_email, email_status, make_plan, send_plan, send_plan_at_once
from mailroom.sending import sent_log, write_sent, read_sent, count_by_group, failures

from mailroom.subscribers import GROUPS, count_subscribers, count_in_group, count_since, parse_date, next_send_date, import_signups, read_subscribers


def get_option(args: list[str], name: str) -> str | None:
    if name in args:
        index = args.index(name)
        return args[index + 1]
    return None


async def send_all_at_once(url: str, key: str, plan: Plan, latency: float, at_once: int) -> list[tuple[int, str]]:
    async with httpx.AsyncClient() as client:
        return await send_plan_at_once(client, url, key, plan, latency, at_once)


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
    elif command == "send-one":
        to = get_option(args, "--to")
        if to is None:
            print("Usage: mailroom send-one <issue> --to <address>")
            return
        issue = read_issue(args[1])
        url, key = server_settings(dict(os.environ))
        client = httpx.Client()
        status, result = send_email(client, url, key, to, issue)
        if status != 200:
            print(f"Not sent ({status}): {result}")
            return
        print(f"Status: {status}")
        print(f"Id: {result}")
        print(f"Email status: {email_status(client, url, key, result)}")
    elif command == "send":
        issue = read_issue(args[1])
        problems = check_issue(issue.text)
        if problems:
            print("Not sent. The issue has problems:")
            for problem in problems:
                print(f"  {problem}")
            return
        plan = make_plan(issue, read_subscribers(path), run_date)
        url, key = server_settings(dict(os.environ))
        latency_text = get_option(args, "--latency")
        latency = float(latency_text) if latency_text else 0.0
        at_once_text = get_option(args, "--at-once")

        start = time.perf_counter()
        if at_once_text:
            results = asyncio.run(send_all_at_once(url, key, plan, latency, int(at_once_text)))
        else:
            results = send_plan(httpx.Client(), url, key, plan, latency)
        seconds = time.perf_counter() - start

        sent = 0
        for entry, (status, result) in zip(plan.entries, results):
            if status == 200:
                sent += 1
            else:
                print(f"Not sent to {entry.to} ({status}): {result}")
        print(f"Sent {sent} of {len(plan.entries)} in {seconds:.2f} seconds")
        os.makedirs("outbox", exist_ok=True)
        write_sent(sent_log(plan, results), "outbox/sent.json")
        print("Wrote outbox/sent.json")
    elif command == "report":
        log = read_sent("outbox/sent.json")
        print(f"Report for the send on {log.run_date}")
        counts = count_by_group(log, read_subscribers(path))
        for group in GROUPS:
            print(f"{group}: {counts[group]}")
        failed = failures(log)
        if failed:
            print(f"Failures: {len(failed)}")
            for email in failed:
                print(f"  {email.to} ({email.status}): {email.error}")
        else:
            print("Failures: none")
