import { DEMO, api } from "./api.js";
import { $, LOGO, birr, esc, expiresText, pct } from "./util.js";

const state = { lat: 8.9967, lng: 38.7889, km: 6, category: "", sort: "distance", store: null, stores: [], items: [] };
const markers = new Map();
let map;
let meMarker;

$("#logo").innerHTML = LOGO;
if (DEMO) $("#demo-flag").hidden = false;

async function boot() {
  const [cats, stores, impact] = await Promise.all([api.get("/api/categories"), api.get("/api/stores"), api.get("/api/impact")]);
  state.stores = stores;
  $("#f-deals").textContent = impact.deals_live;
  $("#f-stores").textContent = impact.stores;
  $("#f-saved").textContent = birr(impact.shopper_savings);

  $("#cats").innerHTML = [`<button class="chip on" data-cat="">All</button>`]
    .concat(cats.map((c) => `<button class="chip" data-cat="${c.id}">${esc(c.name)}</button>`)).join("");
  const areas = [...new Map(stores.map((s) => [s.area, s])).values()];
  $("#area").innerHTML = areas.map((s) => `<option value="${s.lat},${s.lng}">Near ${esc(s.area)}</option>`).join("");

  initMap();
  await load();
}

function initMap() {
  map = L.map("map", { zoomControl: true, scrollWheelZoom: true }).setView([state.lat, state.lng], 13);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    maxZoom: 19,
    className: "tiles",
  }).addTo(map);
  meMarker = L.marker([state.lat, state.lng], { icon: L.divIcon({ className: "", html: '<div class="me-dot"></div>', iconSize: [16, 16] }), interactive: false }).addTo(map);
}

async function load() {
  const params = new URLSearchParams({ lat: state.lat, lng: state.lng, km: state.km, sort: state.sort, limit: 500 });
  if (state.category) params.set("category", state.category);
  const data = await api.get(`/api/deals?${params}`);
  state.items = data.items;
  render();
}

function render() {
  const items = state.store ? state.items.filter((d) => d.store.id === state.store) : state.items;
  const storeName = state.store && state.stores.find((s) => s.id === state.store)?.name;
  $("#count").textContent = `${items.length} deal${items.length === 1 ? "" : "s"}${storeName ? "" : ` within ${state.km} km`}`;
  $("#store-filter").hidden = !storeName;
  if (storeName) $("#store-filter span").textContent = storeName;

  $("#deals").innerHTML = items.length
    ? items.map(card).join("")
    : `<div class="empty">No deals here right now. Try a wider distance or another category.</div>`;
  renderMarkers();
}

function card(d) {
  const urgent = d.days_left === 0 ? "act" : d.days_left === 1 ? "act" : "watch";
  return `<article class="deal cat-${d.category}" data-store="${d.store.id}">
    <div class="top">
      <div><h3>${esc(d.product)}</h3><div class="unit">${esc(d.unit)}</div></div>
      <span class="off">−${pct(d.discount)}</span>
    </div>
    <div class="price-row">
      <span class="price">${birr(d.price, d.price % 1 ? 2 : 0)}<small>ETB</small></span>
      <span class="was">${birr(d.unit_price)}</span>
      <span class="badge ${urgent}">${expiresText(d.days_left)}</span>
    </div>
    <div class="meta">
      <button class="store-link" data-store="${d.store.id}">${esc(d.store.name)}</button>
      <span class="num">${d.distance_km < 0.1 ? "here" : `${d.distance_km.toFixed(1)} km`} · <span class="left-qty">${d.quantity} left</span></span>
    </div>
  </article>`;
}

function renderMarkers() {
  const counts = new Map();
  for (const d of state.items) counts.set(d.store.id, (counts.get(d.store.id) || 0) + 1);
  for (const s of state.stores) {
    const n = counts.get(s.id) || 0;
    const cls = state.store === s.id ? "pin sel" : n ? "pin" : "pin none";
    const icon = L.divIcon({ className: "", html: `<div class="${cls}"><span>${n}</span></div>`, iconSize: [34, 34], iconAnchor: [17, 34], popupAnchor: [0, -30] });
    const popup = `<div class="popup"><b>${esc(s.name)}</b><br>${esc(s.area)} · ${esc(s.address)}<br>${esc(s.opening_hours)}<br>${n} deal${n === 1 ? "" : "s"} · <a href="https://www.openstreetmap.org/directions?to=${s.lat},${s.lng}" target="_blank" rel="noopener">Directions</a></div>`;
    let m = markers.get(s.id);
    if (!m) {
      m = L.marker([s.lat, s.lng], { icon }).addTo(map).bindPopup(popup);
      m.on("click", () => selectStore(s.id));
      markers.set(s.id, m);
    } else {
      m.setIcon(icon);
      m.setPopupContent(popup);
    }
  }
}

function selectStore(id) {
  state.store = state.store === id ? null : id;
  render();
  if (state.store) {
    const s = state.stores.find((x) => x.id === id);
    map.panTo([s.lat, s.lng]);
  }
}

function moveTo(lat, lng) {
  state.lat = lat;
  state.lng = lng;
  state.store = null;
  meMarker.setLatLng([lat, lng]);
  map.setView([lat, lng], 13);
  load();
}

// ---------- events ----------
$("#cats").addEventListener("click", (e) => {
  const chip = e.target.closest(".chip");
  if (!chip) return;
  document.querySelectorAll("#cats .chip").forEach((c) => c.classList.toggle("on", c === chip));
  state.category = chip.dataset.cat;
  load();
});
$("#sort").addEventListener("change", (e) => {
  state.sort = e.target.value;
  load();
});
$("#km").addEventListener("input", (e) => ($("#km-val").textContent = `${e.target.value} km`));
$("#km").addEventListener("change", (e) => {
  state.km = Number(e.target.value);
  load();
});
$("#area").addEventListener("change", (e) => {
  const [lat, lng] = e.target.value.split(",").map(Number);
  moveTo(lat, lng);
});
$("#locate").addEventListener("click", () => {
  if (!navigator.geolocation) return;
  navigator.geolocation.getCurrentPosition((p) => moveTo(p.coords.latitude, p.coords.longitude), () => {}, { timeout: 8000 });
});
$("#deals").addEventListener("click", (e) => {
  const link = e.target.closest(".store-link");
  if (link) selectStore(Number(link.dataset.store));
});
$("#deals").addEventListener("mouseover", (e) => {
  const card = e.target.closest(".deal");
  for (const [id, m] of markers) m.getElement()?.firstElementChild?.classList.toggle("sel", card && Number(card.dataset.store) === id || state.store === id);
});
$("#store-filter button").addEventListener("click", () => selectStore(state.store));

boot();
