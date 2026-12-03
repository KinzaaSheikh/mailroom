from datetime import date

from mailroom import count_subscribers, count_in_group, count_since, next_send_date

assert count_subscribers("data/subscribers.csv") == 24
assert count_in_group("data/subscribers.csv", "tea-curious") == 8
assert count_in_group("data/subscribers.csv", "gift-buyers") == 8
assert count_in_group("data/subscribers.csv", "daily-drinkers") == 8

assert count_since("data/subscribers.csv", date(2026, 11, 20), 30) == 7

assert next_send_date(date(2026, 11, 20)) == date(2026, 12, 7)
assert next_send_date(date(2026, 12, 7)) == date(2027, 1, 4)

print("All checks passed.")
