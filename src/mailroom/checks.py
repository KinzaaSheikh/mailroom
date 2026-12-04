from pydantic import BaseModel


def check_subject(issue_text: str) -> list[str]:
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


def check_issue(issue_text: str) -> list[str]:
    problems = []

    for problem in check_subject(issue_text):
        problems.append(problem)

    preview_parts = issue_text.split("Preview:", 1)
    if len(preview_parts) == 2:
        preview_line = preview_parts[1].split("\n")[0]
        preview = preview_line.strip()
        if len(preview) > 90:
            problems.append("preview is too long")

    subject = line_after(issue_text, "Subject:")
    preview = line_after(issue_text, "Preview:")
    if subject != "" and subject.lower() in preview.lower():
        problems.append("preview repeats the subject")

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


class Issue(BaseModel):
    name: str
    subject: str
    preview: str
    text: str
    links: list[str]

    def personalize(self, first_name: str) -> str:
        return self.text.replace("{{first_name}}", first_name)


def line_after(text: str, label: str) -> str:
    parts = text.split(label, 1)
    if len(parts) < 2:
        return ""
    return parts[1].split("\n")[0].strip()


def find_links(text: str) -> list[str]:
    links = []
    for part in text.split("](")[1:]:
        links.append(part.split(")")[0])
    return links


def read_issue(path: str) -> Issue:
    with open(path) as f:
        text = f.read()
    file_name = path.replace("\\", "/").split("/")[-1]
    data = {
        "name": file_name.removesuffix(".md"),
        "subject": line_after(text, "Subject:"),
        "preview": line_after(text, "Preview:"),
        "text": text,
        "links": find_links(text),
    }
    return Issue.model_validate(data)


def address_problem(address: str) -> str:
    after_scheme = address.split("://", 1)[-1]
    host_and_port = after_scheme.split("/")[0]
    host = host_and_port.split(":")[0]
    if host != "localhost":
        return f"refusing to send to {address}: only localhost is allowed"
    return ""


def recipient_problem(email: str) -> str:
    if email.endswith("@example.com") or email.endswith("@resend.dev"):
        return ""
    return f"refusing to send to {email}: only @example.com and @resend.dev are allowed"
