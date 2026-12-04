from datetime import date

from mailroom.subscribers import count_subscribers, count_in_group, count_since, next_send_date, parse_date
from mailroom.subscribers import import_signups
from mailroom.checks import check_subject, check_issue, read_issue
from mailroom.checks import address_problem, recipient_problem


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
