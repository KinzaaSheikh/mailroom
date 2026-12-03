import sys

GROUPS = ["tea-curious", "gift-buyers", "daily-drinkers"]


def read_rows(path):
    file = open(path)
    lines = file.readlines()
    file.close()

    rows = []
    for line in lines[1:]:
        line = line.strip()
        if line:
            rows.append(line.split(","))
    return rows


def count_subscribers(path):
    return len(read_rows(path))


def count_in_group(path, group):
    count = 0
    for row in read_rows(path):
        if row[3] == group:
            count += 1
    return count


if __name__ == "__main__":
    command = sys.argv[1]
    if command == "subscribers":
        path = "data/subscribers.csv"
        print(f"Total subscribers: {count_subscribers(path)}")
        for group in GROUPS:
            print(f"{group}: {count_in_group(path, group)}")
