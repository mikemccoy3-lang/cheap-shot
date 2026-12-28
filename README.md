# Cheap Shot
Phone web app that ranks in-stock ammo by delivered cost per round.

- `collect.py` reads five stores and writes `prices.json`. It follows each store's robots.txt, waits between requests, and drops any listing it can't read with confidence (see `report.json` after a run).
- `stores.json` lists the stores, caliber pages and shipping rules.
- `rank.js` holds the price math. `app.js`, `app.css` and `index.html` are the app.
- `refresh.sh` runs on the Mac at 6am, noon and 6pm, retrying hourly if one fails; `./refresh.sh now` forces it (launchd job `com.cheapshot.prices`, log in `~/Library/Logs/cheap-shot.log`). To remove it: `launchctl bootout gui/$(id -u)/com.cheapshot.prices` and delete `~/Library/LaunchAgents/com.cheapshot.prices.plist`.
- `.github/workflows/prices.yml` is the backup on GitHub. It only runs when prices are over 9 hours old, and two stores block it.

Refresh by hand: `python3 collect.py`
