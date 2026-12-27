// Pure helpers. No browser or network code here, so they are easy to test.

export function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

export function money(n) {
  const v = Math.round(Number(n) || 0);
  return (v < 0 ? '-' : '') + '₦' + Math.abs(v).toLocaleString('en-NG');
}

export function shortMoney(n) {
  const v = Number(n) || 0;
  if (v >= 1e6) return '₦' + (v / 1e6).toFixed(1).replace(/\.0$/, '') + 'm';
  if (v >= 1e3) return '₦' + Math.round(v / 1e3) + 'k';
  return '₦' + Math.round(v);
}

// The instant when a calendar day starts in the shop's time zone.
export function zonedStartOfDay(tz, y, m, d) {
  const guess = Date.UTC(y, m, d);
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone: tz, hourCycle: 'h23', year: 'numeric', month: 'numeric', day: 'numeric',
    hour: 'numeric', minute: 'numeric', second: 'numeric',
  }).formatToParts(new Date(guess));
  const get = (t) => Number(parts.find((p) => p.type === t).value);
  const asLocal = Date.UTC(get('year'), get('month') - 1, get('day'), get('hour'), get('minute'), get('second'));
  return new Date(guess - (asLocal - guess));
}

export function todayParts(tz, now = new Date()) {
  const p = new Intl.DateTimeFormat('en-CA', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit' })
    .format(now).split('-').map(Number);
  return { y: p[0], m: p[1] - 1, d: p[2] };
}

// Returns { from, to } as ISO strings. "to" is exclusive.
export function rangeFor(key, tz, now = new Date(), custom = {}) {
  const t = todayParts(tz, now);
  const day = (offset) => zonedStartOfDay(tz, t.y, t.m, t.d + offset);
  let from, to;
  if (key === 'yesterday') { from = day(-1); to = day(0); }
  else if (key === '7d') { from = day(-6); to = day(1); }
  else if (key === '30d') { from = day(-29); to = day(1); }
  else if (key === 'custom' && custom.from && custom.to) {
    const [fy, fm, fd] = custom.from.split('-').map(Number);
    const [ty, tm, td] = custom.to.split('-').map(Number);
    from = zonedStartOfDay(tz, fy, fm - 1, fd);
    to = zonedStartOfDay(tz, ty, tm - 1, td + 1);
  } else { from = day(0); to = day(1); }
  return { from: from.toISOString(), to: to.toISOString() };
}

export function toCsv(headers, rows) {
  const cell = (v) => {
    let s = String(v ?? '');
    if (/^[=+\-@]/.test(s)) s = "'" + s; // stop spreadsheet formulas
    return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  };
  return [headers, ...rows].map((r) => r.map(cell).join(',')).join('\n');
}

export function hourlyChart(hourly) {
  const byHour = new Map(hourly.map((h) => [h.hour, Number(h.total)]));
  const hours = [];
  const first = hourly.length ? Math.min(8, ...hourly.map((h) => h.hour)) : 8;
  const last = hourly.length ? Math.max(19, ...hourly.map((h) => h.hour)) : 19;
  for (let h = first; h <= last; h++) hours.push(h);
  const max = Math.max(1, ...hours.map((h) => byHour.get(h) || 0));
  const peak = hours.reduce((a, h) => ((byHour.get(h) || 0) > (byHour.get(a) || 0) ? h : a), hours[0]);
  const W = 640, plotL = 48, plotR = 632, base = 190, top = 24;
  const step = (plotR - plotL) / hours.length;
  const bw = Math.min(34, step - 8);
  let bars = '', labels = '';
  hours.forEach((h, i) => {
    const v = byHour.get(h) || 0;
    const bh = (v / max) * (base - top);
    const x = plotL + i * step + (step - bw) / 2;
    const isPeak = h === peak && v > 0;
    bars += `<rect x="${x.toFixed(1)}" y="${(base - bh).toFixed(1)}" width="${bw.toFixed(1)}" height="${bh.toFixed(1)}" rx="4" class="${isPeak ? 'bar-hi' : 'bar'}"/>`;
    if (isPeak) bars += `<text x="${(x + bw / 2).toFixed(1)}" y="${(base - bh - 6).toFixed(1)}" text-anchor="middle" class="chart-strong">${esc(shortMoney(v))}</text>`;
    const label = h === 12 ? '12pm' : h > 12 ? (h - 12) + 'pm' : h + 'am';
    if (i % 2 === 0 || hours.length < 9) labels += `<text x="${(x + bw / 2).toFixed(1)}" y="210" text-anchor="middle">${label}</text>`;
  });
  const grid = [0, 0.5, 1].map((f) => {
    const y = base - f * (base - top);
    return `<line x1="${plotL}" y1="${y}" x2="${plotR}" y2="${y}" class="grid"/><text x="${plotL - 8}" y="${y + 4}" text-anchor="end">${esc(shortMoney(max * f))}</text>`;
  }).join('');
  return `<svg viewBox="0 0 ${W} 220" role="img" aria-label="Sales by hour">${grid}${bars}${labels}</svg>`;
}

export function dailyChart(daily) {
  if (!daily.length) return '';
  const max = Math.max(1, ...daily.map((d) => Number(d.sales)));
  const plotL = 56, plotR = 744, base = 190, top = 20;
  const step = (plotR - plotL) / daily.length;
  const bw = Math.max(4, Math.min(28, step / 2 - 4));
  let bars = '', labels = '';
  daily.forEach((d, i) => {
    const cx = plotL + i * step + step / 2;
    const hs = (Number(d.sales) / max) * (base - top);
    const hp = (Math.max(0, Number(d.profit)) / max) * (base - top);
    bars += `<rect x="${(cx - bw - 2).toFixed(1)}" y="${(base - hs).toFixed(1)}" width="${bw}" height="${hs.toFixed(1)}" rx="3" class="bar"/>`;
    bars += `<rect x="${(cx + 2).toFixed(1)}" y="${(base - hp).toFixed(1)}" width="${bw}" height="${hp.toFixed(1)}" rx="3" class="bar-hi"/>`;
    if (daily.length <= 10 || i % Math.ceil(daily.length / 8) === 0) {
      const dt = new Date(d.day + 'T00:00:00Z');
      const name = daily.length <= 7 ? dt.toLocaleDateString('en-GB', { weekday: 'short', timeZone: 'UTC' })
        : dt.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' });
      labels += `<text x="${cx.toFixed(1)}" y="210" text-anchor="middle">${esc(name)}</text>`;
    }
  });
  const grid = [0, 0.5, 1].map((f) => {
    const y = base - f * (base - top);
    return `<line x1="${plotL}" y1="${y}" x2="${plotR}" y2="${y}" class="grid"/><text x="${plotL - 8}" y="${y + 4}" text-anchor="end">${esc(shortMoney(max * f))}</text>`;
  }).join('');
  return `<svg viewBox="0 0 760 220" role="img" aria-label="Sales and profit by day">${grid}${bars}${labels}</svg>`;
}

export const METHOD_NAMES = { cash: 'Cash', pos: 'POS', transfer: 'Transfer', unspecified: 'Not recorded' };
