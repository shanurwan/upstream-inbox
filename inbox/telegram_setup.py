"""Finish Telegram setup: with TELEGRAM_BOT_TOKEN already in .env and one message sent to the bot, find the chat id
and add TELEGRAM_CHAT_ID to .env. Prints the chat's name only, never the token."""
import json, urllib.request

from .notify import ROOT, _env


def main():
    env = _env()
    token = env.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit("Put TELEGRAM_BOT_TOKEN=... in .env first.")
    with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/getUpdates", timeout=20) as r:
        updates = json.load(r)["result"]
    chats = [u["message"]["chat"] for u in updates if "message" in u]
    if not chats:
        raise SystemExit("No messages yet. Send any message to your bot in Telegram, then run this again.")
    chat = chats[-1]
    env_file = ROOT / ".env"
    lines = [l for l in env_file.read_text().splitlines() if not l.startswith("TELEGRAM_CHAT_ID=")]
    lines.append(f"TELEGRAM_CHAT_ID={chat['id']}")
    env_file.write_text("\n".join(lines) + "\n")
    print("Linked to chat:", chat.get("first_name") or chat.get("title"), "- now run: python3 -m inbox.notify_test")


if __name__ == "__main__":
    main()
