from mailroom import count_subscribers, count_in_group

assert count_subscribers("data/subscribers.csv") == 24
assert count_in_group("data/subscribers.csv", "tea-curious") == 8
assert count_in_group("data/subscribers.csv", "gift-buyers") == 8
assert count_in_group("data/subscribers.csv", "daily-drinkers") == 8

print("All checks passed.")
