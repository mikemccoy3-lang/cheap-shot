#!/usr/bin/env python3
"""Cheap Shot price collector. Standard library only. Writes prices.json.

Rule: no wrong number passes silently. A listing whose caliber, round count or
price can't be read with confidence is dropped and counted in the report."""
import concurrent.futures as cf, datetime, html, json, pathlib, re, sys, time, urllib.error, urllib.parse, urllib.request

HERE = pathlib.Path(__file__).parent
UA = "Mozilla/5.0 (compatible; CheapShotPriceChecker/1.0)"
PAUSE = 1.0       # seconds between requests to the same store
# dev only: --raw DIR saves what the stores returned; adding --cached re-reads it without contacting them
RAW = pathlib.Path(sys.argv[sys.argv.index("--raw") + 1]) if "--raw" in sys.argv else None
CACHE = "--cached" in sys.argv
MAX_PAGES = 6     # per caliber, per store

# caliber id: (label, title pattern, lowest / highest believable $ per round)
CALIBERS = {
    "9mm":    ("9mm Luger", r"\b9\s?mm\b(?!\s*(makarov|browning|flobert|largo|steyr))|\b9x19", .12, 4),
    "45acp":  (".45 ACP", r"\b45\s?(acp|auto)\b(?!\s*rim)", .25, 5),
    "380":    (".380 ACP", r"\b380(\b|acp)", .18, 4),
    "38spl":  (".38 Special", r"\b38\s?(special|spl)", .22, 5),
    "22lr":   (".22 LR", r"\b22\s?(lr|long rifle)\b", .03, 1.2),
    "223":    ("5.56 / .223", r"\b223\b(?!\s*wssm)|\b5\.56", .25, 6),
    "308":    (".308 / 7.62x51", r"\b308\b(?!\s*(marlin|norma))|\b7\.62\s?x\s?51", .4, 8),
    "762x39": ("7.62x39", r"\b7\.62\s?x\s?39", .28, 5),
    "12ga":   ("12 Gauge", r"\b12\s?(ga|gauge)\b", .2, 8),
}
# free = order total where shipping becomes free; ship = published flat rate (null: only quoted at checkout, so estimated).
# pounds per round, for estimating shipping where a store only quotes it at checkout
LBS = {"9mm": .027, "45acp": .047, "380": .022, "38spl": .035, "22lr": .0075, "223": .027, "308": .054, "762x39": .037, "12ga": .1}
STORES = json.loads((HERE / "stores.json").read_text())


class Host:
    """Fetches from one store: paced, and never a path its robots.txt disallows."""
    def __init__(self, base):
        self.base, self.last, self.rules = base, 0, []
        active = False; prev_agent = False
        for line in self._raw("/robots.txt")[0].splitlines():
            key, _, val = line.split("#")[0].partition(":")
            key, val = key.strip().lower(), val.strip()
            if key == "user-agent":
                active = (active if prev_agent else False) or val == "*"; prev_agent = True
            elif key:
                prev_agent = False
                if active and key in ("allow", "disallow") and val:
                    rx = re.escape(val).replace(r"\*", ".*").replace(r"\$", "$")
                    self.rules.append((len(val), key == "allow", re.compile(rx)))

    def _raw(self, path):
        for wait in (3, 10, None):          # retry dropped connections, never a refusal from the store
            try: return self._once(path)
            except urllib.error.HTTPError: raise
            except OSError:
                if wait is None: raise
                time.sleep(wait)

    def _once(self, path):
        time.sleep(max(0, self.last + PAUSE - time.time()))
        try:
            req = urllib.request.Request(urllib.parse.urljoin(self.base, path), headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=25) as r:
                return r.read().decode("utf-8", "ignore"), r.headers
        finally:
            self.last = time.time()

    def get(self, path):
        hits = [(n, ok) for n, ok, rx in self.rules if rx.match(path)]
        if hits and not max(hits)[1]:
            raise PermissionError(f"robots.txt disallows {path}")
        return self._raw(path)


def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()

def money(s):
    m = re.search(r"\$\s*([\d,]+(?:\.\d{2})?)", s)
    return float(m[1].replace(",", "")) if m else None

def woo(host, store, cal, cat):
    """WooCommerce public product list."""
    for page in range(1, MAX_PAGES + 1):
        body, hd = host.get(f"/wp-json/wc/store/v1/products?category={cat}&per_page=100&stock_status=instock&page={page}")
        for p in json.loads(body):
            pr = p["prices"]; div = 10 ** pr["currency_minor_unit"]
            if pr.get("price_range") or p.get("has_options") or not p["is_in_stock"]:
                continue
            yield dict(title=clean(p["name"]), url=p["permalink"], price=int(pr["price"]) / div, was=int(pr["regular_price"]) / div)
        if page >= int(hd.get("x-wp-totalpages") or 1): break

def magento(host, store, cal, path):
    """Bulk Ammo and Ammunition To Go share a layout."""
    for page in range(1, MAX_PAGES + 1):
        body, _ = host.get(path + (f"?p={page}" if page > 1 else ""))
        for c in re.split(r'<li class="(?=[^"]*\bitem\b[^"]*"[^>]*data-pid)', body)[1:]:
            c = re.split(r'</li>\s*(?:<li|</ul|</ol|<!--)', c)[0]   # never read past this product's own card
            a = re.search(r'<a[^>]*class="[^"]*product-name[^"]*"[^>]*>(.*?)</a>', c, re.S)
            u = re.search(r'href="(https?://[^"#]+)"', c)
            if not (a and u): continue
            sp = re.search(r'special-price.*?class="price"[^>]*>(.*?)<', c, re.S)
            old = re.search(r'old-price.*?class="price"[^>]*>(.*?)<', c, re.S)
            reg = re.search(r'regular-price.*?class="price"[^>]*>(.*?)<', c, re.S)
            price = money((sp or reg)[1]) if (sp or reg) else None
            ppr = re.search(r'b-price_ppr">\s*\$([\d.]+)', c)
            instock = bool(re.search(r'in-stock|btn-cart|Add to Cart', c)) and not re.search(r'out-of-stock|Out of Stock|Notify', c)
            if instock:
                yield dict(title=clean(a[1]), url=u[1], price=price, was=money(old[1]) if old else None, ppr=float(ppr[1]) if ppr else None)
        if not re.search(r'[?&]p=%d\b' % (page + 1), body): break

def bigcommerce(host, store, cal, path):
    for page in range(1, MAX_PAGES + 1):
        body, _ = host.get(path + (f"?page={page}" if page > 1 else ""))
        for c in body.split('<li class="product">')[1:]:
            c = c.split("</article>")[0]
            a = re.search(r'class="card-title">\s*<a.*?href="([^"]+)"\s*>(.*?)</a>', c, re.S)
            pr = re.search(r'data-product-price-without-tax[^>]*>(.*?)<', c, re.S)
            old = re.search(r'data-product-non-sale-price-without-tax[^>]*>(.*?)<', c, re.S)
            if a and pr and "action&#x3D;add" in c:
                yield dict(title=clean(a[2]), url=a[1], price=money(pr[1]), was=money(old[1]) if old else None)
        if not re.search(r'[?&]page=%d\b' % (page + 1), body): break

READERS = dict(woo=woo, magento=magento, bigcommerce=bigcommerce)


def rounds_of(t):
    """Total rounds in the package, or None when the title is unclear."""
    t = re.sub(r"(?<=\d),(?=\d{3})", "", t)
    unit = r"(?:rounds?|rds?|shells?|cartridges?|ct)\b"
    m = re.search(r"\[\s*(\d+)\s*box(?:es)?\s*\]\s*(\d+)\s*" + unit, t, re.I)
    per = re.search(r"\b(\d+)\s*/\s*box", t, re.I)
    if m:
        total = int(m[2])
        return total if not per or int(per[1]) * int(m[1]) == total else None
    found = {int(x) for x in re.findall(r"\b(\d{1,5})[\s-]*" + unit, t, re.I)}
    if len(found) == 1: return found.pop()
    if not found and per: return int(per[1])
    return None

def uses_of(t, cal):
    r = []
    hp = r"\b(s?jhp|[ls]*wchp|lswchp|shp|honeybadger|dpx|tac-xp|safety slug|controlled chaos|bonded|tactical|underwood|penetrator|punisher|xtp|hst|bjhp|jhp\w*|hp|hollow point|gold dot|critical (defense|duty)|defen[sc]e|defender|v-?crown|punch|hydra|ranger|pdx1|golden saber|personal protection|protection|ftx|flexlock|guard dog|duty)\b"
    hunt = r"\b(sp|s?jsp|sprn|spce|pp|interlock|whitetail|gameking|blitzking|psp|soft point|hunt\w*|ballistic tip|v-?max|sst|gmx|cx|eld-?x|accubond|partition|power-?shok|power-?point|core-?lokt|fusion|varmint|deer|turkey|dove|pheasant|quail|duck|goose|waterfowl|upland|game|steel shot|bismuth|tss|heavy field|super-?x|polymer tip|tipped|ttsx|tsx)\b"
    if cal == "12ga":
        if re.search(r"buck|defen[sc]e|flitecontrol|\b0{1,3}\b", t, re.I): r.append("defense")
        if re.search(r"slug|buck|" + hunt, t, re.I): r.append("hunting")
        if re.search(r"target|clay|trap|skeet|sporting|\baa\b|gun club|top gun|(#|no\.? ?)(7\.?5|7 1/2|8|9)\b|[^\d](7\.5|7-1/2|7 1/2)\b", t, re.I) and "defense" not in r: r.append("range")
        return r or ["hunting"]
    if cal == "22lr":
        r = ["range"]
        if re.search(r"\bhp\b|\w*hp\b|hollow", t, re.I): r.append("hunting")
        return r
    if re.search(hp, t, re.I): r += ["defense", "hunting"] if cal == "308" else ["defense"]
    if re.search(hunt, t, re.I): r.append("hunting")
    if re.search(r"fmj|full metal|tmj|tsj|\bmc\b|ball|lrn|lead round|wadcutter|\bl?swc\b|\bwc\b|target|range|training|flat nose|\brn\b|match|otm|frangible|m193|m855|ss109|xm\d|syntech|bthp|hpbt|green tip|wad cutter|lfn|cnl|beb|tmk|xtp match|plated|rnfp|\bfp\b", t, re.I): r.append("range")
    # full metal jacket and target loads are never self-defense, whatever the product line is called
    if re.search(r"fmj|full metal|\btmj\b|\btsj\b|\btarget\b|\btraining\b", t, re.I) and not re.search(r"jhp|hollow|\bhp\b", t, re.I): r = [x for x in r if x != "defense"] + ["range"]
    if re.search(r"bthp|hpbt|match|otm", t, re.I): r = [x for x in r if x != "defense"]
    return sorted(set(r)) or ["other"]

BRANDS = "Aguila|American Eagle|Armscor|Barnaul|Belom|Black Hills|Blazer|Browning|Buffalo Bore|CCI|Corbon|Estate|Federal|Fiocchi|Frontier|Geco|Gorilla|Hornady|HSM|Igman|IMI|Kent|Lapua|Liberty|Magtech|Maxx ?Tech|MFS|Norma|Nosler|Patriot Sports|PMC|Prvi Partizan|PPU|Red Army|Remington|Rio|Rottweil|Saltech|Scorpio|Sellier (?:&|and) Bellot|S&B|Sig Sauer|Speer|Sterling|Tela Impex|Tula(?:mmo)?|Turan|Underwood|Winchester|Wolf|ZSR|ZQI|NobelSport|Challenger|Monarch|New Republic|Ammo Inc|Eley|SK|Norinco|Herters|Sterling|Bosna|GGG|Hotshot|Pobjeda|Veteran|BVAC|Military Surplus|Swiss P|Mesko|Clever|Baschieri|Precision One|Atomic|Black Aces|Cheddite|Score|Hevi-?\w+"

def normalise(raw, store, cal, drop):
    t, (_, rx, lo, hi) = raw["title"], CALIBERS[cal]
    probe = re.sub(r"(?<![\d.])\.(?=\d)", " ", t)
    probe = probe.replace("×", "x")
    if not re.search(rx, probe, re.I) or re.search(r"\b(primers?|brass only|unprimed|projectiles?|snap caps?|shot ?shells? (?:number|by cci)|pest control|#1[12] shot|blanks?|dummy|magazine|mags?\b.*combo|sampler|assort\w*|mixed)\b", t, re.I):
        return drop("wrong caliber or not ammo", t)
    n = rounds_of(t)
    if not n: return drop("round count unclear", t)
    if not raw["price"]: return drop("no price", t)
    cpr = raw["price"] / n
    if not lo <= cpr <= hi: return drop("price per round not believable", f"{t} (${raw['price']} / {n})")
    if raw.get("ppr") and abs(raw["ppr"] - cpr) > .011: return drop("disagrees with the store's own per-round price", f"{t} ({cpr:.3f} vs {raw['ppr']})")
    b = re.search(r"\b(" + BRANDS + r")\b", t, re.I); g = re.search(r"\b(\d{2,3}(?:\.\d)?)[\s-]*(?:gr|grain)\b", t, re.I)
    was = raw.get("was")
    return dict(store=store, cal=cal, title=t, url=raw["url"], brand=b[1] if b else None, grain=g[1] if g else None, rounds=n,
        price=round(raw["price"], 2), was=round(was, 2) if was and was > raw["price"] + .01 else None,
        freeShip=bool(re.search(r"free shipping", t, re.I)), uses=uses_of(t, cal),
        steel=bool(re.search(r"steel[\s-]*(case|cased)|\bsteel\b(?!\s*(shot|core))", t, re.I)) and cal != "12ga",
        reman=bool(re.search(r"reman|reload|refurb", t, re.I)))

def run_store(name):
    s, items, dropped, errors, rawlist, failed = STORES[name], {}, {}, [], [], []
    try: host = None if CACHE else Host(s["base"])
    except Exception as e: return name, [], {}, [f"robots.txt: {e}"], list(s["pages"])
    def drop(why, what): dropped.setdefault(why, []).append(what)
    for cal, target in s["pages"].items():
        if CACHE: break
        try:
            for raw in READERS[s["kind"]](host, name, cal, target):
                rawlist.append([cal, raw])
        except Exception as e: errors.append(f"{cal}: {type(e).__name__} {e}"); failed.append(cal)
    raw_file = RAW and RAW / f"{name}.json"
    if CACHE: rawlist = json.loads(raw_file.read_text())
    elif raw_file: raw_file.write_text(json.dumps(rawlist))
    for cal, raw in rawlist:
        it = normalise(raw, name, cal, drop)
        if it: items[(it["url"], cal)] = it
    # a caliber that broke off partway is replaced by its last complete list (see main)
    return name, [i for i in items.values() if i["cal"] not in failed], dropped, errors, failed

def main():
    out = HERE / "prices.json"
    old = json.loads(out.read_text()) if out.exists() else {"items": [], "stores": {}}
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    items, stores, report = [], {}, {}
    with cf.ThreadPoolExecutor(len(STORES)) as ex:
        for name, got, dropped, errors, failed in ex.map(run_store, STORES):
            was = old["stores"].get(name, {}).get("checked")
            kept = [i | {"at": i.get("at") or was} for i in old["items"] if i["store"] == name and (i["cal"] in failed or not got)]
            ok, stamp = bool(got) and not errors, now if got else was
            if not got: kept = [{k: v for k, v in i.items() if k != "at" or v != was} for i in kept]
            got += kept     # "at" marks a price older than the store's own check time
            stores[name] = {k: STORES[name][k] for k in ("name", "home", "free", "ship")} | {"checked": stamp, "ok": ok, "count": len(got)}
            items += got; report[name] = {"errors": errors, "dropped": dropped}
            print(f"{name:9} {len(got):4} listings  dropped {sum(map(len, dropped.values())):3}  errors {errors or 'none'}")
    if not items: sys.exit("No prices at all; keeping the previous file.")
    out.write_text(json.dumps({"updated": now, "order": list(CALIBERS), "calibers": {k: {"label": v[0], "lbs": LBS[k]} for k, v in CALIBERS.items()}, "stores": stores, "items": sorted(items, key=lambda i: (i["cal"], i["price"] / i["rounds"]))}, separators=(",", ":")))
    (HERE / "report.json").write_text(json.dumps(report, indent=1))

if __name__ == "__main__": main()
