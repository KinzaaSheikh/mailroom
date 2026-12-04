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


class PlanEntry(BaseModel):
    to: str
    subject: str
    text: str


class Plan(BaseModel):
    run_date: date
    entries: list[PlanEntry]


def server_settings(environment: dict[str, str]) -> tuple[str, str]:
    url = environment.get("RESEND_API_URL", "http://localhost:4000")
    key = environment.get("RESEND_API_KEY", "re_practice")
    return url, key


def make_plan(issue: Issue, subscribers: list[Subscriber], run_date: date) -> Plan:
    entries = []
    for subscriber in subscribers:
        text = issue.personalize(subscriber.first_name)
        text = text.replace("{{company_address}}", COMPANY_ADDRESS)
        text = text.replace("{{unsubscribe_url}}", UNSUBSCRIBE_URL)
        entries.append(PlanEntry(to=subscriber.email, subject=issue.subject, text=text))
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


def read_answer(response: httpx.Response) -> tuple[int, str]:
    if response.status_code == 200:
        return 200, response.json()["id"]
    # Every other status, 422 included, is reported once and never retried.
    return response.status_code, server_message(response)


def send_entry(client: httpx.Client, url: str, key: str, entry: PlanEntry) -> tuple[int, str]:
    problem = send_problem(url, entry.to)
    if problem:
        return 0, problem
    try:
        response = client.post(f"{url}/emails", headers={"Authorization": f"Bearer {key}"}, json=email_body(entry))
    except httpx.ConnectError:
        return 0, not_running(url)
    return read_answer(response)


def send_entry_with_resend(url: str, key: str, entry: PlanEntry) -> tuple[int, str]:
    problem = send_problem(url, entry.to)
    if problem:
        return 0, problem
    resend.api_url = url
    resend.api_key = key
    params: resend.Emails.SendParams = {"from": SENDER, "to": entry.to, "subject": entry.subject, "text": entry.text}
    try:
        sent = resend.Emails.send(params)
    except ResendError as error:
        if error.error_type == "HttpClientError":
            return 0, not_running(url)
        # Every other status, 422 included, is reported once and never retried.
        return int(error.code), error.message
    return 200, sent["id"]


def send_email(client: httpx.Client, url: str, key: str, to: str, issue: Issue) -> tuple[int, str]:
    entry = PlanEntry(to=to, subject=issue.subject, text=issue.text)
    return send_entry(client, url, key, entry)


def send_plan(client: httpx.Client, url: str, key: str, plan: Plan, latency: float) -> list[tuple[int, str]]:
    results = []
    for entry in plan.entries:
        time.sleep(latency)
        results.append(send_entry(client, url, key, entry))
    return results


async def send_entry_at_once(
    client: httpx.AsyncClient, url: str, key: str, entry: PlanEntry, latency: float, limit: asyncio.Semaphore
) -> tuple[int, str]:
    problem = send_problem(url, entry.to)
    if problem:
        return 0, problem
    async with limit:
        await asyncio.sleep(latency)
        try:
            response = await client.post(
                f"{url}/emails", headers={"Authorization": f"Bearer {key}"}, json=email_body(entry)
            )
        except httpx.ConnectError:
            return 0, not_running(url)
    return read_answer(response)


async def send_plan_at_once(
    client: httpx.AsyncClient, url: str, key: str, plan: Plan, latency: float, at_once: int
) -> list[tuple[int, str]]:
    limit = asyncio.Semaphore(at_once)
    jobs = []
    for entry in plan.entries:
        jobs.append(send_entry_at_once(client, url, key, entry, latency, limit))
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
