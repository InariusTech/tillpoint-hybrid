// Loads the owner app in jsdom with a fake Supabase client and checks every page draws.
// Run: node tests/web_smoke.mjs   (needs jsdom: npm i jsdom)
import { register } from 'node:module';
import { pathToFileURL } from 'node:url';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const { JSDOM } = require(process.env.JSDOM_PATH || 'jsdom');

import { writeFileSync, mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
const stubFile = join(mkdtempSync(join(tmpdir(), 'stub-')), 'supabase.mjs');
process.env.STUB_URL = pathToFileURL(stubFile).href;
register('data:text/javascript,' + encodeURIComponent(`
export async function resolve(s, c, n) {
  if (s.startsWith('https://cdn.jsdelivr.net')) return { url: process.env.STUB_URL, shortCircuit: true };
  return n(s, c);
}`), import.meta.url);

const fixtures = {
  shop_members: [{ role: 'owner', shops: { id: 's1', name: 'Test <b>Shop</b>', timezone: 'Africa/Lagos' } }],
  items: [{ local_id: 1, barcode: '615', name: 'Peak Milk', quantity: 3, reorder_level: 5, cost_price: 1180, selling_price: 1400, expiry_date: null },
          { local_id: 2, barcode: null, name: '<img src=x onerror=alert(1)>', quantity: 50, reorder_level: 5, cost_price: 100, selling_price: 200, expiry_date: '2026-12-30' }],
  commands: [], cashiers: [{ local_id: 1, username: 'tola', is_active: true, is_archived: false, last_login: null }, { local_id: 2, username: 'bisi', is_active: false, is_archived: false, last_login: null }],
  cash_ups: [{ cashier_local_id: 1, expected: 1000, counted: 500, difference: -500, closed_at: new Date().toISOString() }],
  activity: [{ username: 'admin', action: 'Login', details: 'ok', at: new Date().toISOString() }],
  sync_state: { last_seen: new Date().toISOString(), agent_version: '0.1.0' },
};
const dash = { sales: 2800, profit: 440, count: 1, hourly: [{ hour: 12, total: 2800 }], payments: [{ method: 'cash', amount: 2000 }, { method: 'pos', amount: 800 }],
  top_items: [{ name: 'Peak Milk', sold: 2, sales: 2800, profit: 440 }], cashiers: [{ name: 'tola', count: 1, total: 2800 }], low_stock: 1, expiring: 1, voids: 0, last_seen: new Date().toISOString() };
const report = { daily: [{ day: '2026-12-27', sales: 2800, cost: 2360, profit: 440 }], by_item: [{ name: 'Peak Milk', sold: 2, sales: 2800, cost: 2360, profit: 440 }], by_cashier: [{ name: 'tola', count: 1, sales: 2800 }], payments: [{ method: 'cash', amount: 2000 }] };

globalThis.__stub = `
const F = ${JSON.stringify(fixtures)}; const D = ${JSON.stringify(dash)}; const R = ${JSON.stringify(report)};
const q = (t) => { const b = { select: () => b, eq: () => b, in: () => b, gte: () => b, order: () => b, limit: () => b,
  insert: () => b, update: () => b, single: async () => ({ data: { id: 'c1', status: 'pending' } }),
  maybeSingle: async () => ({ data: F[t] }), then: (ok) => ok({ data: F[t] || [] }) }; return b; };
export const createClient = () => ({ auth: { getSession: async () => ({ data: { session: {} } }), onAuthStateChange: () => {}, signOut: async () => {} },
  from: q, rpc: async (n) => ({ data: n === 'dashboard' ? D : R }) });`;

writeFileSync(stubFile, globalThis.__stub);
const dom = new JSDOM(`<!doctype html><body><div id="app"></div><div id="toast" hidden></div><dialog id="dlg"></dialog></body>`, { url: 'http://localhost/', pretendToBeVisual: true });
for (const k of ['window', 'document', 'location', 'addEventListener', 'Blob', 'URL', 'FormData']) {
  Object.defineProperty(globalThis, k, { value: k === 'window' ? dom.window : k === 'addEventListener' ? dom.window.addEventListener.bind(dom.window) : dom.window[k] ?? globalThis[k], configurable: true, writable: true });
}
Object.defineProperty(globalThis, 'localStorage', { value: dom.window.localStorage, configurable: true });
dom.window.HTMLDialogElement.prototype.showModal = function () { this.open = true; };
dom.window.HTMLDialogElement.prototype.close = function () { this.open = false; };
let failed = 0;
const check = (name, ok) => { console.log(ok ? 'ok  ' : 'FAIL', name); if (!ok) failed = 1; };
const wait = (ms = 60) => new Promise((r) => setTimeout(r, ms));
globalThis.Intl = Intl;

await import(pathToFileURL(new URL('../web/app.js', import.meta.url).pathname).href + '?' + Date.now());
await wait(200);
const view = () => dom.window.document.querySelector('#view')?.innerHTML || '';
const go = async (h) => { dom.window.location.hash = h; await wait(200); };

check('dashboard shows sales', view().includes('₦2,800') && view().includes('Sales by hour'));
check('shop name is escaped', !dom.window.document.body.innerHTML.includes('<b>Shop</b>'));
await go('#/sales'); check('sales page', view().includes('Profit and loss') && view().includes('Cost of goods'));
await go('#/stock'); check('stock page escapes item names', view().includes('Peak Milk') && !view().includes('<img src=x'));
dom.window.document.querySelector('[data-act=price]').click(); await wait();
check('price dialog opens', dom.window.document.querySelector('#dlg').innerHTML.includes('Change price'));
await go('#/cashiers'); check('cashiers page has till difference', view().includes('-₦500')); dom.window.document.querySelector('[data-v=suspended]').click(); await wait(200); check('suspended tab has approve', view().includes('Approve'));
check('add cashier button is there', view().includes('Add cashier'));
dom.window.document.querySelector('[data-v=active]').click(); await wait(200); check('active tab has suspend', view().includes('Suspend'));
await go('#/activity'); check('activity page', view().includes('Login'));
await go('#/settings'); check('settings page', view().includes('Connect the shop computer'));
process.exit(failed);
