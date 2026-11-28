import html
import json
import os
import re
import time

import feedparser
import requests
from deep_translator import MyMemoryTranslator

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


def _gtx(text):
    r = requests.get(
        "https://translate.googleapis.com/translate_a/single",
        params={"client": "gtx", "sl": "auto", "tl": "fa", "dt": "t", "q": text},
        timeout=20,
    )
    r.raise_for_status()
    return "".join(seg[0] for seg in r.json()[0] if seg and seg[0])


def _mymemory(text):
    return MyMemoryTranslator(source="english", target="persian").translate(text[:480])


def fa(text):
    """Translate to Persian; try Google, then MyMemory, else keep the original."""
    if not text:
        return text
    for wait in (0, 3, 8):
        try:
            time.sleep(wait + 1)
            out = _gtx(text)
            if out:
                return out
        except Exception as e:
            print("gtx error", str(e)[:150])
    try:
        out = _mymemory(text)
        if out:
            return out
    except Exception as e:
        print("mymemory error", str(e)[:150])
    return text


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
    items_seen = set()
    feeds_known = set()
    first_run = not os.path.exists(SEEN_FILE)
    if not first_run:
        with open(SEEN_FILE, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):  # old format
            items_seen = set(data)
            feeds_known = None  # migrate: treat all current feeds as known
        else:
            items_seen = set(data.get("items", []))
            feeds_known = set(data.get("feeds", []))

    feeds = load_feeds()
    if feeds_known is None:
        feeds_known = set(feeds[:2])  # the two original feeds

    to_post = []
    for url in feeds:
        try:
            feed = feedparser.parse(url)
        except Exception as e:
            print("feed error", url, e)
            continue
        if not feed.entries:
            print("no entries (feed may be broken):", url)
            continue
        is_new_feed = first_run or url not in feeds_known
        for e in feed.entries:
            uid = e.get("id") or e.get("link")
            if not uid or uid in items_seen:
                continue
            if is_new_feed:
                items_seen.add(uid)  # new source: just remember, don't flood the channel
            else:
                to_post.append((uid, e))
        feeds_known.add(url)

    posted = 0
    for uid, e in reversed(to_post):
        if posted >= MAX_POSTS_PER_RUN:
            break  # the rest stay unseen and go out next run
        try:
            send(
                fa(clean(e.get("title"), 200)),
                fa(clean(e.get("summary") or e.get("description"))),
                e.get("link", uid),
            )
            items_seen.add(uid)
            posted += 1
            time.sleep(3)
        except Exception as ex:
            print("send error", ex)

    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(
            {"items": sorted(items_seen)[-5000:], "feeds": sorted(feeds_known)}, f
        )


if __name__ == "__main__":
    main()
