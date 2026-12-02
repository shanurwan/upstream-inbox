"""Deliver alerts into a tool the person already uses. The channel is chosen by environment variables:

TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID  -> a Telegram message
DISCORD_WEBHOOK_URL                    -> a Discord message
(none)                                 -> printed, and appended to data/inbox.md

Secrets come from the environment or a local .env file that git ignores. Thread titles are written by other people,
so they are sent as plain text, never as markup.
"""
import json, os, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ICON = {"high": "🔴", "medium": "🟡", "low": "⚪"}


def _env():
    env = dict(os.environ)
    f = ROOT / ".env"
    if f.exists():
        for line in f.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                env.setdefault(k.strip(), v.strip())
    return env


def render(items):
    lines = [f"{len(items)} thread(s) need you"]
    for i in items:
        lines.append(f"{ICON[i['priority']]} {i['reason']}\n   {i['repo']}: {i['title'][:80]}\n   {i['url']}")
    return "\n".join(lines)


def _post(url, payload):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status


def send(items):
    text = render(items)
    env = _env()
    if env.get("TELEGRAM_BOT_TOKEN") and env.get("TELEGRAM_CHAT_ID"):
        return _post(f"https://api.telegram.org/bot{env['TELEGRAM_BOT_TOKEN']}/sendMessage",
                     {"chat_id": env["TELEGRAM_CHAT_ID"], "text": text, "disable_web_page_preview": True})
    if env.get("DISCORD_WEBHOOK_URL"):
        return _post(env["DISCORD_WEBHOOK_URL"], {"content": text[:1990], "allowed_mentions": {"parse": []}})
    print(text)
    with open(ROOT / "data" / "inbox.md", "a", encoding="utf-8") as f:
        f.write(text + "\n\n")
