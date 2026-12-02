"""Decide what a thread needs from the person, from its timeline alone.

The rules encode one person's policy: answer maintainers fast, nudge at most once after a week of silence, then let it go.
"""
from datetime import datetime, timezone

from .github import ME

import re

PRIORITY = {"high": 0, "medium": 1, "low": 2, "none": 3}
CLA = re.compile(r"(?i)\b(cla|dco|contributor license)\b")
NOT_YOURS = re.compile(r"(?i)(preview|label|authoriz|deploy|coverage)")  # fork limits, maintainer chores
NUDGE_AFTER_DAYS = 7
CLOSE_LOOP_DAYS = 3


def _t(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def humans(events):
    return [e for e in events if not e.bot and e.who != "(github)"]


def triage(t, now=None):
    """Return (priority, reason, since) for a Thread at time `now`."""
    now = now or datetime.now(timezone.utc)
    ev = [e for e in t.events if _t(e.at) <= now]
    mine = [e for e in ev if e.who == ME]
    if not mine:
        return "none", "not in the conversation yet", None
    last_mine = _t(mine[-1].at)
    after = [e for e in ev if _t(e.at) > last_mine]
    closed = [e for e in after if e.kind in ("merged", "closed")]
    if closed:
        word = "merged" if closed[-1].kind == "merged" else "closed"
        if (now - _t(closed[-1].at)).days <= CLOSE_LOOP_DAYS:
            return "low", f"{word}: close the loop (thank them, update your notes)", closed[-1].at
        return "none", word, None
    if t.state in ("MERGED", "CLOSED"):
        return "none", "done", None
    people = [e for e in humans(after) if e.who != ME]
    if any(e.kind == "review:CHANGES_REQUESTED" for e in people):
        e = next(e for e in people if e.kind == "review:CHANGES_REQUESTED")
        return "high", f"{e.who} requested changes", e.at
    people = [e for e in people if not (e.kind == "review:APPROVED" and not e.maintainer)]  # a drive-by approval asks nothing
    maint = [e for e in people if e.maintainer]
    if maint:
        kind = "approved" if maint[-1].kind == "review:APPROVED" else "replied"
        return "high", f"maintainer {maint[-1].who} {kind}", maint[0].at
    bots = [e for e in after if e.bot and "sign" in e.body.lower() and ("cla" in e.body.lower() or "dco" in e.body.lower())]
    if bots:
        return "high", "a bot asks you to sign the CLA/DCO", bots[-1].at
    if t.kind == "pr" and t.author == ME and t.failing:
        cla = [c for c in t.failing if CLA.search(c)]
        if cla:
            return "high", f"sign the CLA ({cla[0].split(' (')[0]})", None
        mine_to_fix = [c for c in t.failing if not NOT_YOURS.search(c)]
        if mine_to_fix:
            return "medium", "CI failing: " + ", ".join(mine_to_fix[:3]) + (" ..." if len(mine_to_fix) > 3 else ""), None
    if people:
        return "medium", f"{people[-1].who} replied (not a maintainer)", people[0].at
    # Silence since my last word.
    trailing = 0
    for e in reversed(humans(ev)):
        if e.who != ME:
            break
        trailing += 1
    days = (now - last_mine).days
    if days >= NUDGE_AFTER_DAYS:
        if trailing == 1:
            return "low", f"{days} days of silence: one nudge allowed", mine[-1].at
        return "none", f"already nudged, {days} days of silence: let it go", None
    return "none", f"waiting ({days} d since your last comment)", None


def episodes(t):
    """Each time someone else spoke after me, and how long until I spoke again (None if I never did)."""
    out, waiting_since, who = [], None, None
    ends = [x.at for x in t.events if x.kind in ("merged", "closed")]
    closed_at = ends[-1] if ends and t.state != "OPEN" else None
    for e in humans(t.events):
        if e.who == ME:
            if waiting_since:
                out.append({"start": waiting_since, "end": e.at, "by": who})
                waiting_since = None
            continue
        if closed_at and e.at >= closed_at:
            continue  # thanks after the thread closed: nothing to answer
        if e.kind == "review:APPROVED" and not e.maintainer:
            continue  # a drive-by approval asks nothing
        if waiting_since is None and any(x.who == ME and x.at < e.at for x in t.events):
            waiting_since, who = e.at, e.who
    if waiting_since:
        closed_after = any(x.kind in ("merged", "closed") and x.at >= waiting_since for x in t.events)
        out.append({"start": waiting_since, "end": None, "by": who, "closed_after": closed_after})
    return out
