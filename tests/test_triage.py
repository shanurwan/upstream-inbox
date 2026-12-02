import ast
from datetime import datetime, timezone
from pathlib import Path

from inbox.github import Event, Thread, ME
from inbox.triage import episodes, triage

NOW = datetime(2026, 12, 2, tzinfo=timezone.utc)


def th(*events, kind="pr", state="OPEN", author=ME, failing=()):
    t = Thread(url="https://github.com/o/r/pull/1", repo="o/r", number=1, kind=kind, title="t", state=state,
               author=author, failing=list(failing))
    t.events = [Event(*e) if isinstance(e, tuple) else e for e in events]
    return t


def E(who, at, kind="comment", maintainer=False, bot=False, body=""):
    return Event(who=who, at=at, kind=kind, maintainer=maintainer, bot=bot, body=body)


def test_maintainer_reply_is_high():
    t = th(E(ME, "2026-11-20T00:00:00Z", "opened"), E("eddie", "2026-12-01T00:00:00Z", maintainer=True))
    assert triage(t, NOW)[:2] == ("high", "maintainer eddie replied")


def test_changes_requested_beats_everything():
    t = th(E(ME, "2026-11-20T00:00:00Z", "opened"), E("x", "2026-12-01T00:00:00Z", "review:CHANGES_REQUESTED"))
    assert triage(t, NOW)[0] == "high" and "requested changes" in triage(t, NOW)[1]


def test_drive_by_approval_asks_nothing():
    t = th(E(ME, "2026-11-28T00:00:00Z", "opened"), E("rando", "2026-11-29T00:00:00Z", "review:APPROVED"))
    assert triage(t, NOW)[0] == "none"
    assert episodes(t) == []


def test_thanks_after_close_is_not_a_request():
    t = th(E(ME, "2026-11-20T00:00:00Z", "opened"), E("(github)", "2026-11-21T00:00:00Z", "closed"),
           E(ME, "2026-11-21T01:00:00Z"), E("maint", "2026-11-21T12:00:00Z", maintainer=True, body="Awesome!"),
           kind="issue", state="CLOSED")
    assert episodes(t) == []


def test_cla_check_is_high_and_fork_limits_are_ignored():
    assert triage(th(E(ME, "2026-11-30T00:00:00Z", "opened"), failing=["CLA Bot"]), NOW)[0] == "high"
    assert triage(th(E(ME, "2026-11-30T00:00:00Z", "opened"), failing=["Preview deploy", "Check Pull Request labels"]), NOW)[0] == "none"
    assert triage(th(E(ME, "2026-11-30T00:00:00Z", "opened"), failing=["Run tests"]), NOW)[0] == "medium"


def test_one_nudge_then_let_go():
    once = th(E("m", "2026-11-01T00:00:00Z", "opened", maintainer=True), E(ME, "2026-11-10T00:00:00Z"), kind="issue")
    assert "one nudge allowed" in triage(once, NOW)[1]
    twice = th(E("m", "2026-11-01T00:00:00Z", "opened", maintainer=True), E(ME, "2026-11-10T00:00:00Z"),
               E(ME, "2026-11-20T00:00:00Z"), kind="issue")
    assert triage(twice, NOW)[0] == "none" and "let it go" in triage(twice, NOW)[1]


def test_old_merge_is_quiet_recent_merge_closes_the_loop():
    old = th(E(ME, "2026-11-10T00:00:00Z", "opened"), E("(github)", "2026-11-12T00:00:00Z", "merged"), state="MERGED")
    new = th(E(ME, "2026-11-28T00:00:00Z", "opened"), E("(github)", "2026-12-01T00:00:00Z", "merged"), state="MERGED")
    assert triage(old, NOW)[0] == "none" and triage(new, NOW)[0] == "low"


def test_latency_episode():
    t = th(E(ME, "2026-11-01T00:00:00Z", "opened"), E("m", "2026-11-02T00:00:00Z", maintainer=True),
           E(ME, "2026-11-02T06:00:00Z"))
    assert episodes(t) == [{"start": "2026-11-02T00:00:00Z", "end": "2026-11-02T06:00:00Z", "by": "m"}]


def test_server_has_no_write_tools():
    src = (Path(__file__).resolve().parent.parent / "inbox" / "server.py").read_text()
    tree = ast.parse(src)
    names = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    assert not names & {"post_comment", "reply", "comment", "close", "approve", "merge"}
    assert '"-X", "POST"' not in src and "--method" not in src
