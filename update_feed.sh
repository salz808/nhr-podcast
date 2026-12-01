#!/bin/bash
# Weekly updater for the New Hope Rising sermon podcast feed.
# - Refreshes the channel video list, fetches metadata for new videos,
#   downloads audio for the newest 20 episodes, regenerates feed.xml,
#   and pushes to the GitHub Pages repo when it exists.
set -u
cd "$HOME/workspace/nhr-podcast" || exit 1
YTDLP="$HOME/workspace/bin/yt-dlp"
echo "=== update $(date -u +%FT%TZ) ==="

# 1. Current IDs from both tabs
"$YTDLP" --flat-playlist --print "%(id)s" --playlist-end 40 \
  "https://www.youtube.com/@newhoperising2292/videos" 2>/dev/null > ids_videos.txt || true
"$YTDLP" --flat-playlist --print "%(id)s" --playlist-end 40 \
  "https://www.youtube.com/@newhoperising2292/streams" 2>/dev/null > ids_streams.txt || true
cat ids_videos.txt ids_streams.txt | sort -u > ids_all.txt

# 2. Metadata for IDs not yet in meta.jsonl
python3 - <<'EOF'
import json
known = set()
try:
    for line in open("meta.jsonl"):
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        if isinstance(d, dict) and d.get("id"):
            known.add(d["id"])
except FileNotFoundError:
    pass
all_ids = [l.strip() for l in open("ids_all.txt") if l.strip()]
new = [i for i in all_ids if i not in known]
open("new_ids.txt", "w").write("\n".join(new) + ("\n" if new else ""))
print(f"new ids: {len(new)}")
EOF

if [ -s new_ids.txt ]; then
  ARGS=""
  while read -r id; do ARGS="$ARGS https://www.youtube.com/watch?v=$id"; done < new_ids.txt
  # shellcheck disable=SC2086
  "$YTDLP" -J --no-download --no-playlist --ignore-errors $ARGS >> meta.jsonl 2>/dev/null || true
fi

# 3. Newest 20 episode IDs; download any missing audio
python3 - <<'EOF'
import json, os
rows = []
for line in open("meta.jsonl"):
    line = line.strip()
    if not line:
        continue
    try:
        d = json.loads(line)
    except Exception:
        continue
    if isinstance(d, dict) and d.get("id"):
        rows.append(d)
rows.sort(key=lambda d: d.get("upload_date") or "", reverse=True)
newest = rows[:20]
have = set()
for f in os.listdir("episodes"):
    if f.endswith(".mp3"):
        stem = f[:-4]
        vid = stem.split("-", 1)[1] if "-" in stem else stem
        have.add(vid)
missing = [d["id"] for d in newest if d["id"] not in have]
open("download_ids.txt", "w").write("\n".join(missing) + ("\n" if missing else ""))
open("keep_ids.txt", "w").write("\n".join(d["id"] for d in newest) + "\n")
print(f"newest 20: {len(newest)}, missing audio: {len(missing)}")
EOF

while read -r id; do
  [ -n "$id" ] || continue
  echo "downloading $id"
  "$YTDLP" -x --audio-format mp3 --audio-quality 48K --no-playlist --ignore-errors \
    --retries 10 --retry-sleep 10 --sleep-interval 3 --max-sleep-interval 10 \
    -o "episodes/%(upload_date)s-%(id)s.%(ext)s" \
    "https://www.youtube.com/watch?v=$id" 2>/dev/null || true
done < download_ids.txt

# 4. Prune MP3s outside the newest 20
python3 - <<'EOF'
import os
keep = {l.strip() for l in open("keep_ids.txt") if l.strip()}
for f in os.listdir("episodes"):
    if not f.endswith(".mp3"):
        continue
    stem = f[:-4]
    vid = stem.split("-", 1)[1] if "-" in stem else stem
    if vid not in keep:
        print(f"pruning {f}")
        os.remove(os.path.join("episodes", f))
EOF

# 5. Regenerate feed + landing page
python3 generate_feed.py

# 6. Publish if this is a git repo with a remote
if git rev-parse --is-inside-work-tree >/dev/null 2>&1 && git remote get-url origin >/dev/null 2>&1; then
  git add -A
  if git diff --cached --quiet; then
    echo "no changes to publish"
  else
    git commit -m "Update feed $(date +%F)" >/dev/null
    git push origin HEAD 2>&1 | tail -2
  fi
else
  echo "not a git repo yet; feed generated locally only"
fi
echo "=== done ==="
