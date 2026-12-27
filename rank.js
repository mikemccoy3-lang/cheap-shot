// All price math lives here so it can be tested on its own.
function offer(item, packs, store, lbs) {
  const rounds = item.rounds * packs, goods = item.price * packs;
  const free = item.freeShip || (store.free && goods >= store.free);
  const est = !free && !store.ship;                       // store only quotes shipping at checkout
  const ship = free ? 0 : store.ship || Math.round(10 + 0.5 * lbs * rounds);
  const total = goods + ship;
  return { item, packs, rounds, goods, ship, est, total, cpr: total / rounds };
}
// Results near the wanted quantity, plus any other size that costs less per round delivered.
function rank(data, cal, use, want) {
  const lbs = data.calibers[cal].lbs, near = [], other = [];
  for (const i of data.items) {
    if (i.cal !== cal || !(i.uses.includes(use) || i.uses.includes("other"))) continue;
    const s = data.stores[i.store], n = Math.max(1, Math.round(want / i.rounds)), o = offer(i, n, s, lbs);
    if (o.rounds >= want * 0.8 && o.rounds <= want * 1.25) near.push(o);
    else other.push(offer(i, 1, s, lbs));
    if (n > 1) other.push(offer(i, 1, s, lbs));
  }
  const by = (a, b) => a.cpr - b.cpr || a.total - b.total;
  near.sort(by); other.sort(by);
  const beat = near.length ? near[0].cpr - 0.005 : Infinity;
  const fewer = other.find(o => o.rounds < want * 0.8 && o.cpr < beat);
  const more = other.find(o => o.rounds > want * 1.25 && o.cpr < beat);
  return { near, fewer, more };
}
if (typeof module !== "undefined") module.exports = { offer, rank };
