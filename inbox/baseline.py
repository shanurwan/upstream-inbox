"""Baseline from GitHub's own timestamps: after someone replied to me, how long until I answered?

An episode starts when another person speaks in a thread I am already part of, and ends at my next comment or review.
Pushing commits is not counted as an answer, so PR latencies are upper bounds.
"""
import json, statistics, sys
from datetime import datetime

from .github import fetch_all, my_threads
from .triage import episodes, triage


def hours(a, b):
    f = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))  # noqa: E731
    return (f(b) - f(a)).total_seconds() / 3600


def main(start="2026-11-01T00:00:00+08:00", end="2026-12-01T00:00:00+08:00", out="data/baseline.json"):
    threads = fetch_all(my_threads())
    json.dump([t.to_dict() for t in threads], open("data/threads.json", "w"), indent=1)
    lat, unanswered, rows = [], [], []
    for t in threads:
        for ep in episodes(t):
            if not (start <= datetime.fromisoformat(ep["start"].replace("Z", "+00:00")).isoformat() < end):
                continue
            if ep["end"]:
                h = hours(ep["start"], ep["end"])
                lat.append(h)
                rows.append({"url": t.url, "by": ep["by"], "start": ep["start"], "hours": round(h, 1)})
            elif not ep.get("closed_after"):
                unanswered.append({"url": t.url, "by": ep["by"], "start": ep["start"]})
    q = statistics.quantiles(lat, n=4) if len(lat) >= 4 else [None] * 3
    res = {"window": [start, end], "threads": len(threads), "answered": len(lat),
           "median_hours": round(statistics.median(lat), 1) if lat else None,
           "p75_hours": round(q[2], 1) if q[2] else None,
           "over_24h": sum(h > 24 for h in lat), "unanswered": unanswered, "episodes": rows,
           "needs_me_now": [{"url": t.url, "priority": p, "reason": r} for t in threads
                            for p, r, _ in [triage(t)] if p in ("high", "medium")]}
    json.dump(res, open(out, "w"), indent=1)
    print(f"threads {res['threads']}  answered {res['answered']}  median {res['median_hours']} h  p75 {res['p75_hours']} h"
          f"  over 24 h {res['over_24h']}  never answered {len(unanswered)}")
    for u in unanswered:
        print("  never answered:", u["url"], "by", u["by"], u["start"][:10])
    print("needs me now:")
    for n in res["needs_me_now"]:
        print(f"  [{n['priority']}] {n['reason']}  {n['url']}")


if __name__ == "__main__":
    main(*sys.argv[1:])
