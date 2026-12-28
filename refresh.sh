#!/bin/zsh
# Runs on Mike's Mac (launchd job com.cheapshot.prices): refresh prices and send them to GitHub.
export PATH="/Applications/Xcode.app/Contents/Developer/usr/bin:/opt/homebrew/bin:/usr/bin:/usr/bin:/bin:/usr/sbin"
export GIT_TERMINAL_PROMPT=0
cd "${0:A:h}" || exit 1
LOG=~/Library/Logs/cheap-shot.log
[ -f "$LOG" ] && tail -n 300 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"
exec >> "$LOG" 2>&1
# launchd starts this every hour. Only go on if the latest 6am / noon / 6pm refresh hasn't succeeded yet.
if [ "$1" != now ] && ! python3 - <<'PY'
import datetime as d, pathlib, sys
now, mark = d.datetime.now(), pathlib.Path(".last-refresh")
slot = max(t for day in (0, 1) for h in (6, 12, 18) if (t := (now - d.timedelta(days=day)).replace(hour=h, minute=0, second=0, microsecond=0)) <= now)
sys.exit(mark.exists() and d.datetime.fromtimestamp(mark.stat().st_mtime) >= slot)
PY
then exit 0; fi
echo "== $(date '+%Y-%m-%d %H:%M')"
caffeinate -is -w $$ &      # stay awake until this script ends
# after waking up, give the network up to 5 minutes
for i in {1..30}; do curl -sf -m 8 -o /dev/null https://github.com && break; sleep 10; done
git pull -q --rebase --autostash || { git rebase --abort 2>/dev/null; echo "could not update from GitHub"; exit 1; }
python3 collect.py || exit 1
GOOD=$(python3 -c 'import json; d=json.load(open("prices.json")); print(sum(s["checked"]==d["updated"] for s in d["stores"].values()), sum(s["ok"] for s in d["stores"].values()))')
if [ "${GOOD% *}" = 0 ]; then
  git checkout -q -- prices.json; echo "no store could be reached; trying again next hour"; exit 1
fi
git commit -q -m "Refresh prices" -- prices.json
# if GitHub's own refresh landed meanwhile, keep this newer one
git push -q || { git pull -q --rebase --autostash -X theirs && git push -q; } || { echo "could not send to GitHub"; exit 1; }
if [ "${GOOD#* }" -ge 3 ]; then touch .last-refresh; echo "sent"; else echo "sent what worked; trying again next hour"; fi
