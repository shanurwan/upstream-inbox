# upstream-inbox

Tells me which of my threads on other people's GitHub repos need me, in the chat app I already use, and lets Claude read a
thread and draft my answer. I post the answer myself.

## Why

In November I had 82 open issues, PRs and discussions on other people's repos. GitHub's timestamps show 12 replies
that needed an answer from me: a median of 5.9 hours to answer, and 4 that waited more than a day.

My browser history has about 19 hours of 5-minute blocks with one of these threads or GitHub notifications open, on
29 days. That is an upper bound: when I labelled a random sample by hand, only 2 of the 6 blocks it flagged were really
me checking upstream threads.

## What it does

- **Watch:** every 15 minutes, list my threads with `gh` (my existing login, so it never stores a token) and rebuild each
  timeline: comments, reviews, review comments, discussion replies, merges and failing checks.
- **Triage**, with my own rules:
  - A maintainer reply, a change request or a CLA to sign is urgent.
  - A failing check I can fix is medium. Fork limits (deploy previews, label checks) are ignored.
  - After a week of silence, one nudge is allowed. After that, let it go.
  - A drive-by approval or a "thanks" on a closed thread asks nothing.
- **Deliver:** urgent and medium items as soon as they appear. Nudges wait for a Monday digest, at most 5, with repos tied
  to my current goals first (`data/focus.txt`). The channel is Telegram, Discord, or a local file.
- **Draft:** an MCP server (`needs_me`, `read_thread`, `reply_stats`) so Claude can read the thread and draft a reply.
  It has no tool that posts, closes or approves. Comment text from other people comes back in a field marked untrusted.

## Measure

`python -m inbox.baseline` computes the November baseline from GitHub. Every alert is logged with the time of the comment
that caused it, so these can be compared with the baseline after a few weeks:

- the time from a comment to the alert;
- the time from the alert to my answer;
- the hours spent checking GitHub, measured by [month-ledger](../month-ledger).

## Run

```
python -m inbox.baseline            # November baseline
python -m inbox.watch --dry         # one run, no message sent
python -m inbox.watch               # one run; schedule it every 15 minutes
claude mcp add upstream-inbox -- <repo>/.venv/Scripts/python -m inbox.server
```

## Limits

- Pushing commits is not counted as an answer, so PR answer times in the baseline are upper bounds.
- The rules cannot tell whether a non-maintainer's comment is aimed at me. They flag it as medium and Claude reads it.
- With 12 replies in the baseline month, the before/after needs a few weeks of data before it means much.
