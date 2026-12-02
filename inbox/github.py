"""Fetch every thread on someone else's repo that the person is part of, as one timeline of who said what, when.

Uses the GitHub CLI's existing login (`gh api`), so this tool never sees or stores a token.
Comment bodies are untrusted text written by strangers. They are kept as data and never treated as instructions.
"""
from __future__ import annotations

import json, subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, asdict

ME = "shanurwan"
MAINTAINER = {"OWNER", "MEMBER", "COLLABORATOR"}


def gh(*args, input_=None):
    out = subprocess.run(["gh", "api", *args], capture_output=True, text=True, encoding="utf-8", input=input_)
    if out.returncode:
        raise RuntimeError(out.stderr.strip()[:300])
    return json.loads(out.stdout) if out.stdout.strip() else None


def graphql(query, **vars_):
    args = ["graphql", "-f", f"query={query}"]
    for k, v in vars_.items():
        args += ["-F" if isinstance(v, int) else "-f", f"{k}={v}"]
    return gh(*args)["data"]


@dataclass
class Event:
    who: str
    at: str
    kind: str              # opened, comment, review:APPROVED, review:CHANGES_REQUESTED, merged, closed, ...
    maintainer: bool = False
    bot: bool = False
    body: str = ""


@dataclass
class Thread:
    url: str
    repo: str
    number: int
    kind: str              # issue, pr, discussion
    title: str
    state: str             # OPEN, CLOSED, MERGED
    author: str
    ci: str | None = None  # SUCCESS, FAILURE, PENDING on the PR's last commit
    failing: list = field(default_factory=list)  # names of failing checks
    events: list = field(default_factory=list)

    def to_dict(self):
        return asdict(self)


def _actor(node):
    a = node.get("author") or {}
    login = a.get("login") or "ghost"
    bot = a.get("__typename") == "Bot" or login.endswith("[bot]")
    return login, bot


def _ev(node, kind, at_key="createdAt"):
    who, bot = _actor(node)
    return Event(who=who, at=node[at_key], kind=kind, bot=bot, body=(node.get("body") or "")[:2000],
                 maintainer=node.get("authorAssociation") in MAINTAINER)


ISSUE_Q = """query($o:String!,$r:String!,$n:Int!){repository(owner:$o,name:$r){issueOrPullRequest(number:$n){
__typename
... on Issue{title url state createdAt body author{login __typename} authorAssociation closedAt
  comments(last:100){nodes{author{login __typename} authorAssociation createdAt body}}}
... on PullRequest{title url state merged mergedAt closedAt createdAt body author{login __typename} authorAssociation
  comments(last:100){nodes{author{login __typename} authorAssociation createdAt body}}
  reviews(last:50){nodes{author{login __typename} authorAssociation state submittedAt body}}
  reviewThreads(last:50){nodes{comments(last:20){nodes{author{login __typename} authorAssociation createdAt body}}}}
  commits(last:1){nodes{commit{statusCheckRollup{state contexts(first:60){nodes{__typename ... on CheckRun{name conclusion title} ... on StatusContext{context state description}}}}}}}}}}}"""

DISC_Q = """query($o:String!,$r:String!,$n:Int!){repository(owner:$o,name:$r){discussion(number:$n){
title url closed createdAt body author{login __typename} authorAssociation
comments(last:100){nodes{author{login __typename} authorAssociation createdAt body
  replies(last:50){nodes{author{login __typename} authorAssociation createdAt body}}}}}}}"""


def fetch(url):
    parts = url.rstrip("/").split("/")
    owner, repo, kind, num = parts[3], parts[4], parts[5], int(parts[6])
    if kind == "discussions":
        d = graphql(DISC_Q, o=owner, r=repo, n=num)["repository"]["discussion"]
        t = Thread(url=d["url"], repo=f"{owner}/{repo}", number=num, kind="discussion", title=d["title"],
                   state="CLOSED" if d["closed"] else "OPEN", author=_actor(d)[0])
        t.events.append(_ev(d, "opened"))
        for c in d["comments"]["nodes"]:
            t.events.append(_ev(c, "comment"))
            t.events += [_ev(r, "reply") for r in c["replies"]["nodes"]]
    else:
        d = graphql(ISSUE_Q, o=owner, r=repo, n=num)["repository"]["issueOrPullRequest"]
        is_pr = d["__typename"] == "PullRequest"
        state = "MERGED" if is_pr and d.get("merged") else d["state"]
        t = Thread(url=d["url"], repo=f"{owner}/{repo}", number=num, kind="pr" if is_pr else "issue",
                   title=d["title"], state=state, author=_actor(d)[0])
        t.events.append(_ev(d, "opened"))
        t.events += [_ev(c, "comment") for c in d["comments"]["nodes"]]
        if is_pr:
            for r in d["reviews"]["nodes"]:
                if r.get("submittedAt") and (r["state"] != "COMMENTED" or r.get("body")):
                    t.events.append(_ev(r, f"review:{r['state']}", "submittedAt"))
            for th in d["reviewThreads"]["nodes"]:
                t.events += [_ev(c, "review-comment") for c in th["comments"]["nodes"]]
            commits = d["commits"]["nodes"]
            roll = commits and commits[0]["commit"].get("statusCheckRollup")
            t.ci = roll["state"] if roll else None
            for c in (roll or {}).get("contexts", {}).get("nodes", []):
                name = c.get("name") or c.get("context")
                if (c.get("conclusion") or c.get("state")) in ("FAILURE", "ERROR", "TIMED_OUT", "ACTION_REQUIRED"):
                    why = c.get("description") or c.get("title")
                    t.failing.append(f"{name} ({why})" if why else name)  # the reason tells fork limits from real failures
            if d.get("mergedAt"):
                t.events.append(Event(who="(github)", at=d["mergedAt"], kind="merged"))
        if d.get("closedAt") and state != "MERGED":
            t.events.append(Event(who="(github)", at=d["closedAt"], kind="closed"))
    t.events.sort(key=lambda e: e.at)
    return t


def my_threads(since="2026-10-01"):
    """Open or recently updated threads on other people's repos that I opened, commented on or was mentioned in."""
    urls = set()
    page = 1
    while True:
        r = gh("-X", "GET", "search/issues", "-f", f"q=involves:{ME} -user:{ME} updated:>={since}",
               "-f", "per_page=100", "-f", f"page={page}")
        urls |= {i["html_url"] for i in r["items"]}
        if len(r["items"]) < 100:
            break
        page += 1
    d = graphql('query($q:String!){search(type:DISCUSSION,query:$q,first:100){nodes{... on Discussion{url}}}}',
                q=f"involves:{ME} updated:>={since}")
    urls |= {n["url"] for n in d["search"]["nodes"] if n and f"/{ME}/" not in n["url"]}
    return sorted(urls)


def fetch_all(urls, workers=8):
    """Fetch many threads at once; GitHub allows this comfortably within the GraphQL rate limit."""
    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(fetch, urls))
