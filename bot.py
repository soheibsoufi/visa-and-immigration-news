import html
import json
import os
import re
import time

import feedparser
import requests

TOKEN = os.environ["BOT_TOKEN"]
CHANNEL = os.environ["CHANNEL"]  # e.g. @mychannel
SEEN_FILE = "seen.json"
MAX_POSTS_PER_RUN = 10


def load_feeds():
    with open("feeds.txt", encoding="utf-8") as f:
        return [l.strip() for l in f if l.strip() and not l.startswith("#")]


def clean(text, limit=300):
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(re.sub(r"\s+", " ", text)).strip()
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def send(title, summary, link):
    msg = f"📰 <b>{html.escape(title)}</b>\n\n"
    if summary:
        msg += f"{html.escape(summary)}\n\n"
    msg += f'🔗 <a href="{html.escape(link)}">منبع خبر</a>'
    r = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        data={
            "chat_id": CHANNEL,
            "text": msg,
            "parse_mode": "HTML",
            "disable_web_page_preview": "false",
        },
        timeout=30,
    )
    r.raise_for_status()


def main():
    first_run = not os.path.exists(SEEN_FILE)
    seen = set()
    if not first_run:
        with open(SEEN_FILE, encoding="utf-8") as f:
            seen = set(json.load(f))

    new_items = []
    for url in load_feeds():
        try:
            feed = feedparser.parse(url)
        except Exception as e:
            print("feed error", url, e)
            continue
        for e in feed.entries:
            uid = e.get("id") or e.get("link")
            if not uid or uid in seen:
                continue
            new_items.append((uid, e))

    if first_run:
        # First run: just remember current items so the channel isn't flooded.
        seen.update(uid for uid, _ in new_items)
    else:
        posted = 0
        for uid, e in reversed(new_items):
            if posted >= MAX_POSTS_PER_RUN:
                break  # the rest stay unseen and go out next run
            try:
                send(
                    clean(e.get("title"), 200),
                    clean(e.get("summary") or e.get("description")),
                    e.get("link", uid),
                )
                seen.add(uid)
                posted += 1
                time.sleep(3)
            except Exception as ex:
                print("send error", ex)

    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(seen), f)


if __name__ == "__main__":
    main()
