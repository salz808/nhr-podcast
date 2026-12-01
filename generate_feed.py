#!/usr/bin/env python3
"""Generate the New Hope Rising sermon podcast RSS feed.

Reads meta.jsonl (yt-dlp metadata for the channel's videos) plus the
downloaded MP3s in episodes/, and writes feed.xml (RSS 2.0 + iTunes)
and index.html into this directory. Keeps the newest KEEP episodes.
Idempotent: re-run any time after new MP3s land.
"""
import json
import os
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
import html

BASE = Path(__file__).parent
SITE = "https://salz808.github.io/nhr-podcast"
KEEP = 20
CHANNEL_URL = "https://www.youtube.com/@newhoperising2292"
FEED_TITLE = "New Hope Rising Church \u2014 Sermons"
FEED_DESC = ("Sermons from New Hope Rising Church in Flagstaff, Arizona. "
             "Sunday services begin at 10:00 am. "
             "Audio from the church's Sunday services and sermon uploads.")
AUTHOR = "New Hope Rising Church"


def esc(s):
    return html.escape(s or "", quote=True)


def parse_meta():
    rows = []
    meta_path = BASE / "meta.jsonl"
    if not meta_path.exists():
        return rows
    for line in open(meta_path):
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        if isinstance(d, dict):
            rows.append(d)
    return rows


def pub_date(upload_date):
    # upload_date is YYYYMMDD; publish at noon UTC that day.
    try:
        dt = datetime.strptime(upload_date, "%Y%m%d").replace(
            hour=12, tzinfo=timezone.utc)
        return format_datetime(dt)
    except Exception:
        return format_datetime(datetime.now(timezone.utc))


def duration_str(seconds):
    seconds = int(seconds or 0)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}"


def best_thumb(d):
    thumbs = d.get("thumbnails") or []
    best = None
    best_px = 0
    for t in thumbs:
        w = t.get("width") or 0
        h = t.get("height") or 0
        if w * h > best_px and t.get("url"):
            best_px = w * h
            best = t["url"]
    return best


def clean_desc(d):
    desc = (d.get("description") or "").strip()
    # YouTube descriptions often carry links/hashtags at the end; keep the
    # first ~1500 chars and collapse blank lines.
    lines = [ln.strip() for ln in desc.splitlines()]
    lines = [ln for ln in lines if ln]
    desc = "\n".join(lines)[:1500]
    if not desc:
        desc = d.get("title") or "Sermon from New Hope Rising Church."
    return desc


def main():
    metas = {d["id"]: d for d in parse_meta()}
    eps = []
    ep_dir = BASE / "episodes"
    for f in sorted(ep_dir.glob("*.mp3")):
        stem = f.stem
        vid = stem.split("-", 1)[1] if "-" in stem else stem
        d = metas.get(vid)
        if not d:
            continue
        eps.append((d, f))
    eps.sort(key=lambda t: t[0].get("upload_date") or "", reverse=True)
    eps = eps[:KEEP]

    items = []
    for d, f in eps:
        vid = d["id"]
        title = d.get("title") or "Sermon"
        url = f"https://www.youtube.com/watch?v={vid}"
        enc_url = f"{SITE}/episodes/{f.name}"
        size = os.path.getsize(f)
        thumb = best_thumb(d)
        desc = clean_desc(d)
        item = f"""    <item>
      <title>{esc(title)}</title>
      <link>{url}</link>
      <guid isPermaLink="true">{url}</guid>
      <pubDate>{pub_date(d.get("upload_date"))}</pubDate>
      <description>{esc(desc)}</description>
      <enclosure url="{enc_url}" length="{size}" type="audio/mpeg"/>
      <itunes:duration>{duration_str(d.get("duration"))}</itunes:duration>
      <itunes:explicit>false</itunes:explicit>"""
        if thumb:
            item += f'\n      <itunes:image href="{esc(thumb)}"/>'
        item += "\n    </item>"
        items.append(item)

    now = format_datetime(datetime.now(timezone.utc))
    feed = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{esc(FEED_TITLE)}</title>
    <link>{CHANNEL_URL}</link>
    <atom:link href="{SITE}/feed.xml" rel="self" type="application/rss+xml"/>
    <description>{esc(FEED_DESC)}</description>
    <language>en-us</language>
    <copyright>New Hope Rising Church</copyright>
    <lastBuildDate>{now}</lastBuildDate>
    <itunes:author>{esc(AUTHOR)}</itunes:author>
    <itunes:summary>{esc(FEED_DESC)}</itunes:summary>
    <itunes:owner>
      <itunes:name>{esc(AUTHOR)}</itunes:name>
    </itunes:owner>
    <itunes:image href="{SITE}/cover.jpg"/>
    <itunes:category text="Religion &amp; Spirituality">
      <itunes:category text="Christianity"/>
    </itunes:category>
    <itunes:explicit>false</itunes:explicit>
    <itunes:type>episodic</itunes:type>
{chr(10).join(items)}
  </channel>
</rss>
"""
    (BASE / "feed.xml").write_text(feed)
    print(f"feed.xml: {len(eps)} episodes")

    # Simple landing page for humans who open the Pages URL.
    lis = "\n".join(
        f'      <li><strong>{esc(d.get("title") or "")}</strong> '
        f'&mdash; {esc((d.get("upload_date") or "")[:4])}-'
        f'{esc((d.get("upload_date") or "")[4:6])}-'
        f'{esc((d.get("upload_date") or "")[6:8])} '
        f'({duration_str(d.get("duration"))})</li>'
        for d, _ in eps
    )
    index = f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8">
<title>{esc(FEED_TITLE)}</title>
<style>body{{font-family:-apple-system,Helvetica,Arial,sans-serif;max-width:640px;margin:40px auto;padding:0 20px;line-height:1.5}}code{{background:#f0f0f0;padding:2px 5px}}</style>
</head>
<body>
<h1>{esc(FEED_TITLE)}</h1>
<p>{esc(FEED_DESC)}</p>
<p><strong>Podcast feed:</strong> <code>{SITE}/feed.xml</code></p>
<h2>Subscribe in Apple Podcasts</h2>
<ol>
<li>Open Apple Podcasts, go to Library.</li>
<li>Tap &hellip; (More), then <strong>Add a Show by URL</strong>.</li>
<li>Paste <code>{SITE}/feed.xml</code> and tap Follow.</li>
</ol>
<p>New Sunday services appear automatically. Audio is taken from the church's YouTube channel: <a href="{CHANNEL_URL}">{CHANNEL_URL}</a></p>
<h2>Latest episodes</h2>
<ul>
{lis}
</ul>
</body>
</html>
"""
    (BASE / "index.html").write_text(index)
    print("index.html written")


if __name__ == "__main__":
    main()
