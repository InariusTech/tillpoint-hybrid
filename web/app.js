import { createClient } from 'https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2/+esm';
import { CONFIG } from './config.js';
import { esc, money, shortMoney, rangeFor, toCsv, hourlyChart, dailyChart, METHOD_NAMES } from './lib.js';

const sb = createClient(CONFIG.SUPABASE_URL, CONFIG.SUPABASE_ANON_KEY);
const $ = (s) => document.querySelector(s);
const app = $('#app');

const S = {
  shop: null, tz: 'Africa/Lagos', route: 'home', range: 'today', custom: { from: '', to: '' },
  tab: 'pnl', stockFilter: 'all', stockQuery: '', cashFilter: 'active', report: null, items: null,
};

const ICONS = {
  home: '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
  sales: '<path d="M3 17l5-5 4 4 8-9"/><path d="M15 7h5v5"/>',
  stock: '<path d="M3 7.5L12 3l9 4.5v9L12 21l-9-4.5z"/><path d="M3 7.5L12 12l9-4.5M12 12v9"/>',
  cashiers: '<rect x="4" y="3" width="16" height="18" rx="2.5"/><circle cx="12" cy="10" r="2.5"/><path d="M8 17c.6-2 2-3 4-3s3.4 1 4 3"/>',
  activity: '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
  settings: '<path d="M4 7h10M18 7h2M4 17h2M10 17h10"/><circle cx="16" cy="7" r="2"/><circle cx="8" cy="17" r="2"/>',
};
const NAV = [['home', 'Dashboard'], ['sales', 'Sales'], ['stock', 'Inventory'], ['cashiers', 'Cashiers'], ['activity', 'Activity'], ['settings', 'Settings']];
const TABS = ['home', 'sales', 'stock', 'cashiers', 'settings'];
const icon = (n) => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${ICONS[n]}</svg>`;
const LOGO = '<svg width="36" height="36" viewBox="0 0 36 36" aria-hidden="true"><rect width="36" height="36" rx="10" fill="#0E7C66"/><path d="M10 18.5l5.5 5.5L26 12.5" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg>';

function toast(msg) {
  const t = $('#toast');
  t.textContent = msg; t.hidden = false;
  clearTimeout(toast.t); toast.t = setTimeout(() => { t.hidden = true; }, 4500);
}

function setTheme(v) {
  if (v) { document.documentElement.dataset.theme = v; try { localStorage.setItem('theme', v); } catch {} }
}
try { setTheme(localStorage.getItem('theme')); } catch {}

// ---------- start ----------
async function start() {
  const { data } = await sb.auth.getSession();
  if (!data.session) return loginView();
  const { data: mem, error } = await sb.from('shop_members').select('role, shops(id, name, timezone)');
  if (error) return loginView('Could not load your shop. Try again.');
  const owner = (mem || []).find((m) => m.role === 'owner');
  if (!owner) {
    if ((mem || []).length) return plain('This login is for the shop computer only', 'Sign in with the owner account to see the dashboard.', true);
    return setupView();
  }
  S.shop = owner.shops; S.tz = owner.shops.timezone || 'Africa/Lagos';
  route();
}

function plain(title, text, signout) {
  app.innerHTML = `<div class="center"><div class="brand">${LOGO}<b>TillPoint</b></div><h1>${esc(title)}</h1><p>${esc(text)}</p>${signout ? '<button class="btn" data-act="logout">Sign out</button>' : ''}</div>`;
}

function loginView(msg = '') {
  app.innerHTML = `<form class="center" id="login"><div class="brand">${LOGO}<b>TillPoint</b></div><h1>Owner sign in</h1>
  <label>Email<input type="email" name="email" autocomplete="username" required></label>
  <label>Password<input type="password" name="password" autocomplete="current-password" required></label>
  <div class="err" role="alert">${esc(msg)}</div><button class="btn p" type="submit">Sign in</button></form>`;
  $('#login').onsubmit = async (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    const { error } = await sb.auth.signInWithPassword({ email: f.get('email'), password: f.get('password') });
    if (error) return loginView('Wrong email or password.');
    start();
  };
}

function setupView(msg = '') {
  app.innerHTML = `<form class="center" id="setup"><div class="brand">${LOGO}<b>TillPoint</b></div><h1>Set up your shop</h1>
  <p class="sub">You will connect the shop computer in the next step.</p>
  <label>Shop name<input type="text" name="name" required maxlength="80"></label>
  <div class="err" role="alert">${esc(msg)}</div><button class="btn p" type="submit">Create shop</button>
  <button class="btn" type="button" data-act="logout">Sign out</button></form>`;
  $('#setup').onsubmit = async (e) => {
    e.preventDefault();
    const { error } = await sb.rpc('create_shop', { p_name: new FormData(e.target).get('name').trim() });
    if (error) return setupView('Could not create the shop.');
    start();
  };
}

// ---------- shell ----------
function shell(html) {
  const link = ([k, label], cls) => `<a href="#/${k === 'home' ? '' : k}" ${S.route === k ? 'aria-current="page"' : ''}>${icon(k)}${cls ? `<span>${label}</span>` : label}</a>`;
  app.innerHTML = `<div class="shell">
  <aside class="side"><div class="brand">${LOGO}<div><b>TillPoint</b><small>${esc(S.shop.name)}</small></div></div>
  <nav class="nav" aria-label="Main">${NAV.map((n) => link(n)).join('')}</nav>
  <div class="side-foot"><button class="btn" data-act="theme">Switch light or dark</button><button class="btn" data-act="logout">Sign out</button></div></aside>
  <main id="view" tabindex="-1">${html}</main>
  <nav class="tabbar" aria-label="Main">${NAV.filter((n) => TABS.includes(n[0])).map((n) => link(n, true)).join('')}</nav></div>`;
}

function route() {
  const r = (location.hash.replace(/^#\/?/, '') || 'home').split('?')[0];
  S.route = NAV.some((n) => n[0] === r) ? r : 'home';
  shell('<div class="empty">Loading</div>');
  const views = { home: homeView, sales: salesView, stock: stockView, cashiers: cashiersView, activity: activityView, settings: settingsView };
  views[S.route]().catch((e) => { console.error(e); $('#view').innerHTML = '<div class="empty">Something went wrong. Check your connection and try again.</div>'; });
}
addEventListener('hashchange', () => { if (S.shop) route(); });

const chipsHtml = () => {
  const items = [['today', 'Today'], ['yesterday', 'Yesterday'], ['7d', '7 days'], ['30d', '30 days'], ['custom', 'Custom']];
  return `<div class="chips" role="group" aria-label="Date range">${items.map(([k, l]) => `<button class="chip" data-act="range" data-v="${k}" aria-pressed="${S.range === k}">${l}</button>`).join('')}</div>
  ${S.range === 'custom' ? `<div class="row"><label>From<input type="date" id="cf" value="${esc(S.custom.from)}"></label><label>To<input type="date" id="ct" value="${esc(S.custom.to)}"></label><button class="btn p" data-act="custom">Show</button></div>` : ''}`;
};
const currentRange = () => rangeFor(S.range, S.tz, new Date(), S.custom);

function onlinePill(lastSeen) {
  if (!lastSeen) return '<span class="pill off"><span class="dot"></span>Shop has not synced yet</span>';
  const mins = Math.round((Date.now() - new Date(lastSeen)) / 60000);
  if (mins <= 3) return `<span class="pill"><span class="dot"></span>Shop online, synced ${mins < 1 ? 'just now' : mins + ' min ago'}</span>`;
  const when = mins < 120 ? mins + ' min' : mins < 2880 ? Math.round(mins / 60) + ' hours' : Math.round(mins / 1440) + ' days';
  return `<span class="pill off"><span class="dot"></span>Shop offline, last seen ${when} ago</span>`;
}

const delta = (now, before, word) => {
  if (!before) return '<span class="flat">No sales in the period before</span>';
  const p = ((now - before) / before) * 100;
  return `<span class="${p >= 0 ? 'up' : 'down'}">${p >= 0 ? 'Up' : 'Down'} ${Math.abs(p).toFixed(1)}% from ${word}</span>`;
};

// ---------- dashboard ----------
async function homeView() {
  const { from, to } = currentRange();
  const span = new Date(to) - new Date(from);
  const prevFrom = new Date(new Date(from) - span).toISOString();
  const [cur, prev] = await Promise.all([
    sb.rpc('dashboard', { p_shop: S.shop.id, p_from: from, p_to: to }),
    sb.rpc('dashboard', { p_shop: S.shop.id, p_from: prevFrom, p_to: from }),
  ]);
  if (cur.error) throw cur.error;
  const d = cur.data, p = prev.data || {};
  const word = S.range === 'today' ? 'yesterday' : 'the period before';
  const pay = d.payments || [];
  const total = pay.reduce((a, x) => a + Number(x.amount), 0) || 1;
  const shade = ['#0E5A4B', '#3AA58E', '#B8DDD3', '#8A9AA6'];
  const order = ['cash', 'pos', 'transfer', 'unspecified'];
  pay.sort((a, b) => order.indexOf(a.method) - order.indexOf(b.method));
  const avg = d.count ? Number(d.sales) / d.count : 0;
  const alerts = [
    d.low_stock > 0 && `<a class="alert" href="#/stock"><b>${d.low_stock}</b><span>Items low on stock<small>Open the reorder list</small></span></a>`,
    d.expiring > 0 && `<a class="alert" href="#/stock"><b>${d.expiring}</b><span>Items expire within 30 days<small>See the expiry list</small></span></a>`,
    d.voids > 0 && `<a class="alert bad" href="#/activity"><b>${d.voids}</b><span>Voided sales<small>Review in Activity</small></span></a>`,
  ].filter(Boolean).join('') || '<div class="empty">Nothing needs your attention.</div>';
  $('#view').innerHTML = `
  <div class="head"><div><div class="sub">${esc(S.shop.name)}</div><h1>${S.range === 'today' ? 'Today at a glance' : 'Overview'}</h1></div>${onlinePill(d.last_seen)}</div>
  ${chipsHtml()}
  <section class="grid" aria-label="Key numbers">
    <div class="card kpi"><span class="l">Sales</span><span class="v">${money(d.sales)}</span>${delta(d.sales, p.sales, word)}</div>
    <div class="card kpi"><span class="l">Profit</span><span class="v">${money(d.profit)}</span>${delta(d.profit, p.profit, word)}</div>
    <div class="card kpi"><span class="l">Sales made</span><span class="v">${d.count}</span><span class="flat">Average basket ${money(avg)}</span></div>
  </section>
  <section class="cols"><div class="card wide"><h2>Sales by hour</h2><div class="chart">${hourlyChart(d.hourly || []).replace('<svg', '<svg class="chart"')}</div></div>
    <div class="card"><h2>How customers paid</h2>${pay.length ? `<div class="split" role="img" aria-label="Payment split">${pay.map((x) => `<i style="flex:${Number(x.amount)};background:${shade[Math.max(0, order.indexOf(x.method))]}"></i>`).join('')}</div>
    <div class="legend">${pay.map((x) => `<div><span class="sw" style="background:${shade[Math.max(0, order.indexOf(x.method))]}"></span><span>${esc(METHOD_NAMES[x.method] || x.method)}</span><b>${money(x.amount)}</b><span class="sub">${Math.round((Number(x.amount) / total) * 100)}%</span></div>`).join('')}</div>` : '<div class="empty">No payments yet.</div>'}</div></section>
  <section class="cols"><div class="card"><h2>Needs your attention</h2>${alerts}</div>
    <div class="card wide"><h2>Top items</h2>${table(['Item', 'Sold', 'Sales', 'Profit'], (d.top_items || []).map((r) => [esc(r.name), r.sold, money(r.sales), `<span class="up">${money(r.profit)}</span>`]), [1, 2, 3])}</div>
    <div class="card"><h2>Cashiers</h2>${(d.cashiers || []).length ? (d.cashiers).map((c) => `<div class="row" style="justify-content:space-between;min-height:44px"><b>${esc(c.name)}</b><span class="sub">${c.count} sales, ${money(c.total)}</span></div>`).join('') : '<div class="empty">No sales yet.</div>'}</div></section>`;
}

function table(heads, rows, numCols = []) {
  if (!rows.length) return '<div class="empty">Nothing to show yet.</div>';
  return `<div class="tablewrap"><table><thead><tr>${heads.map((h, i) => `<th scope="col" class="${numCols.includes(i) ? 'n' : ''}">${esc(h)}</th>`).join('')}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c, i) => (i === 0 ? `<th scope="row">${c}</th>` : `<td class="${numCols.includes(i) ? 'n' : ''}">${c}</td>`)).join('')}</tr>`).join('')}</tbody></table></div>`;
}

// ---------- sales ----------
async function salesView() {
  const { from, to } = currentRange();
  const { data: r, error } = await sb.rpc('sales_report', { p_shop: S.shop.id, p_from: from, p_to: to });
  if (error) throw error;
  S.report = r;
  const sum = (k) => r.daily.reduce((a, x) => a + Number(x[k]), 0);
  const sales = sum('sales'), cost = sum('cost'), profit = sales - cost;
  const tabs = [['pnl', 'Profit and loss'], ['item', 'By item'], ['cashier', 'By cashier'], ['pay', 'Payments']];
  let body = '';
  if (S.tab === 'pnl') body = `<div class="card"><div class="row" style="justify-content:space-between"><h2>Sales and profit by day</h2><span class="sub"><span class="sw" style="background:var(--lo);display:inline-block"></span> Sales &nbsp; <span class="sw" style="background:var(--hi);display:inline-block"></span> Profit</span></div>${dailyChart(r.daily).replace('<svg', '<svg class="chart"') || '<div class="empty">No sales in this period.</div>'}</div>
    <div class="card"><h2>Day by day</h2>${table(['Day', 'Sales', 'Cost', 'Profit'], r.daily.map((x) => [esc(x.day), money(x.sales), money(x.cost), `<span class="up">${money(x.profit)}</span>`]), [1, 2, 3])}</div>`;
  if (S.tab === 'item') body = `<div class="card">${table(['Item', 'Sold', 'Sales', 'Cost', 'Profit'], r.by_item.map((x) => [esc(x.name), x.sold, money(x.sales), money(x.cost), `<span class="up">${money(x.profit)}</span>`]), [1, 2, 3, 4])}</div>`;
  if (S.tab === 'cashier') body = `<div class="card">${table(['Cashier', 'Sales made', 'Sales'], r.by_cashier.map((x) => [esc(x.name), x.count, money(x.sales)]), [1, 2])}</div>`;
  if (S.tab === 'pay') body = `<div class="card">${table(['Method', 'Amount'], r.payments.map((x) => [esc(METHOD_NAMES[x.method] || x.method), money(x.amount)]), [1])}</div>`;
  $('#view').innerHTML = `<div class="head"><div><div class="sub">All reports in one place</div><h1>Sales</h1></div><button class="btn" data-act="csv">Download CSV</button></div>${chipsHtml()}
  <section class="grid"><div class="card kpi"><span class="l">Sales</span><span class="v">${money(sales)}</span></div><div class="card kpi"><span class="l">Cost of goods</span><span class="v">${money(cost)}</span><span class="flat">Price paid when each item was bought</span></div>
  <div class="card kpi"><span class="l">Profit</span><span class="v">${money(profit)}</span></div><div class="card kpi"><span class="l">Margin</span><span class="v">${sales ? ((profit / sales) * 100).toFixed(1) : '0.0'}%</span></div></section>
  <div class="tabs" role="tablist">${tabs.map(([k, l]) => `<button role="tab" data-act="tab" data-v="${k}" aria-selected="${S.tab === k}">${l}</button>`).join('')}</div>${body}`;
}

// ---------- stock ----------
async function stockView() {
  const [it, cm] = await Promise.all([
    sb.from('items').select('local_id,barcode,name,quantity,reorder_level,cost_price,selling_price,expiry_date').eq('shop_id', S.shop.id).order('name').limit(3000),
    sb.from('commands').select('id,kind,payload,status,result,created_at').eq('shop_id', S.shop.id).eq('kind', 'set_price').order('created_at', { ascending: false }).limit(5),
  ]);
  if (it.error) throw it.error;
  S.items = it.data;
  const soon = Date.now() + 30 * 864e5;
  S.stockCounts = {
    low: S.items.filter((i) => i.quantity <= i.reorder_level).length,
    exp: S.items.filter((i) => i.expiry_date && new Date(i.expiry_date) <= soon).length,
    nobar: S.items.filter((i) => !i.barcode).length,
  };
  $('#view').innerHTML = `<div class="head"><div><div class="sub">Prices change at the shop within a minute</div><h1>Inventory</h1></div></div>
  <section class="grid"><div class="card kpi"><span class="l">Items</span><span class="v">${S.items.length}</span></div>
  <div class="card kpi"><span class="l">Stock value at cost</span><span class="v">${money(S.items.reduce((a, i) => a + i.quantity * Number(i.cost_price), 0))}</span></div>
  <div class="card kpi"><span class="l">Low stock</span><span class="v">${S.stockCounts.low}</span></div><div class="card kpi"><span class="l">Expiring in 30 days</span><span class="v">${S.stockCounts.exp}</span></div></section>
  <div class="row"><label style="flex:1 1 260px"><span class="sub">Search items</span><input type="search" id="q" placeholder="Type a name or barcode" value="${esc(S.stockQuery)}"></label></div>
  <div class="chips" role="group" aria-label="Filter">${[['all', 'All ' + S.items.length], ['low', 'Low stock ' + S.stockCounts.low], ['exp', 'Expiring ' + S.stockCounts.exp], ['nobar', 'No barcode ' + S.stockCounts.nobar]].map(([k, l]) => `<button class="chip" data-act="sfilter" data-v="${k}" aria-pressed="${S.stockFilter === k}">${l}</button>`).join('')}</div>
  <div class="card" id="stocklist"></div>
  ${cm.data && cm.data.length ? `<div class="card"><h2>Recent price requests</h2>${cm.data.map((c) => `<div class="row" style="justify-content:space-between;min-height:44px"><span>${esc(c.payload.item_name || 'Item')} to ${money(c.payload.new_price)}</span>${cmdTag(c)}</div>`).join('')}</div>` : ''}`;
  $('#q').oninput = (e) => { S.stockQuery = e.target.value; drawStock(); };
  drawStock();
}
const cmdTag = (c) => (c.status === 'done' ? '<span class="tag">Done</span>' : c.status === 'failed' ? `<span class="tag bad">Failed: ${esc(c.result || '')}</span>` : '<span class="tag warn">Waiting for shop</span>');

function drawStock() {
  const q = S.stockQuery.trim().toLowerCase(), soon = Date.now() + 30 * 864e5;
  let list = S.items.filter((i) => (S.stockFilter === 'low' ? i.quantity <= i.reorder_level : S.stockFilter === 'exp' ? i.expiry_date && new Date(i.expiry_date) <= soon : S.stockFilter === 'nobar' ? !i.barcode : true));
  if (q) list = list.filter((i) => i.name.toLowerCase().includes(q) || (i.barcode || '').includes(q));
  const shown = list.slice(0, 100);
  const status = (i) => (i.quantity <= i.reorder_level ? '<span class="tag warn">Low stock</span>' : i.expiry_date && new Date(i.expiry_date) <= soon ? `<span class="tag warn">Expires ${esc(i.expiry_date)}</span>` : !i.barcode ? '<span class="tag bad">Add barcode</span>' : '<span class="tag">In stock</span>');
  $('#stocklist').innerHTML = table(['Item', 'In stock', 'Cost', 'Price', 'Status', ''], shown.map((i) => [`${esc(i.name)}<div class="sub">${esc(i.barcode || 'No barcode yet')}</div>`, i.quantity, money(i.cost_price), money(i.selling_price), status(i), `<button class="btn" data-act="price" data-id="${i.local_id}">Change price</button>`]), [1, 2, 3])
    + (list.length > shown.length ? `<div class="sub">Showing the first ${shown.length} of ${list.length}. Search to narrow the list.</div>` : '');
}

function priceDialog(id) {
  const it = S.items.find((i) => i.local_id === Number(id));
  if (!it) return;
  const dlg = $('#dlg');
  dlg.innerHTML = `<form method="dialog" id="pf"><h2>Change price</h2><div>${esc(it.name)}<div class="sub">Now ${money(it.selling_price)}, cost ${money(it.cost_price)}</div></div>
  <label>New selling price<input type="number" name="price" min="1" step="0.01" inputmode="decimal" required value="${Number(it.selling_price)}"></label><div class="err" role="alert"></div>
  <div class="row"><button class="btn p" value="ok">Send to shop</button><button class="btn" value="cancel" formnovalidate>Cancel</button></div></form>`;
  dlg.showModal();
  $('#pf').onsubmit = async (e) => {
    if (e.submitter && e.submitter.value === 'cancel') return;
    e.preventDefault();
    const price = Number(new FormData(e.target).get('price'));
    if (!(price > 0)) return;
    if (price < Number(it.cost_price) && !confirm('This price is below the cost price. Send it anyway?')) return;
    const { data, error } = await sb.from('commands').insert({ shop_id: S.shop.id, kind: 'set_price', payload: { item_local_id: it.local_id, new_price: price, item_name: it.name } }).select('id').single();
    dlg.close();
    if (error) return toast('Could not send. Try again.');
    toast('Sent. The shop will apply it shortly.');
    watchCommand(data.id);
  };
}

async function watchCommand(id) {
  for (let i = 0; i < 30; i++) {
    await new Promise((r) => setTimeout(r, 4000));
    const { data } = await sb.from('commands').select('status,result').eq('id', id).single();
    if (data && data.status !== 'pending') {
      toast(data.status === 'done' ? 'Done: ' + data.result : 'The shop could not do it: ' + data.result);
      if (['stock', 'cashiers'].includes(S.route)) route();
      return;
    }
  }
  toast('The shop is offline. It will apply the change when it is back.');
}

// ---------- cashiers ----------
async function cashiersView() {
  const since = new Date(Date.now() - 14 * 864e5).toISOString();
  const [c, cu, cm] = await Promise.all([
    sb.from('cashiers').select('local_id,username,is_active,is_archived,last_login').eq('shop_id', S.shop.id).order('username'),
    sb.from('cash_ups').select('cashier_local_id,expected,counted,difference,closed_at').eq('shop_id', S.shop.id).gte('closed_at', since).order('closed_at', { ascending: false }).limit(30),
    sb.from('commands').select('payload,status').eq('shop_id', S.shop.id).in('kind', ['approve_cashier', 'suspend_cashier']).eq('status', 'pending'),
  ]);
  if (c.error) throw c.error;
  const pending = new Set((cm.data || []).map((x) => x.payload.cashier_local_id));
  const grp = { active: c.data.filter((x) => x.is_active && !x.is_archived), suspended: c.data.filter((x) => !x.is_active && !x.is_archived), archived: c.data.filter((x) => x.is_archived) };
  const name = new Map(c.data.map((x) => [x.local_id, x.username]));
  const list = grp[S.cashFilter];
  $('#view').innerHTML = `<div class="head"><div><div class="sub">Cashiers sign in at the shop till only</div><h1>Cashiers</h1></div><button class="btn p" data-act="add-cashier">Add cashier</button></div>
  <div class="chips" role="group" aria-label="Filter">${[['active', 'Active'], ['suspended', 'Suspended'], ['archived', 'Archived']].map(([k, l]) => `<button class="chip" data-act="cfilter" data-v="${k}" aria-pressed="${S.cashFilter === k}">${l} ${grp[k].length}</button>`).join('')}</div>
  <div class="card">${table(['Cashier', 'Last sign in', 'Status', ''], list.map((x) => [esc(x.username), x.last_login ? new Date(x.last_login).toLocaleString('en-GB', { timeZone: S.tz, dateStyle: 'medium', timeStyle: 'short' }) : 'Never', x.is_archived ? '<span class="tag mute">Archived</span>' : x.is_active ? '<span class="tag">Active</span>' : '<span class="tag warn">Suspended</span>',
    x.is_active && !x.is_archived ? (pending.has(x.local_id) ? '<span class="tag warn">Waiting for shop</span>' : `<button class="btn" data-act="suspend" data-id="${x.local_id}" data-name="${esc(x.username)}">Suspend</button>`) : !x.is_active && !x.is_archived ? (pending.has(x.local_id) ? '<span class="tag warn">Waiting for shop</span>' : `<button class="btn p" data-act="approve" data-id="${x.local_id}" data-name="${esc(x.username)}">Approve</button>`) : '']))}</div>
  <div class="card"><h2>Till differences, last 14 days</h2>${table(['Cashier', 'Expected', 'Counted', 'Difference', 'When'], (cu.data || []).map((x) => [esc(name.get(x.cashier_local_id) || 'Unknown'), money(x.expected), money(x.counted), `<span class="${Number(x.difference) < 0 ? 'down' : 'flat'}">${money(x.difference)}</span>`, new Date(x.closed_at).toLocaleDateString('en-GB', { timeZone: S.tz, day: 'numeric', month: 'short' })]), [1, 2, 3])}</div>`;
}

function cashierDialog() {
  const d = $('#dlg');
  d.innerHTML = `<form method="dialog" id="cf2"><h2>Add cashier</h2><p class="sub">Enter a name. The cashier picks their own password at the till on first sign in.</p>
    <label>Name<input type="text" name="name" required minlength="3" maxlength="30" pattern="[A-Za-z][A-Za-z0-9_.]{2,29}" autocomplete="off"></label>
    <div class="row"><button class="btn" value="cancel" type="button" id="cc">Cancel</button><button class="btn p" type="submit">Add</button></div></form>`;
  d.showModal();
  $('#cc').onclick = () => d.close();
  $('#cf2').onsubmit = async (e) => {
    e.preventDefault();
    const name = new FormData(e.target).get('name').trim();
    const { data, error } = await sb.from('commands').insert({ shop_id: S.shop.id, kind: 'create_cashier', payload: { username: name } }).select('id').single();
    d.close();
    if (error) return toast('Could not send. Try again.');
    toast('Sent. ' + name + ' will appear when the shop picks it up.');
    watchCommand(data.id);
  };
}

// ---------- activity ----------
async function activityView() {
  const { data, error } = await sb.from('activity').select('username,action,details,at').eq('shop_id', S.shop.id).order('at', { ascending: false }).limit(100);
  if (error) throw error;
  $('#view').innerHTML = `<div class="head"><div><div class="sub">Latest 100 actions</div><h1>Activity</h1></div></div><div class="card">${table(['When', 'Who', 'What', 'Details'], data.map((x) => [new Date(x.at).toLocaleString('en-GB', { timeZone: S.tz, dateStyle: 'medium', timeStyle: 'short' }), esc(x.username), esc(x.action), esc(x.details || '')]))}</div>`;
}

// ---------- settings ----------
async function settingsView() {
  const { data } = await sb.from('sync_state').select('last_seen,agent_version').eq('shop_id', S.shop.id).maybeSingle();
  $('#view').innerHTML = `<div class="head"><div><div class="sub">${esc(S.shop.name)}</div><h1>Settings</h1></div>${onlinePill(data && data.last_seen)}</div>
  <form class="card" id="rn"><h2>Shop name</h2><label>Name<input type="text" name="name" value="${esc(S.shop.name)}" required maxlength="80"></label><div><button class="btn p" type="submit">Save</button></div></form>
  <div class="card"><h2>Appearance</h2><div class="row"><button class="btn" data-act="set-theme" data-v="light">Light</button><button class="btn" data-act="set-theme" data-v="dark">Dark</button></div></div>
  <div class="card"><h2>Connect the shop computer</h2><p class="sub">Put this shop ID in agent_config.py on the shop server:</p><input type="text" readonly value="${esc(S.shop.id)}" aria-label="Shop ID" onfocus="this.select()"><p class="sub">${data ? 'Agent version ' + esc(data.agent_version || '') : 'The shop has not connected yet.'}</p></div>
  <div><button class="btn" data-act="logout">Sign out</button></div>`;
  $('#rn').onsubmit = async (e) => {
    e.preventDefault();
    const name = new FormData(e.target).get('name').trim();
    const { error } = await sb.from('shops').update({ name }).eq('id', S.shop.id);
    if (error) return toast('Could not save.');
    S.shop.name = name; toast('Saved.'); route();
  };
}

// ---------- clicks ----------
document.addEventListener('click', async (e) => {
  const b = e.target.closest('[data-act]');
  if (!b) return;
  const a = b.dataset.act, v = b.dataset.v;
  if (a === 'logout') { await sb.auth.signOut(); S.shop = null; return loginView(); }
  if (a === 'theme') return setTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark');
  if (a === 'set-theme') return setTheme(v);
  if (a === 'range') { S.range = v; return route(); }
  if (a === 'custom') { S.custom = { from: $('#cf').value, to: $('#ct').value }; return S.custom.from && S.custom.to ? route() : toast('Pick both dates.'); }
  if (a === 'tab') { S.tab = v; return route(); }
  if (a === 'sfilter') { S.stockFilter = v; return route(); }
  if (a === 'cfilter') { S.cashFilter = v; return route(); }
  if (a === 'price') return priceDialog(b.dataset.id);
  if (a === 'approve') {
    b.disabled = true;
    const { data, error } = await sb.from('commands').insert({ shop_id: S.shop.id, kind: 'approve_cashier', payload: { cashier_local_id: Number(b.dataset.id), username: b.dataset.name } }).select('id').single();
    if (error) { b.disabled = false; return toast('Could not send. Try again.'); }
    toast('Sent. The shop will approve ' + b.dataset.name + ' shortly.');
    watchCommand(data.id); return route();
  }
  if (a === 'add-cashier') return cashierDialog();
  if (a === 'suspend') {
    if (!confirm('Suspend ' + b.dataset.name + '? They cannot sell until you approve them again.')) return;
    b.disabled = true;
    const { data, error } = await sb.from('commands').insert({ shop_id: S.shop.id, kind: 'suspend_cashier', payload: { cashier_local_id: Number(b.dataset.id), username: b.dataset.name } }).select('id').single();
    if (error) { b.disabled = false; return toast('Could not send. Try again.'); }
    toast('Sent. The shop will suspend ' + b.dataset.name + ' shortly.');
    watchCommand(data.id); return route();
  }
  if (a === 'csv' && S.report) {
    const r = S.report;
    const csv = toCsv(['Item', 'Sold', 'Sales', 'Cost', 'Profit'], r.by_item.map((x) => [x.name, x.sold, x.sales, x.cost, x.profit]));
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }));
    const link = Object.assign(document.createElement('a'), { href: url, download: 'tillpoint-sales.csv' });
    link.click(); URL.revokeObjectURL(url);
  }
});

sb.auth.onAuthStateChange((ev) => { if (ev === 'SIGNED_OUT') { S.shop = null; loginView(); } });
start();
