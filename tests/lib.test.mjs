import assert from 'node:assert/strict';
import { test } from 'node:test';
import { esc, money, shortMoney, rangeFor, zonedStartOfDay, toCsv, hourlyChart, dailyChart } from '../web/lib.js';

test('esc blocks markup', () => {
  assert.equal(esc('<img src=x onerror="a">'), '&lt;img src=x onerror=&quot;a&quot;&gt;');
});
test('money formats naira', () => {
  assert.equal(money(482350), '₦482,350');
  assert.equal(money(-500), '-₦500');
  assert.equal(shortMoney(68000), '₦68k');
  assert.equal(shortMoney(1500000), '₦1.5m');
});
test('Lagos day starts at 23:00 UTC the day before', () => {
  assert.equal(zonedStartOfDay('Africa/Lagos', 2026, 11, 27).toISOString(), '2026-12-26T23:00:00.000Z');
});
test('ranges are in shop time', () => {
  const now = new Date('2026-12-27T05:00:00Z'); // 6am in Lagos
  const today = rangeFor('today', 'Africa/Lagos', now);
  assert.equal(today.from, '2026-12-26T23:00:00.000Z');
  assert.equal(today.to, '2026-12-27T23:00:00.000Z');
  const late = rangeFor('today', 'Africa/Lagos', new Date('2026-12-27T23:30:00Z')); // 00:30 next day in Lagos
  assert.equal(late.from, '2026-12-27T23:00:00.000Z');
  assert.equal(rangeFor('7d', 'Africa/Lagos', now).from, '2026-12-20T23:00:00.000Z');
  const c = rangeFor('custom', 'Africa/Lagos', now, { from: '2026-12-01', to: '2026-12-03' });
  assert.equal(c.from, '2026-11-30T23:00:00.000Z');
  assert.equal(c.to, '2026-12-03T23:00:00.000Z');
});
test('csv escapes quotes and formulas', () => {
  assert.equal(toCsv(['a', 'b'], [['x,y', '=SUM(A1)'], ['say "hi"', 1]]), 'a,b\n"x,y",\'=SUM(A1)\n"say ""hi""",1');
});
test('charts draw', () => {
  const h = hourlyChart([{ hour: 12, total: 68000 }, { hour: 9, total: 30000 }]);
  assert.match(h, /<svg/); assert.match(h, /₦68k/);
  assert.match(hourlyChart([]), /<svg/);
  const d = dailyChart([{ day: '2026-12-26', sales: 100, profit: 20 }, { day: '2026-12-27', sales: 200, profit: 40 }]);
  assert.match(d, /Sat/);
  assert.equal(dailyChart([]), '');
});
