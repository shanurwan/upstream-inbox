"""One run of the watcher: fetch threads, triage, and send only what is new since the last run.

Run it on a schedule (every 15 minutes). Each alert is logged with the time it was sent, so the delay between a
maintainer's comment and the alert, and between the alert and the person's answer, can be measured later.
"""
import json, os, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .github import fetch_all, my_threads
from .notify import send
from .triage import PRIORITY, triage

MYT = timezone(timedelta(hours=8))
DIGEST_MAX = 5

DATA = Path(os.environ.get("INBOX_DATA", Path(__file__).resolve().parent.parent / "data"))


def load(name, default):
    p = DATA / name
    return json.loads(p.read_text()) if p.exists() else default


def snapshot(seen=None):
    """Fetch and triage every thread; write data/needs-me.json. Sends nothing and marks nothing as seen."""
    DATA.mkdir(exist_ok=True)
    seen = seen if seen is not None else load("seen.json", {})
    threads = fetch_all(my_threads())
    json.dump([t.to_dict() for t in threads], open(DATA / "threads.json", "w"), indent=1)
    now = datetime.now(timezone.utc)
    items = []
    for t in threads:
        p, reason, since = triage(t, now)
        if p == "none":
            continue
        key = f"{t.url}|{reason.split(':')[0]}|{since}"
        items.append({"key": key, "url": t.url, "title": t.title, "repo": t.repo, "priority": p, "reason": reason,
                      "since": since, "new": key not in seen})
    items.sort(key=lambda i: (PRIORITY[i["priority"]], i["since"] or ""))
    json.dump({"at": now.isoformat(), "items": items}, open(DATA / "needs-me.json", "w"), indent=1)
    return threads, items, now


def run(dry=False):
    seen = load("seen.json", {})
    started = time.time()
    threads, items, now = snapshot(seen)
    # Alert now only for what needs an answer. Nudges and loose ends wait for the Monday digest, at most DIGEST_MAX,
    # with repos tied to the person's current goals (data/focus.txt, one org or repo per line) first.
    new = [i for i in items if i["new"] and i["priority"] in ("high", "medium")]
    week = now.astimezone(MYT).strftime("%G-W%V")
    if now.astimezone(MYT).weekday() == 0 and seen.get("_digest") != week:
        f = DATA / "focus.txt"
        focus = [l.strip().lower() for l in f.read_text().splitlines() if l.strip()] if f.exists() else []
        low = [i for i in items if i["priority"] == "low" and i["new"]]
        low.sort(key=lambda i: (not any(i["repo"].lower().startswith(f) for f in focus), i["since"] or ""))
        new += low[:DIGEST_MAX]
        seen["_digest"] = week
    if new and not dry:
        send(new)
    with open(DATA / "alerts.jsonl", "a") as log:
        for i in new:
            seen[i["key"]] = now.isoformat()
            log.write(json.dumps({"sent": now.isoformat(), "url": i["url"], "reason": i["reason"], "since": i["since"],
                                  "dry": dry}) + "\n")
    json.dump(seen, open(DATA / "seen.json", "w"), indent=1)
    print(f"{len(threads)} threads, {len(items)} need you, {len(new)} new, {time.time() - started:.0f} s")


if __name__ == "__main__":
    run(dry="--dry" in sys.argv)
