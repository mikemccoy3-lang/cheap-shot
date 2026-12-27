# Cheap Shot
Phone web app that ranks in-stock ammo by delivered cost per round.

- `collect.py` reads five stores and writes `prices.json`. It follows each store's robots.txt, waits between requests, and drops any listing it can't read with confidence (see `report.json` after a run).
- `stores.json` lists the stores, caliber pages and shipping rules.
- `rank.js` holds the price math. `app.js`, `app.css` and `index.html` are the app.
- `.github/workflows/prices.yml` refreshes prices three times a day once this is on GitHub.

Refresh by hand: `python3 collect.py`
