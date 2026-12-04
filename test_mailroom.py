from datetime import date

from mailroom.subscribers import count_subscribers, count_in_group, count_since, next_send_date, parse_date
from mailroom.subscribers import import_signups
from mailroom.checks import check_subject, check_issue, read_issue
from mailroom.checks import address_problem, recipient_problem
from mailroom.sending import server_settings, send_email, email_status

import asyncio
from pathlib import Path
from collections.abc import Mapping
from typing import Any

import httpx
import resend
import resend.http_client

from mailroom.subscribers import read_subscribers
from mailroom.sending import make_plan, send_plan_at_once, PlanEntry, send_entry_with_resend, send_entry
from mailroom.sending import send_plan, sent_log, write_sent, read_sent, count_by_group, failures


def test_counts_total_subscribers() -> None:
    assert count_subscribers("data/subscribers.csv") == 24


def test_counts_subscribers_in_each_group() -> None:
    assert count_in_group("data/subscribers.csv", "tea-curious") == 8
    assert count_in_group("data/subscribers.csv", "gift-buyers") == 8
    assert count_in_group("data/subscribers.csv", "daily-drinkers") == 8


def test_counts_subscribers_joined_in_last_30_days() -> None:
    assert count_since("data/subscribers.csv", date(2026, 11, 20), 30) == 7


def test_next_send_is_first_monday_of_next_month() -> None:
    assert next_send_date(date(2026, 11, 20)) == date(2026, 12, 7)
    assert next_send_date(date(2026, 12, 7)) == date(2027, 1, 4)


def test_subject_with_no_problems() -> None:
    assert check_subject("Subject: The Steep Club opens Monday") == []


def test_subject_at_fifty_characters_has_no_problems() -> None:
    assert check_subject("Subject: Your Steep Club box ships on Monday with new teas.") == []


def test_subject_over_fifty_characters_is_too_long() -> None:
    assert check_subject("Subject: Your Steep Club box ships on Monday with fresh teas") == ["too long"]


def test_empty_subject_is_a_problem() -> None:
    assert check_subject("Subject: ") == ["empty"]


def test_subject_of_only_spaces_is_a_problem() -> None:
    assert check_subject("Subject:    ") == ["empty"]


def test_missing_subject_line_is_a_problem() -> None:
    assert check_subject("Preview: something") == ["missing"]


def test_subject_length_counts_the_emoji_as_two_characters() -> None:
    # 👍🏽 is two code points (thumbs up + skin tone), so len() counts this
    # subject as 51, even though it looks like 50 characters.
    assert check_subject("Subject: 👍🏽 Thanks for joining the Steep Club this season!!!") == ["too long"]


def test_issue_01_has_no_problems() -> None:
    with open("issues/issue-01.md") as f:
        text = f.read()
    assert check_issue(text) == []


def test_preview_over_ninety_characters_is_too_long() -> None:
    text = """Subject: The Steep Club opens Monday
Preview: Your monthly tea box, chosen by our blenders. Founding members get the first full box free.

Hi {{first_name}},

You joined our waitlist because you love good tea. On Monday, The Steep Club opens: a box of three loose-leaf teas each month, picked by our blenders and sent to your door.

As a founding member, your first box is on us. Pick your teas, skip a month whenever you like, and cancel in two clicks.

[Join The Steep Club](https://kettlebird.example/steep-club)

Steep well,
The Kettlebird Tea team

You're getting this because you joined the Kettlebird Tea waitlist.
Kettlebird Tea, {{company_address}} · Unsubscribe: {{unsubscribe_url}}"""
    assert check_issue(text) == ["preview is too long"]


def test_missing_first_name_greeting_is_a_problem() -> None:
    text = """Subject: The Steep Club opens Monday
Preview: Your monthly tea box, chosen by our blenders. Founding members get the first box free.

Hi there,

You joined our waitlist because you love good tea. On Monday, The Steep Club opens: a box of three loose-leaf teas each month, picked by our blenders and sent to your door.

As a founding member, your first box is on us. Pick your teas, skip a month whenever you like, and cancel in two clicks.

[Join The Steep Club](https://kettlebird.example/steep-club)

Steep well,
The Kettlebird Tea team

You're getting this because you joined the Kettlebird Tea waitlist.
Kettlebird Tea, {{company_address}} · Unsubscribe: {{unsubscribe_url}}"""
    assert check_issue(text) == ["missing greeting"]


def test_two_links_is_a_problem() -> None:
    text = """Subject: The Steep Club opens Monday
Preview: Your monthly tea box, chosen by our blenders. Founding members get the first box free.

Hi {{first_name}},

You joined our waitlist because you love good tea. On Monday, The Steep Club opens: a box of three loose-leaf teas each month, picked by our blenders and sent to your door.

As a founding member, your first box is on us. Pick your teas, skip a month whenever you like, and cancel in two clicks.

[Join The Steep Club](https://kettlebird.example/steep-club)

Read more about our teas on [our blog](http://kettlebird.example/blog).

Steep well,
The Kettlebird Tea team

You're getting this because you joined the Kettlebird Tea waitlist.
Kettlebird Tea, {{company_address}} · Unsubscribe: {{unsubscribe_url}}"""
    assert check_issue(text) == ["must have exactly one link"]


def test_missing_footer_and_greeting_is_two_problems() -> None:
    text = """Subject: The Steep Club opens Monday
Preview: Your monthly tea box, chosen by our blenders. Founding members get the first box free.

Hi there,

You joined our waitlist because you love good tea. On Monday, The Steep Club opens: a box of three loose-leaf teas each month, picked by our blenders and sent to your door.

As a founding member, your first box is on us. Pick your teas, skip a month whenever you like, and cancel in two clicks.

[Join The Steep Club](https://kettlebird.example/steep-club)

Steep well,
The Kettlebird Tea team

Thanks for reading!"""
    assert check_issue(text) == ["missing greeting", "missing footer"]


def test_counts_since_with_run_date_as_text() -> None:
    count_since("data/subscribers.csv", parse_date("2026-11-20"), 30)


def test_issue_01_has_one_link() -> None:
    issue = read_issue("issues/issue-01.md")
    assert issue.links == ["https://kettlebird.example/steep-club"]


def test_personalize_puts_first_name_in_and_leaves_unsubscribe_url() -> None:
    issue = read_issue("issues/issue-01.md")
    text = issue.personalize("Ayesha")
    assert "Hi Ayesha," in text
    assert "{{first_name}}" not in text
    assert "{{unsubscribe_url}}" in text


def test_import_accepts_maria_and_ines() -> None:
    accepted, rejected = import_signups("data/new-signups.csv", date(2026, 11, 20))
    names = []
    for subscriber in accepted:
        names.append(subscriber.first_name)
    assert names == ["Maria", "Ines"]


def test_import_rejects_omar_lena_kofi_hana_sara_and_tom() -> None:
    accepted, rejected = import_signups("data/new-signups.csv", date(2026, 11, 20))
    names = []
    for name, reason in rejected:
        names.append(name)
    assert names == ["Omar", "Lena", "Kofi", "Hana", "Sara", "Tom"]


def test_import_rejects_email_not_at_example_com() -> None:
    accepted, rejected = import_signups("data/new-signups.csv", date(2026, 11, 20))
    names = []
    for name, reason in rejected:
        names.append(name)
    assert "Sara" in names


def test_import_rejects_join_date_after_run_date() -> None:
    accepted, rejected = import_signups("data/new-signups.csv", date(2026, 11, 20))
    names = []
    for name, reason in rejected:
        names.append(name)
    assert "Tom" in names


def test_send_allows_the_practice_server_on_localhost() -> None:
    assert address_problem("http://localhost:4000") == ""


def test_send_refuses_an_address_that_is_not_localhost() -> None:
    assert address_problem("https://api.resend.com") != ""


def test_send_refuses_an_address_that_only_starts_with_localhost() -> None:
    assert address_problem("http://localhost.evil.example:4000") != ""


def test_send_allows_recipients_at_example_com_and_resend_dev() -> None:
    assert recipient_problem("ayesha.khan@example.com") == ""
    assert recipient_problem("delivered@resend.dev") == ""


def test_send_refuses_a_recipient_not_at_example_com_or_resend_dev() -> None:
    assert recipient_problem("sara.ali@gmail.com") != ""


def fake_server(status: int, body: dict[str, str], requests: list[httpx.Request]) -> httpx.Client:
    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(status, json=body)
    return httpx.Client(transport=httpx.MockTransport(answer))


def test_settings_come_from_the_environment() -> None:
    environment = {"RESEND_API_URL": "http://localhost:5000", "RESEND_API_KEY": "re_test"}
    assert server_settings(environment) == ("http://localhost:5000", "re_test")


def test_settings_default_to_the_practice_server() -> None:
    assert server_settings({}) == ("http://localhost:4000", "re_practice")


def test_send_posts_the_email_with_the_key_and_returns_the_id() -> None:
    requests: list[httpx.Request] = []
    client = fake_server(200, {"id": "abc123"}, requests)
    issue = read_issue("issues/issue-01.md")
    result = send_email(client, "http://localhost:4000", "re_practice", "delivered@resend.dev", issue)
    assert result == (200, "abc123")
    request = requests[0]
    assert request.method == "POST"
    assert str(request.url) == "http://localhost:4000/emails"
    assert request.headers["Authorization"] == "Bearer re_practice"
    sent = httpx.Response(200, content=request.content).json()
    assert sent["from"] == "onboarding@resend.dev"
    assert sent["to"] == "delivered@resend.dev"
    assert sent["subject"] == "The Steep Club opens Monday"
    assert sent["text"] == issue.text


def test_send_refuses_a_server_that_is_not_localhost_without_sending() -> None:
    requests: list[httpx.Request] = []
    client = fake_server(200, {"id": "abc123"}, requests)
    issue = read_issue("issues/issue-01.md")
    status, reason = send_email(client, "https://api.resend.com", "re_practice", "delivered@resend.dev", issue)
    assert status == 0
    assert "only localhost" in reason
    assert requests == []


def test_send_refuses_a_recipient_not_at_example_com_or_resend_dev_without_sending() -> None:
    requests: list[httpx.Request] = []
    client = fake_server(200, {"id": "abc123"}, requests)
    issue = read_issue("issues/issue-01.md")
    status, reason = send_email(client, "http://localhost:4000", "re_practice", "sara.ali@gmail.com", issue)
    assert status == 0
    assert "only @example.com and @resend.dev" in reason
    assert requests == []


def test_send_reports_a_server_error_with_its_message() -> None:
    requests: list[httpx.Request] = []
    client = fake_server(401, {"message": "API key is invalid"}, requests)
    issue = read_issue("issues/issue-01.md")
    result = send_email(client, "http://localhost:4000", "re_wrong", "delivered@resend.dev", issue)
    assert result == (401, "API key is invalid")


def test_email_status_gets_the_email_back_and_reads_its_last_event() -> None:
    requests: list[httpx.Request] = []
    client = fake_server(200, {"id": "abc123", "last_event": "delivered"}, requests)
    assert email_status(client, "http://localhost:4000", "re_practice", "abc123") == "delivered"
    request = requests[0]
    assert request.method == "GET"
    assert str(request.url) == "http://localhost:4000/emails/abc123"
    assert request.headers["Authorization"] == "Bearer re_practice"


def no_server() -> httpx.Client:
    def answer(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)
    return httpx.Client(transport=httpx.MockTransport(answer))


def test_send_shows_the_server_message_for_a_422_and_never_retries() -> None:
    requests: list[httpx.Request] = []
    client = fake_server(422, {"message": "Missing `subject` field."}, requests)
    issue = read_issue("issues/issue-01.md")
    result = send_email(client, "http://localhost:4000", "re_practice", "delivered@resend.dev", issue)
    assert result == (422, "Missing `subject` field.")
    assert len(requests) == 1


def test_email_status_says_the_id_is_unknown_for_a_404() -> None:
    requests: list[httpx.Request] = []
    client = fake_server(404, {"message": "Email not found"}, requests)
    status = email_status(client, "http://localhost:4000", "re_practice", "does-not-exist")
    assert "unknown" in status
    assert "does-not-exist" in status


def test_send_says_the_practice_server_is_not_running_and_how_to_start_it() -> None:
    issue = read_issue("issues/issue-01.md")
    status, reason = send_email(no_server(), "http://localhost:4000", "re_practice", "delivered@resend.dev", issue)
    assert status == 0
    assert "practice server is not running" in reason
    assert "npx emulate@0.12.3 start --service resend" in reason


def test_plan_has_one_entry_per_subscriber_starting_with_ayesha() -> None:
    issue = read_issue("issues/issue-01.md")
    plan = make_plan(issue, read_subscribers("data/subscribers.csv"), date(2026, 12, 7))
    assert plan.run_date == date(2026, 12, 7)
    assert len(plan.entries) == 24
    first = plan.entries[0]
    assert first.to == "ayesha.khan@example.com"
    assert first.subject == "The Steep Club opens Monday"
    assert "Hi Ayesha" in first.text
    assert "12 Leaf Lane, Portland, OR 97201" in first.text
    assert "https://kettlebird.example/unsubscribe" in first.text
    assert "{{" not in first.text


def test_sending_at_once_keeps_the_plan_order() -> None:
    issue = read_issue("issues/issue-01.md")
    plan = make_plan(issue, read_subscribers("data/subscribers.csv"), date(2026, 12, 7))
    order: list[str] = []
    for entry in plan.entries:
        order.append(entry.to)

    async def answer(request: httpx.Request) -> httpx.Response:
        to = httpx.Response(200, content=request.content).json()["to"]
        # The earliest entries answer slowest, so they finish last.
        await asyncio.sleep(0.001 * (len(order) - order.index(to)))
        return httpx.Response(200, json={"id": "id-" + to})

    async def run() -> list[tuple[int, str]]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as client:
            return await send_plan_at_once(client, "http://localhost:4000", "re_practice", plan, 0, 5)

    results = asyncio.run(run())
    expected: list[tuple[int, str]] = []
    for to in order:
        expected.append((200, "id-" + to))
    assert results == expected


def test_sending_at_once_never_runs_more_than_five() -> None:
    issue = read_issue("issues/issue-01.md")
    plan = make_plan(issue, read_subscribers("data/subscribers.csv"), date(2026, 12, 7))
    running = [0]
    most = [0]

    async def answer(request: httpx.Request) -> httpx.Response:
        running[0] += 1
        most[0] = max(most[0], running[0])
        await asyncio.sleep(0.01)
        running[0] -= 1
        return httpx.Response(200, json={"id": "abc123"})

    async def run() -> list[tuple[int, str]]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as client:
            return await send_plan_at_once(client, "http://localhost:4000", "re_practice", plan, 0, 5)

    results = asyncio.run(run())
    assert len(results) == 24
    assert most[0] <= 5


class FakeResendClient(resend.http_client.HTTPClient):
    def __init__(self, status: int, body: dict[str, str]) -> None:
        self.status = status
        self.body = body
        self.calls: list[tuple[str, str, Mapping[str, str], object]] = []

    def request(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str],
        json: dict[str, object] | list[object] | None = None,
        files: dict[str, Any] | None = None,
        data: dict[str, str] | None = None,
    ) -> tuple[bytes, int, Mapping[str, str]]:
        self.calls.append((method, url, headers, json))
        content = httpx.Response(self.status, json=self.body).content
        return content, self.status, {"content-type": "application/json"}


def test_resend_package_sends_the_same_email_and_returns_the_id() -> None:
    fake = FakeResendClient(200, {"id": "abc123"})
    resend.default_http_client = fake
    issue = read_issue("issues/issue-01.md")
    entry = PlanEntry(to="delivered@resend.dev", subject=issue.subject, text=issue.text, idempotency_key="issue-01/delivered@resend.dev")
    assert send_entry_with_resend("http://localhost:4000", "re_practice", entry) == (200, "abc123")
    method, url, headers, sent = fake.calls[0]
    assert method == "post"
    assert url == "http://localhost:4000/emails"
    assert headers["Authorization"] == "Bearer re_practice"
    assert headers["Idempotency-Key"] == "issue-01/delivered@resend.dev"
    assert sent == {"from": "onboarding@resend.dev", "to": "delivered@resend.dev", "subject": issue.subject, "text": issue.text}


def test_resend_package_shows_the_server_message_for_a_422_once() -> None:
    fake = FakeResendClient(422, {"statusCode": "422", "name": "validation_error", "message": "Missing `subject` field."})
    resend.default_http_client = fake
    entry = PlanEntry(to="delivered@resend.dev", subject="", text="Hello", idempotency_key="test/delivered@resend.dev")
    assert send_entry_with_resend("http://localhost:4000", "re_practice", entry) == (422, "Missing `subject` field.")
    assert len(fake.calls) == 1


def test_resend_package_refuses_a_server_that_is_not_localhost_without_sending() -> None:
    fake = FakeResendClient(200, {"id": "abc123"})
    resend.default_http_client = fake
    entry = PlanEntry(to="delivered@resend.dev", subject="Hi", text="Hello", idempotency_key="test/delivered@resend.dev")
    status, reason = send_entry_with_resend("https://api.resend.com", "re_practice", entry)
    assert status == 0
    assert "only localhost" in reason
    assert fake.calls == []


def answers_in_turn(answers: list[httpx.Response | None], requests: list[httpx.Request]) -> httpx.Client:
    # None means: no connection on this try.
    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        response = answers[len(requests) - 1]
        if response is None:
            raise httpx.ConnectError("Connection refused", request=request)
        return response
    return httpx.Client(transport=httpx.MockTransport(answer))


def issue_01_entry() -> PlanEntry:
    issue = read_issue("issues/issue-01.md")
    return make_plan(issue, read_subscribers("data/subscribers.csv"), date(2026, 12, 7)).entries[0]


def test_issue_name_comes_from_its_file() -> None:
    assert read_issue("issues/issue-01.md").name == "issue-01"


def test_idempotency_key_is_made_from_the_issue_and_the_recipient() -> None:
    requests: list[httpx.Request] = []
    client = fake_server(200, {"id": "abc123"}, requests)
    send_entry(client, "http://localhost:4000", "re_practice", issue_01_entry(), [0, 0])
    send_entry(client, "http://localhost:4000", "re_practice", issue_01_entry(), [0, 0])
    assert requests[0].headers["Idempotency-Key"] == "issue-01/ayesha.khan@example.com"
    assert requests[1].headers["Idempotency-Key"] == "issue-01/ayesha.khan@example.com"


def test_retries_after_no_connection_at_most_three_tries() -> None:
    requests: list[httpx.Request] = []
    client = answers_in_turn([None, None, None, None], requests)
    status, reason = send_entry(client, "http://localhost:4000", "re_practice", issue_01_entry(), [0, 0])
    assert len(requests) == 3
    assert status == 0
    assert "practice server is not running" in reason


def test_retries_after_a_timeout() -> None:
    requests: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if len(requests) == 1:
            raise httpx.ReadTimeout("timed out", request=request)
        return httpx.Response(200, json={"id": "abc123"})

    client = httpx.Client(transport=httpx.MockTransport(answer))
    assert send_entry(client, "http://localhost:4000", "re_practice", issue_01_entry(), [0, 0]) == (200, "abc123")
    assert len(requests) == 2


def test_retries_after_a_429_and_a_5xx_then_sends() -> None:
    requests: list[httpx.Request] = []
    answers: list[httpx.Response | None] = [
        httpx.Response(429, json={"message": "Too many requests"}),
        httpx.Response(503, json={"message": "Unavailable"}),
        httpx.Response(200, json={"id": "abc123"}),
    ]
    client = answers_in_turn(answers, requests)
    assert send_entry(client, "http://localhost:4000", "re_practice", issue_01_entry(), [0, 0]) == (200, "abc123")
    assert len(requests) == 3


def test_retry_keeps_the_same_idempotency_key() -> None:
    requests: list[httpx.Request] = []
    answers: list[httpx.Response | None] = [None, httpx.Response(200, json={"id": "abc123"})]
    client = answers_in_turn(answers, requests)
    send_entry(client, "http://localhost:4000", "re_practice", issue_01_entry(), [0, 0])
    assert requests[0].headers["Idempotency-Key"] == requests[1].headers["Idempotency-Key"]


def test_never_retries_a_4xx() -> None:
    for status in [400, 401, 404, 409, 422]:
        requests: list[httpx.Request] = []
        client = fake_server(status, {"message": "no"}, requests)
        assert send_entry(client, "http://localhost:4000", "re_practice", issue_01_entry(), [0, 0]) == (status, "no")
        assert len(requests) == 1


def test_sending_at_once_also_retries_a_5xx() -> None:
    issue = read_issue("issues/issue-01.md")
    plan = make_plan(issue, read_subscribers("data/subscribers.csv"), date(2026, 12, 7))
    tries: list[str] = []

    async def answer(request: httpx.Request) -> httpx.Response:
        to = httpx.Response(200, content=request.content).json()["to"]
        tries.append(to)
        if tries.count(to) == 1:
            return httpx.Response(503, json={"message": "Unavailable"})
        return httpx.Response(200, json={"id": "id-" + to})

    async def run() -> list[tuple[int, str]]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as client:
            return await send_plan_at_once(client, "http://localhost:4000", "re_practice", plan, 0, 5, [0, 0])

    results = asyncio.run(run())
    assert len(tries) == 48
    assert results[0] == (200, "id-ayesha.khan@example.com")


def test_report_after_sending_to_all_24_says_8_per_group_and_no_failures(tmp_path: Path) -> None:
    subscribers = read_subscribers("data/subscribers.csv")
    plan = make_plan(read_issue("issues/issue-01.md"), subscribers, date(2026, 12, 7))
    requests: list[httpx.Request] = []
    results = send_plan(fake_server(200, {"id": "abc123"}, requests), "http://localhost:4000", "re_practice", plan, 0)
    sent_path = str(tmp_path / "sent.json")
    write_sent(sent_log(plan, results), sent_path)

    log = read_sent(sent_path)
    assert len(log.emails) == 24
    assert log.emails[0].id == "abc123"
    assert log.emails[0].to == "ayesha.khan@example.com"
    assert log.emails[0].status == 200
    assert count_by_group(log, subscribers) == {"tea-curious": 8, "gift-buyers": 8, "daily-drinkers": 8}
    assert failures(log) == []
