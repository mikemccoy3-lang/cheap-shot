const $ = id => document.getElementById(id), usd = n => "$" + n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const esc = s => s.replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const cents = n => n < 1 ? (n * 100).toFixed(1) + "¢" : usd(n);
const HOUR = 36e5, STALE = 12 * HOUR, EXPIRED = 72 * HOUR;   // label older prices; stop showing them after 3 days
const age = s => s.checked ? Date.now() - new Date(s.checked) : Infinity;
const itemAge = i => i.at ? Date.now() - new Date(i.at) : age(data.stores[i.store]);
let data, shown = 10;
const store = { get: k => { try { return localStorage.getItem("cs-" + k); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem("cs-" + k, v); } catch {} } };

function ago(iso) {
  const m = Math.max(0, Math.round((Date.now() - new Date(iso)) / 6e4));
  return m < 2 ? "just now" : m < 90 ? m + " minutes ago" : m < 2880 ? Math.round(m / 60) + " hours ago" : Math.round(m / 1440) + " days ago";
}
function card(o, best) {
  const i = o.item, s = data.stores[i.store], tags = [];
  if (i.was) tags.push(`<span class="sale">Sale, was ${usd(i.was)}</span>`);
  if (itemAge(i) > STALE) tags.push(`<span class="old">Price from ${ago(i.at || s.checked)}</span>`);
  if (i.steel) tags.push("<span>Steel case</span>");
  if (i.reman) tags.push("<span>Remanufactured</span>");
  if (i.uses.includes("other")) tags.push("<span>Check bullet type</span>");
  const packs = o.packs > 1 ? `${o.packs} packs of ${i.rounds.toLocaleString()}` : `${o.rounds.toLocaleString()} rounds`;
  const ship = o.ship ? `${o.est ? "about " : ""}${usd(o.ship)} shipping` : "free shipping";
  return `<a class="deal${best ? " best" : ""}" href="${esc(i.url)}" target="_blank" rel="noopener">
    <div class="row"><span class="cpr">${cents(o.cpr)} <small>a round</small></span><span class="tot">${o.est ? "≈ " : ""}${usd(o.total)}</span></div>
    <p class="name">${esc(i.title.replace(/^\[SALE\]\s*/, ""))}</p>
    <p class="fine">${packs}, ${usd(o.goods)} + ${ship}</p>
    ${tags.length ? `<div class="tags">${tags.join("")}</div>` : ""}
    <div class="go">${best ? "Buy at" : "See it at"} ${esc(s.name)}</div></a>`;
}
function draw() {
  const cal = $("cal").value, use = $("use").value, want = +$("qty").value, r = rank(data, cal, use, want), best = r.near[0];
  const all = Object.values(data.stores), fresh = all.filter(s => age(s) <= STALE), newest = all.map(s => s.checked).filter(Boolean).sort().pop();
  $("status").className = fresh.length < all.length ? "warn" : "";
  $("status").textContent = fresh.length === all.length ? `All ${all.length} stores checked, latest ${ago(newest)}.`
    : fresh.length ? `${fresh.length} of ${all.length} stores checked recently. Older prices are labeled.`
    : `Prices last checked ${ago(newest)}. Confirm at the store.`;
  $("top").innerHTML = best ? `<h2>Best price near ${want.toLocaleString()} rounds</h2>` + card(best, true) : `<h2>Nothing near ${want.toLocaleString()} rounds</h2><p class="fine">No store has this in stock in that amount right now. Try another quantity or use.</p>`;
  const alt = (o, h) => o ? `<h2>${h}</h2>` + (best ? `<p class="save">Saves ${cents(best.cpr - o.cpr)} a round, ${usd(Math.abs(o.total - best.total))} ${o.total > best.total ? "more" : "less"} in total</p>` : "") + card(o) : "";
  $("alts").innerHTML = alt(r.fewer, "Better value: buy fewer") + alt(r.more, "Better value: buy more");
  const rest = r.near.slice(1);
  $("list").innerHTML = rest.length ? `<h2>${rest.length} more near ${want.toLocaleString()}</h2>` + rest.slice(0, shown).map(o => card(o)).join("") : "";
  $("more").hidden = rest.length <= shown;
}
function foot() {
  const L = Object.values(data.stores).map(s => `<li><a href="${esc(s.home)}" target="_blank" rel="noopener">${esc(s.name)}</a>: ${s.count.toLocaleString()} listings${age(s) > EXPIRED ? " (hidden, too old)" : ""}, checked ${s.checked ? ago(s.checked) : "never"}. ${s.free ? `Free shipping over $${s.free}. ` : ""}${s.ship ? `Otherwise ${usd(s.ship)}.` : `${s.free ? "Otherwise shipping is" : "Shipping is"} estimated by weight.`}</li>`).join("");
  $("foot").innerHTML = `<h2>Stores checked</h2><ul>${L}</ul><p>“About” means the store only shows shipping at checkout, so it's an estimate. Sales tax isn't included.</p><p>You buy from the store, which handles payment, age checks and delivery rules. Federal minimum age is 18 for rifle and shotgun ammo and 21 for handgun ammo. Some ranges don't allow steel case, so check first.</p>`;
}
for (const id of ["cal", "use", "qty"]) $(id).addEventListener("change", () => { store.set(id, $(id).value); shown = 10; draw(); });
$("pick").addEventListener("submit", e => e.preventDefault());
$("more").addEventListener("click", () => { shown += 15; draw(); });
$("share").addEventListener("click", async () => {
  const url = location.href.split(/[?#]/)[0];
  if (navigator.share) return navigator.share({ title: "Cheap Shot", text: "Lowest delivered ammo prices", url }).catch(() => {});
  try { await navigator.clipboard.writeText(url); $("share").textContent = "Link copied"; } catch { prompt("Copy this link", url); }
});
async function load() {
  try {
    const r = await fetch("prices.json", { cache: "no-cache" });
    if (!r.ok) throw 0;
    data = await r.json();
    data.items = data.items.filter(i => itemAge(i) <= EXPIRED);
  } catch { if (!data) $("status").textContent = "Couldn't load prices. Check your connection and reopen the app."; return; }
  if (!$("cal").options.length) {
    for (const k of data.order) $("cal").add(new Option(data.calibers[k].label, k));   // 9mm is first, so it is the default
    for (const id of ["cal", "use", "qty"]) { const v = store.get(id); if (v && [...$(id).options].some(o => o.value === v)) $(id).value = v; }
  }
  draw(); foot();
}
load();
document.addEventListener("visibilitychange", () => { if (!document.hidden) load(); });
if ("serviceWorker" in navigator && location.protocol === "https:") navigator.serviceWorker.register("sw.js");
