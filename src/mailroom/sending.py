import asyncio
import time
from datetime import date

import httpx
import resend
from resend.exceptions import ResendError
from pydantic import BaseModel

from mailroom.checks import Issue, address_problem, recipient_problem
from mailroom.subscribers import Subscriber

START_COMMAND = "npx emulate@0.12.3 start --service resend"
SENDER = "onboarding@resend.dev"
COMPANY_ADDRESS = "12 Leaf Lane, Portland, OR 97201"
UNSUBSCRIBE_URL = "https://kettlebird.example/unsubscribe"
# Seconds to wait before the 2nd and the 3rd try: at most 3 tries in all.
WAITS = [1.0, 2.0]


class PlanEntry(BaseModel):
    to: str
    subject: str
    text: str
    idempotency_key: str


class Plan(BaseModel):
    run_date: date
    entries: list[PlanEntry]


def server_settings(environment: dict[str, str]) -> tuple[str, str]:
    url = environment.get("RESEND_API_URL", "http://localhost:4000")
    key = environment.get("RESEND_API_KEY", "re_practice")
    return url, key


def idempotency_key(issue: Issue, to: str) -> str:
    return f"{issue.name}/{to}"


def make_plan(issue: Issue, subscribers: list[Subscriber], run_date: date) -> Plan:
    entries = []
    for subscriber in subscribers:
        text = issue.personalize(subscriber.first_name)
        text = text.replace("{{company_address}}", COMPANY_ADDRESS)
        text = text.replace("{{unsubscribe_url}}", UNSUBSCRIBE_URL)
        key = idempotency_key(issue, subscriber.email)
        entries.append(PlanEntry(to=subscriber.email, subject=issue.subject, text=text, idempotency_key=key))
    return Plan(run_date=run_date, entries=entries)


def not_running(url: str) -> str:
    return f"The practice server is not running at {url}. Start it with: {START_COMMAND}"


def server_message(response: httpx.Response) -> str:
    body = response.json()
    return str(body.get("message", response.text))


def send_problem(url: str, to: str) -> str:
    problem = address_problem(url)
    if problem:
        return problem
    return recipient_problem(to)


def email_body(entry: PlanEntry) -> dict[str, str]:
    return {"from": SENDER, "to": entry.to, "subject": entry.subject, "text": entry.text}


def timed_out(url: str) -> str:
    return f"The practice server at {url} did not answer in time."


def send_headers(key: str, entry: PlanEntry) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}", "Idempotency-Key": entry.idempotency_key}


def read_answer(response: httpx.Response) -> tuple[int, str]:
    if response.status_code == 200:
        return 200, response.json()["id"]
    return response.status_code, server_message(response)


def can_succeed_later(status: int) -> bool:
    # 0 means no connection or a timeout. A 4xx other than 429 is never retried.
    return status == 0 or status == 429 or status >= 500


def try_once(client: httpx.Client, url: str, key: str, entry: PlanEntry) -> tuple[int, str]:
    try:
        response = client.post(f"{url}/emails", headers=send_headers(key, entry), json=email_body(entry))
    except httpx.ConnectError:
        return 0, not_running(url)
    except httpx.TimeoutException:
        return 0, timed_out(url)
    return read_answer(response)


def send_entry(client: httpx.Client, url: str, key: str, entry: PlanEntry, waits: list[float] = WAITS) -> tuple[int, str]:
    problem = send_problem(url, entry.to)
    if problem:
        return 0, problem
    status, result = try_once(client, url, key, entry)
    for wait in waits:
        if not can_succeed_later(status):
            break
        time.sleep(wait)
        status, result = try_once(client, url, key, entry)
    return status, result


def send_entry_with_resend(url: str, key: str, entry: PlanEntry) -> tuple[int, str]:
    problem = send_problem(url, entry.to)
    if problem:
        return 0, problem
    resend.api_url = url
    resend.api_key = key
    params: resend.Emails.SendParams = {"from": SENDER, "to": entry.to, "subject": entry.subject, "text": entry.text}
    options: resend.Emails.SendOptions = {"idempotency_key": entry.idempotency_key}
    try:
        sent = resend.Emails.send(params, options)
    except ResendError as error:
        if error.error_type == "HttpClientError":
            return 0, not_running(url)
        return int(error.code), error.message
    return 200, sent["id"]


def send_email(client: httpx.Client, url: str, key: str, to: str, issue: Issue) -> tuple[int, str]:
    entry = PlanEntry(to=to, subject=issue.subject, text=issue.text, idempotency_key=idempotency_key(issue, to))
    return send_entry(client, url, key, entry)


def send_plan(
    client: httpx.Client, url: str, key: str, plan: Plan, latency: float, waits: list[float] = WAITS
) -> list[tuple[int, str]]:
    results = []
    for entry in plan.entries:
        time.sleep(latency)
        results.append(send_entry(client, url, key, entry, waits))
    return results


async def try_once_at_once(
    client: httpx.AsyncClient, url: str, key: str, entry: PlanEntry, latency: float, limit: asyncio.Semaphore
) -> tuple[int, str]:
    async with limit:
        await asyncio.sleep(latency)
        try:
            response = await client.post(f"{url}/emails", headers=send_headers(key, entry), json=email_body(entry))
        except httpx.ConnectError:
            return 0, not_running(url)
        except httpx.TimeoutException:
            return 0, timed_out(url)
    return read_answer(response)


async def send_entry_at_once(
    client: httpx.AsyncClient,
    url: str,
    key: str,
    entry: PlanEntry,
    latency: float,
    limit: asyncio.Semaphore,
    waits: list[float],
) -> tuple[int, str]:
    problem = send_problem(url, entry.to)
    if problem:
        return 0, problem
    status, result = await try_once_at_once(client, url, key, entry, latency, limit)
    for wait in waits:
        if not can_succeed_later(status):
            break
        # The wait happens outside the limit, so a waiting email does not hold a place.
        await asyncio.sleep(wait)
        status, result = await try_once_at_once(client, url, key, entry, latency, limit)
    return status, result


async def send_plan_at_once(
    client: httpx.AsyncClient,
    url: str,
    key: str,
    plan: Plan,
    latency: float,
    at_once: int,
    waits: list[float] = WAITS,
) -> list[tuple[int, str]]:
    limit = asyncio.Semaphore(at_once)
    jobs = []
    for entry in plan.entries:
        jobs.append(send_entry_at_once(client, url, key, entry, latency, limit, waits))
    # gather gives the results back in the order the jobs were given, not the order they finished.
    return list(await asyncio.gather(*jobs))


def email_status(client: httpx.Client, url: str, key: str, email_id: str) -> str:
    problem = address_problem(url)
    if problem:
        return problem
    try:
        response = client.get(f"{url}/emails/{email_id}", headers={"Authorization": f"Bearer {key}"})
    except httpx.ConnectError:
        return not_running(url)

    if response.status_code == 200:
        return response.json()["last_event"]
    if response.status_code == 404:
        return f"unknown id: no email with the id {email_id}"
    return f"{response.status_code}: {server_message(response)}"


class SentEmail(BaseModel):
    id: str
    to: str
    status: int
    error: str = ""


class SentLog(BaseModel):
    run_date: date
    emails: list[SentEmail]


def sent_log(plan: Plan, results: list[tuple[int, str]]) -> SentLog:
    emails = []
    for entry, (status, result) in zip(plan.entries, results):
        if status == 200:
            emails.append(SentEmail(id=result, to=entry.to, status=status))
        else:
            emails.append(SentEmail(id="", to=entry.to, status=status, error=result))
    return SentLog(run_date=plan.run_date, emails=emails)


def write_sent(log: SentLog, path: str) -> None:
    with open(path, "w") as f:
        f.write(log.model_dump_json(indent=2))


def read_sent(path: str) -> SentLog:
    with open(path) as f:
        return SentLog.model_validate_json(f.read())


def count_by_group(log: SentLog, subscribers: list[Subscriber]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for subscriber in subscribers:
        counts[subscriber.group] = 0
    for email in log.emails:
        if email.status != 200:
            continue
        for subscriber in subscribers:
            if subscriber.email == email.to:
                counts[subscriber.group] += 1
    return counts


def failures(log: SentLog) -> list[SentEmail]:
    failed = []
    for email in log.emails:
        if email.status != 200:
            failed.append(email)
    return failed
