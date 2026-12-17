// Run against the local frontend (APP_URL, default http://localhost:3000). All API traffic is mocked.
const assert = require('node:assert/strict');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

const BASE = (process.env.APP_URL || 'http://localhost:3000').replace(/\/$/, '');
const user = { id: 'u1', full_name: 'سارا', email: 's@e.test', role: 'user', accounting_access: false, created_at: '2026-09-25T08:00:00Z' };
const quota = { enforced: false, unlimited: true, windows: [] };
const usage = { month: { start: '2026-11-22T00:00:00Z', next_start: '2026-12-22T00:00:00Z' }, month_used_usd: 0, setup_pool_usd: 0, by_purpose: [], daily: [] };

(async () => {
  const browser = await chromium.launch({ headless: true, ...(process.env.BROWSER_CHANNEL ? { channel: process.env.BROWSER_CHANNEL } : {}) });
  const context = await browser.newContext({ viewport: { width: 1400, height: 900 }, locale: 'fa-IR' });
  await context.addInitScript(({ user }) => {
    localStorage.setItem('auth_token', 't');
    localStorage.setItem('auth-store', JSON.stringify({ state: { token: 't', user }, version: 0 }));
  }, { user });
  const page = await context.newPage();
  await page.route('**/api/v1/**', (route) => {
    const ep = new URL(route.request().url()).pathname.replace('/api/v1', '');
    const json = (body) => route.fulfill({ status: 200, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' }, body: JSON.stringify(body) });
    if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 204, headers: { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': '*' } });
    if (ep === '/auth/me') return json(user);
    if (ep === '/auth/me/quota') return json(quota);
    if (ep === '/auth/me/usage') return json(usage);
    return json([]);
  });
  await page.routeWebSocket(/\/ws/, () => {});

  const state = () => page.evaluate(() => ({
    canvas: Boolean(document.querySelector('.dot-grid-background canvas')),
    cursorClass: document.documentElement.classList.contains('hp-custom-cursor-enabled'),
    glow: document.documentElement.getAttribute('data-fx-glow'),
    glowPseudo: getComputedStyle(document.body, '::before').display,
    stored: localStorage.getItem('orbit-fx'),
  }));

  await page.goto(`${BASE}/profile`, { waitUntil: 'load', timeout: 120000 });
  await page.getByText('جلوه‌های تصویری').waitFor({ timeout: 60000 });
  await page.waitForTimeout(500);
  let current = await state();
  assert.equal(current.canvas, true);
  assert.equal(current.cursorClass, true);
  assert.equal(current.glowPseudo, 'block');
  console.log('PASS: every effect is on by default');

  await page.getByRole('switch', { name: 'پس‌زمینهٔ نقطه‌ای تعاملی' }).click();
  await page.getByRole('switch', { name: 'نشانگر سفارشی ماوس' }).click();
  await page.getByRole('switch', { name: 'درخشش پس‌زمینه' }).click();
  await page.waitForTimeout(300);
  current = await state();
  assert.equal(current.canvas, false, 'grid canvas removed');
  assert.equal(current.cursorClass, false, 'native cursor restored');
  assert.equal(current.glow, 'off');
  assert.equal(current.glowPseudo, 'none', 'ambient glow layers hidden');
  assert.deepEqual(JSON.parse(current.stored), { cursor: false, grid: false, glow: false });
  console.log('PASS: switching effects off applies immediately and is stored');

  await page.reload({ waitUntil: 'load' });
  await page.getByText('جلوه‌های تصویری').waitFor({ timeout: 60000 });
  await page.waitForTimeout(500);
  current = await state();
  assert.equal(current.canvas, false);
  assert.equal(current.cursorClass, false);
  assert.equal(current.glowPseudo, 'none');
  assert.equal(await page.getByRole('switch', { name: 'نشانگر سفارشی ماوس' }).getAttribute('aria-checked'), 'false');
  console.log('PASS: the choice survives a reload');

  await page.getByRole('button', { name: 'فعال‌سازی همه' }).click();
  await page.waitForTimeout(300);
  current = await state();
  assert.equal(current.canvas, true);
  assert.equal(current.cursorClass, true);
  assert.equal(current.glowPseudo, 'block');
  console.log('PASS: «فعال‌سازی همه» brings every effect back');

  await browser.close();
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
