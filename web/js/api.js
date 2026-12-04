// Talks to the LastBite API. On GitHub Pages (or with ?demo) there is no server, so the same calls are
// answered from a snapshot of the demo data, with dates moved to today. Changes stay in the tab.

import { addDays, daysBetween, distanceKm, isoToday } from "./util.js";

export const DEMO = location.hostname.endsWith("github.io") || new URLSearchParams(location.search).has("demo");
const TOKEN_KEY = "lastbite.token";

export const token = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (t) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

async function http(method, path, body) {
  const headers = { "Content-Type": "application/json" };
  if (token.get()) headers.Authorization = `Bearer ${token.get()}`;
  const res = await fetch(path, { method, headers, body: body ? JSON.stringify(body) : undefined });
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join(", ") : data.detail;
    const error = new Error(detail || `Request failed (${res.status})`);
    error.status = res.status;
    throw error;
  }
  return data;
}

// ---------- demo backend ----------
let snap = null;
async function snapshot() {
  if (snap) return snap;
  const raw = await (await fetch("demo/snapshot.json")).json();
  const shift = daysBetween(raw.generated, isoToday());
  const move = (iso) => (iso ? addDays(iso.slice(0, 10), shift) + iso.slice(10) : iso);
  for (const d of raw.deals) d.expiry = move(d.expiry);
  for (const b of raw.owner.inventory) {
    b.expiry = move(b.expiry);
    b.received = move(b.received);
  }
  for (const a of raw.owner.alerts) a.created = move(a.created);
  for (const t of raw.owner.stats.timeline) t.date = move(t.date);
  raw.schedules = Object.fromEntries(raw.categories.map((c) => [c.id, c.schedule]));
  snap = raw;
  return raw;
}

function discountFor(schedule, days) {
  if (days < 0) return 0;
  for (const [limit, off] of schedule) if (days <= limit) return off;
  return 0;
}

const PERISHABLE = new Set(["bakery", "dairy", "meat", "produce", "ready_meals"]);
function levelFor(category, days, off) {
  if (days < 0) return "expired";
  if (days === 0 || (days <= 1 && PERISHABLE.has(category))) return "act";
  return off > 0 ? "watch" : "ok";
}

async function demo(method, path, body) {
  const s = await snapshot();
  const url = new URL(path, location.href);
  const q = Object.fromEntries(url.searchParams);
  const route = `${method} ${url.pathname.replace(/^.*\/api\//, "/api/")}`;
  const fail = (status, msg) => {
    const e = new Error(msg);
    e.status = status;
    throw e;
  };

  if (route === "GET /api/categories") return s.categories;
  if (route === "GET /api/stores") return s.stores;
  if (route === "GET /api/impact") return s.impact;
  if (route === "GET /api/deals") {
    const lat = Number(q.lat ?? 9.0108);
    const lng = Number(q.lng ?? 38.7613);
    const km = Number(q.km ?? 10);
    let items = s.deals
      .map((d) => ({ ...d, distance_km: Math.round(distanceKm(lat, lng, d.store.lat, d.store.lng) * 100) / 100 }))
      .filter((d) => d.distance_km <= km && (!q.category || d.category === q.category));
    const keys = {
      distance: (a, b) => a.distance_km - b.distance_km || b.discount - a.discount,
      discount: (a, b) => b.discount - a.discount || a.distance_km - b.distance_km,
      soonest: (a, b) => a.days_left - b.days_left || a.distance_km - b.distance_km,
      price: (a, b) => a.price - b.price || a.distance_km - b.distance_km,
    };
    items.sort(keys[q.sort || "distance"]);
    return { count: items.length, items };
  }
  if (route === "POST /api/login") {
    if (body.email.trim().toLowerCase() !== "bole@lastbite.demo" || body.password !== "lastbite-demo") {
      fail(401, "In the demo, sign in as bole@lastbite.demo / lastbite-demo");
    }
    return { token: "demo", owner: s.owner.me.owner, store: s.owner.me.store };
  }
  if (!token.get()) fail(401, "Sign in first");
  const o = s.owner;
  if (route === "GET /api/me") return o.me;
  if (route === "GET /api/stats") return o.stats;
  if (route === "GET /api/alerts") return o.alerts.filter((a) => q.include_done || !a.acknowledged);
  if (route === "GET /api/inventory") return o.inventory.filter((b) => b.quantity > 0 && (!q.level || b.level === q.level));
  if (route === "POST /api/alerts/scan") return { new_alerts: 0 };
  if (route === "PATCH /api/store") {
    Object.assign(o.me.store, body);
    return o.me.store;
  }
  let m = url.pathname.match(/\/api\/alerts\/(\d+)\/ack$/);
  if (m && method === "POST") {
    const a = o.alerts.find((x) => x.id === Number(m[1]));
    if (a) a.acknowledged = true;
    return { id: Number(m[1]), acknowledged: true };
  }
  m = url.pathname.match(/\/api\/inventory\/(\d+)(?:\/(sold|waste))?$/);
  if (m) {
    const b = o.inventory.find((x) => x.id === Number(m[1]));
    if (!b) fail(404, "No such batch");
    if (method === "DELETE") {
      o.inventory.splice(o.inventory.indexOf(b), 1);
      return null;
    }
    if (body.quantity > b.quantity) fail(422, `Only ${b.quantity} left`);
    if (m[2] === "sold" && b.days_left < 0) fail(422, "This batch has expired and can't be sold");
    b.quantity -= body.quantity;
    if (m[2] === "waste") b.wasted += body.quantity;
    else if (b.on_sale) b.sold_discounted += body.quantity;
    else b.sold_full += body.quantity;
    return b;
  }
  if (route === "POST /api/inventory") {
    const days = daysBetween(isoToday(), body.expiry);
    const off = discountFor(s.schedules[body.category], days);
    const step = body.unit_price < 20 ? 0.5 : 1;
    const item = {
      ...body, id: Date.now(), received: isoToday(), days_left: days, discount: off,
      price: Math.round((body.unit_price * (1 - off)) / step) * step, level: levelFor(body.category, days, off),
      on_sale: off > 0 && days >= 0, sold_discounted: 0, sold_full: 0, wasted: 0,
    };
    o.inventory.push(item);
    return item;
  }
  fail(404, "Not available in the demo");
}

export const api = {
  get: (path) => (DEMO ? demo("GET", path) : http("GET", path)),
  post: (path, body = {}) => (DEMO ? demo("POST", path, body) : http("POST", path, body)),
  patch: (path, body) => (DEMO ? demo("PATCH", path, body) : http("PATCH", path, body)),
  del: (path) => (DEMO ? demo("DELETE", path) : http("DELETE", path)),
};
