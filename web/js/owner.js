import { DEMO, api, token } from "./api.js";
import { $, $$, LOGO, addDays, birr, daysBetween, esc, expiresText, isoToday, pct, shortDate, toast } from "./util.js";

const LEVELS = { expired: "Remove", act: "Sell today", watch: "On sale", ok: "Fresh" };
let categories = [];
let me = null;

$("#logo").innerHTML = LOGO;
if (DEMO) $("#demo-flag").hidden = false;

// ---------- sign in ----------
async function start() {
  if (!token.get()) return showSignin();
  try {
    me = await api.get("/api/me");
  } catch {
    token.clear();
    return showSignin();
  }
  categories = await api.get("/api/categories");
  $("#signin").hidden = true;
  $("#app").hidden = false;
  $("#signout").hidden = false;
  $("#store-name").textContent = me.store.name;
  $("#store-area").textContent = `${me.store.area} · ${me.owner.name}`;
  route();
}

function showSignin() {
  $("#app").hidden = true;
  $("#signout").hidden = true;
  $("#signin").hidden = false;
}

$("#signin-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = new FormData(e.target);
  try {
    const res = await api.post("/api/login", { email: form.get("email"), password: form.get("password") });
    token.set(res.token);
    $("#signin-error").textContent = "";
    start();
  } catch (err) {
    $("#signin-error").textContent = err.message;
  }
});
$("#use-demo").addEventListener("click", () => {
  $("#signin-form").email.value = "bole@lastbite.demo";
  $("#signin-form").password.value = "lastbite-demo";
  $("#signin-form").requestSubmit();
});
$("#signout").addEventListener("click", () => {
  token.clear();
  location.hash = "";
  showSignin();
});

// ---------- routing ----------
const views = { today, inventory, alerts, settings };
window.addEventListener("hashchange", route);
function route() {
  if ($("#app").hidden) return;
  const name = location.hash.slice(1) || "today";
  $$(".side a").forEach((a) => a.classList.toggle("on", a.dataset.view === name));
  (views[name] || today)();
  refreshCount();
}

async function refreshCount() {
  const list = await api.get("/api/alerts");
  $("#alert-count").textContent = list.length || "";
}

const catName = (id) => categories.find((c) => c.id === id)?.name ?? id;
const levelBadge = (level) => `<span class="badge ${level}">${LEVELS[level]}</span>`;

// ---------- Today ----------
async function today() {
  const [s, list] = await Promise.all([api.get("/api/stats"), api.get("/api/alerts")]);
  const max = Math.max(1, ...s.timeline.map((t) => t.value));
  const catMax = Math.max(1, ...s.at_risk_by_category.map((c) => c.value));
  const now = new Date().toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });
  $("#page").innerHTML = `
    <div class="page-head">
      <div><h1>Today</h1><p>${now}. ${s.to_remove ? `<b>${s.to_remove}</b> to take off the shelf, ` : ""}${s.act_today} to sell today, ${s.deals_live} on sale.</p></div>
      <div class="actions">
        <button class="btn" id="scan"><svg viewBox="0 0 24 24"><path d="M21 12a9 9 0 1 1-2.6-6.4" /><path d="M21 3v6h-6" /></svg>Check dates now</button>
        <a class="btn primary" href="#inventory" id="add-from-today"><svg viewBox="0 0 24 24"><path d="M12 5v14M5 12h14" /></svg>Add stock</a>
      </div>
    </div>

    <div class="kpis">
      <div class="kpi bad"><div class="k">Value at risk</div><div class="v num">${birr(s.value_at_risk)}</div><div class="s">ETB expiring in 3 days</div></div>
      <div class="kpi ${s.act_today ? "bad" : ""}"><div class="k">Sell today</div><div class="v num">${s.act_today}</div><div class="s">last-day batches</div></div>
      <div class="kpi ${s.to_remove ? "bad" : ""}"><div class="k">Remove</div><div class="v num">${s.to_remove}</div><div class="s">past their date</div></div>
      <div class="kpi"><div class="k">On sale</div><div class="v num">${s.deals_live}</div><div class="s">listed for shoppers</div></div>
      <div class="kpi good"><div class="k">Rescued</div><div class="v num">${birr(s.value_rescued)}</div><div class="s">ETB from ${s.units_rescued} units</div></div>
      <div class="kpi good"><div class="k">Rescue rate</div><div class="v num">${s.rescue_rate === null ? "–" : pct(s.rescue_rate)}</div><div class="s">${s.units_wasted} units wasted</div></div>
    </div>

    <div class="grid-2">
      <section class="panel">
        <div class="panel-head"><h2>What needs you</h2><span class="faint">${list.length} open</span></div>
        <div class="panel-body feed">${list.length ? list.map(alertRow).join("") : `<p class="muted">All clear. Nothing needs action.</p>`}</div>
      </section>
      <div style="display:flex;flex-direction:column;gap:16px">
        <section class="panel">
          <div class="panel-head"><h2>Expiring, next 14 days</h2><span class="faint">stock value, ETB</span></div>
          <div class="panel-body"><div class="calendar">${s.timeline.map((t, i) => `
            <div class="day ${i === 0 ? "today" : ""}" title="${shortDate(t.date)}: ${t.units} units, ${birr(t.value)} ETB">
              <span class="val">${t.value ? compact(t.value) : ""}</span>
              <div class="bar d${Math.min(i, 4)}" style="height:${(t.value / max) * 100}%"></div>
              <span class="lbl">${i === 0 ? "Today" : new Date(`${t.date}T00:00:00Z`).toLocaleDateString("en-GB", { weekday: "narrow", timeZone: "UTC" })}</span>
            </div>`).join("")}</div></div>
        </section>
        <section class="panel">
          <div class="panel-head"><h2>At risk by category</h2><span class="faint">next 3 days</span></div>
          <div class="panel-body bars">${s.at_risk_by_category.length ? s.at_risk_by_category.map((c) => `
            <div class="row cat-${c.category}"><span>${esc(c.name)}</span><div class="track"><div class="fill" style="width:${(c.value / catMax) * 100}%"></div></div><span class="amt">${birr(c.value)}</span></div>`).join("") : `<p class="muted">Nothing at risk.</p>`}</div>
        </section>
      </div>
    </div>`;
  $("#scan").onclick = async () => {
    const r = await api.post("/api/alerts/scan");
    toast(r.new_alerts ? `${r.new_alerts} new alert${r.new_alerts > 1 ? "s" : ""}` : "Dates checked. Nothing new.");
    today();
    refreshCount();
  };
  $("#add-from-today").onclick = (e) => {
    e.preventDefault();
    location.hash = "inventory";
    setTimeout(openAdd, 50);
  };
  bindAlertActions(today);
}

const when = (iso) => new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const compact = (v) => (v >= 1000 ? `${(v / 1000).toFixed(v >= 10000 ? 0 : 1)}k` : `${Math.round(v)}`);

function alertRow(a) {
  const action = a.level === "expired"
    ? `<button class="btn small danger" data-waste="${a.batch_id}" data-alert="${a.id}">Log waste</button>`
    : `<button class="btn small" data-sell="${a.batch_id}" data-alert="${a.id}">Sold some</button>`;
  return `<div class="item">${levelBadge(a.level)}<div class="msg">${esc(a.message)}<small>${esc(when(a.created))}</small></div>
    <div class="acts">${action}<button class="btn small" data-ack="${a.id}" title="Mark done">Done</button></div></div>`;
}

function bindAlertActions(reload) {
  $$("[data-ack]").forEach((b) => (b.onclick = async () => {
    await api.post(`/api/alerts/${b.dataset.ack}/ack`);
    reload();
    refreshCount();
  }));
  $$("[data-sell]").forEach((b) => (b.onclick = () => adjust(b.dataset.sell, "sold", reload)));
  $$("[data-waste]").forEach((b) => (b.onclick = () => adjust(b.dataset.waste, "waste", reload)));
}

async function adjust(batchId, kind, reload) {
  const batch = (await api.get("/api/inventory")).find((b) => String(b.id) === String(batchId));
  if (!batch) return toast("That batch is already gone");
  const n = await askNumber(
    kind === "sold" ? `Sold: ${batch.product}` : `Waste: ${batch.product}`,
    kind === "sold"
      ? (batch.on_sale ? `Sold at the deal price, ${birr(batch.price, batch.price % 1 ? 2 : 0)} ETB. Counts as rescued.` : "Sold at full price.")
      : "Thrown away or otherwise lost.",
    batch.quantity,
    kind === "sold" ? "Record sale" : "Log waste",
  );
  if (!n) return;
  try {
    const r = await api.post(`/api/inventory/${batchId}/${kind}`, { quantity: n });
    toast(kind === "sold" ? `${n} sold${batch.on_sale ? " at the deal price, rescued" : ""}. ${r.quantity} left.` : `${n} logged as waste. ${r.quantity} left.`);
    reload();
    refreshCount();
  } catch (err) {
    toast(err.message);
  }
}

// ---------- dialogs ----------
function dialog(inner) {
  const bg = document.createElement("div");
  bg.className = "drawer-bg";
  const box = document.createElement("form");
  box.className = "modal";
  box.innerHTML = inner;
  document.body.append(bg, box);
  const close = () => {
    bg.remove();
    box.remove();
  };
  return { box, bg, close };
}

function askNumber(title, text, max, action) {
  return new Promise((resolve) => {
    const { box, bg, close } = dialog(`<h2>${esc(title)}</h2><p class="muted">${esc(text)}</p>
      <label class="field">How many? <span class="faint">${max} on the shelf</span><input name="n" type="number" min="1" max="${max}" step="1" value="${max}" required /></label>
      <div class="foot"><button type="button" class="btn" data-x>Cancel</button><button class="btn primary">${esc(action)}</button></div>`);
    const done = (v) => {
      close();
      resolve(v);
    };
    bg.onclick = () => done(null);
    box.querySelector("[data-x]").onclick = () => done(null);
    box.onsubmit = (e) => {
      e.preventDefault();
      done(Number(box.n.value));
    };
    box.n.select();
  });
}

function confirmDialog(title, text, action) {
  return new Promise((resolve) => {
    const { box, bg, close } = dialog(`<h2>${esc(title)}</h2><p class="muted">${esc(text)}</p>
      <div class="foot"><button type="button" class="btn" data-x>Cancel</button><button class="btn primary">${esc(action)}</button></div>`);
    const done = (v) => {
      close();
      resolve(v);
    };
    bg.onclick = () => done(false);
    box.querySelector("[data-x]").onclick = () => done(false);
    box.onsubmit = (e) => {
      e.preventDefault();
      done(true);
    };
  });
}

// ---------- Inventory ----------
let invFilter = "";
async function inventory() {
  const all = await api.get("/api/inventory");
  const counts = Object.fromEntries(Object.keys(LEVELS).map((l) => [l, all.filter((b) => b.level === l).length]));
  const rows = invFilter ? all.filter((b) => b.level === invFilter) : all;
  $("#page").innerHTML = `
    <div class="page-head">
      <div><h1>Inventory</h1><p>${all.length} batches, ${all.reduce((n, b) => n + b.quantity, 0)} units on the shelf. Soonest first.</p></div>
      <div class="actions"><button class="btn primary" id="add"><svg viewBox="0 0 24 24"><path d="M12 5v14M5 12h14" /></svg>Add stock</button></div>
    </div>
    <div class="tabs">
      <button class="chip ${invFilter === "" ? "on" : ""}" data-f="">All ${all.length}</button>
      ${["expired", "act", "watch", "ok"].map((l) => `<button class="chip ${invFilter === l ? "on" : ""}" data-f="${l}">${LEVELS[l]} ${counts[l]}</button>`).join("")}
    </div>
    <section class="panel" style="overflow-x:auto">
      <table class="inv">
        <thead><tr><th>Product</th><th class="hide-sm">Category</th><th class="r">Qty</th><th class="r">Price</th><th class="r">Deal price</th><th>Expires</th><th>Status</th><th></th></tr></thead>
        <tbody>${rows.map((b) => `
          <tr class="cat-${b.category}">
            <td class="prod"><b>${esc(b.product)}</b><span>${esc(b.unit)}</span></td>
            <td class="hide-sm"><span class="catdot"></span>${esc(catName(b.category))}</td>
            <td class="r">${b.quantity}</td>
            <td class="r">${birr(b.unit_price)}</td>
            <td class="r">${b.on_sale ? `<span class="disc">${birr(b.price, b.price % 1 ? 2 : 0)}</span> <span class="faint">−${pct(b.discount)}</span>` : `<span class="faint">–</span>`}</td>
            <td>${shortDate(b.expiry)} <span class="faint">· ${expiresText(b.days_left).replace("Expires ", "")}</span></td>
            <td>${levelBadge(b.level)}</td>
            <td><div class="acts">
              ${b.level === "expired" ? "" : `<button class="btn small" data-sell="${b.id}">Sold</button>`}
              <button class="btn small" data-waste="${b.id}">Waste</button>
              <button class="btn small danger" data-del="${b.id}" title="Delete batch" aria-label="Delete">×</button>
            </div></td>
          </tr>`).join("") || `<tr><td colspan="8" class="muted">Nothing in this view.</td></tr>`}</tbody>
      </table>
    </section>`;
  $$("[data-f]").forEach((b) => (b.onclick = () => {
    invFilter = b.dataset.f;
    inventory();
  }));
  $("#add").onclick = openAdd;
  bindAlertActions(inventory);
  $$("[data-del]").forEach((b) => (b.onclick = async () => {
    if (!(await confirmDialog("Delete this batch?", "Use Sold or Waste instead if it left the shelf, so your numbers stay right.", "Delete"))) return;
    await api.del(`/api/inventory/${b.dataset.del}`);
    inventory();
    refreshCount();
  }));
}

function openAdd() {
  const bg = document.createElement("div");
  bg.className = "drawer-bg";
  const d = document.createElement("form");
  d.className = "drawer";
  d.innerHTML = `
    <h2>Add stock</h2>
    <label class="field">Product <input name="product" required maxlength="80" placeholder="Plain yogurt" /></label>
    <div class="row2">
      <label class="field">Category <select name="category">${categories.map((c) => `<option value="${c.id}">${esc(c.name)}</option>`).join("")}</select></label>
      <label class="field">Unit <input name="unit" maxlength="30" placeholder="500 g" /></label>
    </div>
    <div class="row2">
      <label class="field">Price, ETB <input name="unit_price" type="number" min="1" step="0.5" required /></label>
      <label class="field">Quantity <input name="quantity" type="number" min="1" step="1" required /></label>
    </div>
    <label class="field">Expiry date <input name="expiry" type="date" required value="${addDays(isoToday(), 7)}" /></label>
    <div class="preview" id="preview"></div>
    <div class="foot"><button type="button" class="btn" id="cancel">Cancel</button><button class="btn primary">Add batch</button></div>`;
  document.body.append(bg, d);
  const close = () => {
    bg.remove();
    d.remove();
  };
  bg.onclick = close;
  $("#cancel", d).onclick = close;
  const preview = () => {
    const f = new FormData(d);
    const cat = categories.find((c) => c.id === f.get("category"));
    const days = daysBetween(isoToday(), f.get("expiry"));
    const steps = [...cat.schedule].reverse().map(([lim, off]) => `${pct(off)} off at ${lim === 0 ? "the last day" : `${lim} day${lim > 1 ? "s" : ""} left`}`).join(", ");
    const now = cat.schedule.find(([lim]) => days >= 0 && days <= lim);
    $("#preview", d).innerHTML = `<b>${esc(cat.name)} schedule:</b> ${steps}.<br>${days < 0 ? "This date has already passed." : now ? `Goes on sale straight away at <b>${pct(now[1])} off</b>.` : `Goes on sale ${days - cat.schedule[cat.schedule.length - 1][0]} days from now.`}`;
  };
  d.addEventListener("input", preview);
  preview();
  d.onsubmit = async (e) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(d));
    try {
      await api.post("/api/inventory", { ...f, unit_price: Number(f.unit_price), quantity: Number(f.quantity) });
      close();
      toast(`${f.product} added`);
      if (location.hash === "#inventory") inventory();
      else location.hash = "inventory";
    } catch (err) {
      toast(err.message);
    }
  };
  $("[name=product]", d).focus();
}

// ---------- Alerts ----------
async function alerts() {
  const list = await api.get("/api/alerts?include_done=true");
  const open = list.filter((a) => !a.acknowledged);
  const done = list.filter((a) => a.acknowledged);
  $("#page").innerHTML = `
    <div class="page-head"><div><h1>Alerts</h1><p>Created when a batch enters its sale window, reaches its last day, or passes its date. ${me.store.telegram_chat_id ? "Also sent to your Telegram." : `<a href="#settings">Connect Telegram</a> to get them on your phone.`}</p></div></div>
    <section class="panel"><div class="panel-head"><h2>Open</h2><span class="faint">${open.length}</span></div>
      <div class="panel-body feed">${open.map(alertRow).join("") || `<p class="muted">Nothing open.</p>`}</div></section>
    ${done.length ? `<section class="panel" style="margin-top:16px"><div class="panel-head"><h2>Done</h2><span class="faint">${done.length}</span></div>
      <div class="panel-body feed">${done.map((a) => `<div class="item">${levelBadge(a.level)}<div class="msg faint">${esc(a.message)}</div><span></span></div>`).join("")}</div></section>` : ""}`;
  bindAlertActions(alerts);
}

// ---------- Settings ----------
function settings() {
  const s = me.store;
  $("#page").innerHTML = `
    <div class="page-head"><div><h1>Settings</h1><p>${esc(s.name)}, ${esc(s.address)}</p></div></div>
    <form class="settings" id="settings-form">
      <section class="panel"><div class="panel-head"><h2>Shown to shoppers</h2></div><div class="panel-body">
        <label class="field">Phone <input name="phone" value="${esc(s.phone)}" /></label>
        <label class="field">Opening hours <input name="opening_hours" value="${esc(s.opening_hours)}" /></label>
      </div></section>
      <section class="panel"><div class="panel-head"><h2>Telegram alerts</h2></div><div class="panel-body">
        <ol class="steps">
          <li>In Telegram, open the bot your LastBite server uses and press <b>Start</b>. Bots can only message people who started them.</li>
          <li>Get your chat ID: message <b>@userinfobot</b> and it replies with your ID.</li>
          <li>Paste it here. Each alert check then sends you one message listing what needs attention.</li>
        </ol>
        <label class="field">Telegram chat ID <input name="telegram_chat_id" value="${esc(s.telegram_chat_id || "")}" placeholder="e.g. 123456789" /></label>
      </div></section>
      <div><button class="btn primary">Save</button></div>
    </form>`;
  $("#settings-form").onsubmit = async (e) => {
    e.preventDefault();
    me.store = { ...me.store, ...(await api.patch("/api/store", Object.fromEntries(new FormData(e.target)))) };
    toast("Saved");
  };
}

$("#side-foot").textContent = DEMO ? "Demo store" : "";
start();
