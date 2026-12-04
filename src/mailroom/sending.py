import httpx

from mailroom.checks import Issue, address_problem, recipient_problem

START_COMMAND = "npx emulate@0.12.3 start --service resend"


def server_settings(environment: dict[str, str]) -> tuple[str, str]:
    url = environment.get("RESEND_API_URL", "http://localhost:4000")
    key = environment.get("RESEND_API_KEY", "re_practice")
    return url, key


def not_running(url: str) -> str:
    return f"The practice server is not running at {url}. Start it with: {START_COMMAND}"


def server_message(response: httpx.Response) -> str:
    body = response.json()
    return str(body.get("message", response.text))


def send_email(client: httpx.Client, url: str, key: str, to: str, issue: Issue) -> tuple[int, str]:
    problem = address_problem(url)
    if problem:
        return 0, problem
    problem = recipient_problem(to)
    if problem:
        return 0, problem

    email = {
        "from": "onboarding@resend.dev",
        "to": to,
        "subject": issue.subject,
        "text": issue.text,
    }
    try:
        response = client.post(f"{url}/emails", headers={"Authorization": f"Bearer {key}"}, json=email)
    except httpx.ConnectError:
        return 0, not_running(url)

    if response.status_code == 200:
        return 200, response.json()["id"]
    # Every other status, 422 included, is reported once and never retried.
    return response.status_code, server_message(response)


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
