#!/bin/zsh
# Runs on Mike's Mac (launchd job com.cheapshot.prices): refresh prices and send them to GitHub.
export PATH="/Applications/Xcode.app/Contents/Developer/usr/bin:/opt/homebrew/bin:/usr/bin:/usr/bin:/bin:/usr/sbin"
export GIT_TERMINAL_PROMPT=0
cd "${0:A:h}" || exit 1
LOG=~/Library/Logs/cheap-shot.log
[ -f "$LOG" ] && tail -n 300 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"
exec >> "$LOG" 2>&1
echo "== $(date '+%Y-%m-%d %H:%M')"
# after waking up, give the network up to 5 minutes
for i in {1..30}; do curl -sf -m 8 -o /dev/null https://github.com && break; sleep 10; done
git pull -q --rebase --autostash || { git rebase --abort 2>/dev/null; echo "could not update from GitHub"; exit 1; }
python3 collect.py || exit 1
if ! python3 -c 'import json,sys; sys.exit(not any(s["ok"] for s in json.load(open("prices.json"))["stores"].values()))'; then
  git checkout -q -- prices.json; echo "no store could be reached; nothing sent"; exit 1
fi
git commit -q -m "Refresh prices" -- prices.json
# if GitHub's own refresh landed meanwhile, keep this newer one
git push -q || { git pull -q --rebase --autostash -X theirs && git push -q; } || { echo "could not send to GitHub"; exit 1; }
echo "sent"
