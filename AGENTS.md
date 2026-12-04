# Mailroom: rules

Mailroom is a command-line tool for one newsletter: Kettlebird Tea's Steep Club.
It reads the subscribers, checks an issue, and sends it to a practice mail server.

## Project rules

- Use uv for everything.
- Python 3.12 or newer.
- Never use a real person's email address. Use @example.com for subscribers,
  and @resend.dev for practice sends.
- Sending works only against localhost. The code refuses any other address.
- The key and the server address come from the environment
  (RESEND_API_KEY, RESEND_API_URL), never from the code.
- Handle each server status on purpose. Never retry a 4xx.
- Retry only what can succeed later (no connection, a timeout, a 429, a 5xx),
  at most 3 tries with growing waits. Every send has an idempotency key.
- Send with a limit on how many requests run at once.
- Commit and push after every step.
- Every change goes on a branch and arrives as a pull request.
- A pull request shows its evidence: it fills in the template in
  .github/pull_request_template.md with the real output of pytest, pyright
  and mailroom check, pasted as it ran, never retyped or summarized.
- The checks must pass before a merge. The `checks` workflow
  (.github/workflows/checks.yml) runs uv sync, pytest, pyright and
  mailroom check on every issue for each pull request. master is protected:
  it takes changes only through a pull request whose checks passed.
- One module per job, in src/mailroom: subscribers and dates, the checks,
  sending, and the commands. Only the commands module prints.
- Pass Subscriber and Issue objects around, never raw rows or raw text.
- Data from outside goes through the model before any code uses it.
- Every function has type hints, and pyright must be clean
  (`uv run pyright` shows 0 errors).

## How I learn

- I am new to Python.
- I have completed up to 14.4 of https://agentfactory.panaversity.org/building-ai-workers/programming-fundamentals/
  and I update this number as I learn.
- Write only with what I have learned. If something new would really help,
  stop and tell me its name in one line. I decide.
- When the code uses something new, show me that piece first and ask me to
  predict what it does. Stay quiet while I guess. Then run it, and explain a
  line only when I ask.
- Behaviors first. I give the expected answers, you write them as tests,
  show them failing, then write the code. The checks are now pytest tests
  (test_mailroom.py), one per behavior, named for the behavior it checks.
- Never read today's date inside the logic. Pass the run date in.
- When something breaks, show me the full error before changing anything.
- I decide the test cases and their answers. Never change an expected
  answer to make a test pass.
- Subject/preview length is counted as Python's len() counts it (code
  points), not as a person would see it. An emoji built from more than
  one code point (like 👍🏽) can count as longer than it looks.
