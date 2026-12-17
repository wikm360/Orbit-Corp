// Run against the local frontend (APP_URL, default http://localhost:3000). All API traffic is mocked and recorded.
//   PLAYWRIGHT_MODULE=… BROWSER_CHANNEL=chrome APP_URL=http://localhost:3100 node tests/technical-office-browser.cjs
// Use localhost (not 127.0.0.1): Next dev blocks cross-origin dev resources, which stops hydration.
const assert = require('node:assert/strict');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

const BASE = (process.env.APP_URL || 'http://localhost:3000').replace(/\/$/, '');
const user = { id: 'u1', full_name: 'سارا', email: 's@e.test', role: 'user', accounting_access: true, technical_office_access: true, created_at: '2026-09-25T08:00:00Z' };
const mkContract = (i) => ({ id: `c${i}`, contract_no: `N-${i}`, contractor_company: 'شرکت الف', display_name: `قرارداد ${i}`, project_name: `پروژه ${i}`, province: 'تهران', employer: 'کارفرما', amount: String(1e9 * (i + 1)), status: 'active', contract_date: '1402/01/10', created_at: '2026-09-25T08:00:00Z' });
const contracts = Array.from({ length: 6 }, (_, i) => mkContract(i));
const stmt = (i) => ({ id: `s${i}`, contract_id: 'c0', type: 'وضعیت', statement_no: String(i), amount: '1000000000', is_final: false, contractor_approved: false, consultant_approved: false, employer_approved: false, contract_no: 'N-0', contract_display_name: 'قرارداد 0', contractor_company: 'شرکت الف', project_name: 'پروژه 0', period_from: '1404/01/01', period_to: '1404/01/31' });
const income = (i) => ({ id: `i${i}`, statement_id: 's0', letter_no: `L-${i}`, letter_date: '1404/02/01', gross_amount: '1000000000', insurance_rate: '1.6', insurance_amount: '0', goodwork_rate: '10', goodwork_amount: '0', commitment_rate: '0', commitment_amount: '0', advance_amount: '0', net_paid_amount: '900000000', vat_rate: '10', vat_amount: '90000000', net_receivable_amount: '990000000', cumulative_gross_before: '0', workflow_status: 'draft', statement_type: 'وضعیت', statement_no: '1', contract_id: 'c0', contract_no: 'N-0', contract_display_name: 'قرارداد 0', contractor_company: 'شرکت الف', project_name: 'پروژه 0' });

(async () => {
  const requests = [];
  const browser = await chromium.launch({ headless: true, ...(process.env.BROWSER_CHANNEL ? { channel: process.env.BROWSER_CHANNEL } : {}) });
  const context = await browser.newContext({ viewport: { width: 1600, height: 950 }, locale: 'fa-IR' });
  await context.addInitScript(({ user }) => {
    localStorage.setItem('auth_token', 't');
    localStorage.setItem('auth-store', JSON.stringify({ state: { token: 't', user }, version: 0 }));
  }, { user });
  const page = await context.newPage();
  const pageErrors = [];
  page.on('pageerror', (error) => pageErrors.push(error.message));

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const ep = url.pathname.replace('/api/v1', '');
    const method = request.method();
    const json = (body, status = 200) => route.fulfill({ status, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' }, body: JSON.stringify(body) });
    if (method === 'OPTIONS') return route.fulfill({ status: 204, headers: { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': '*' } });
    if (ep.startsWith('/technical-office')) requests.push({ method, ep, query: url.searchParams, body: request.postData() });
    if (ep === '/auth/me') return json(user);
    if (ep === '/technical-office/contracts') return json({ items: contracts, total: 6, summary: { total_count: 6, active_count: 6, closed_count: 0, cancelled_count: 0, amount_total: '21000000000' } });
    if (ep === '/technical-office/contracts/facets') return json({ provinces: ['تهران', 'فارس'], employers: ['کارفرما'], contractor_companies: ['شرکت الف'], disciplines: [], executive_fields: [], supervisors: [] });
    if (ep === '/technical-office/contracts/export' || ep === '/technical-office/statements/export' || ep === '/technical-office/incomes/export') return route.fulfill({ status: 200, contentType: 'text/csv', headers: { 'access-control-allow-origin': '*' }, body: 'a,b\n' });
    if (ep === '/technical-office/contracts/c0' && method === 'GET') return json({ ...contracts[0], statement_count: 5, final_gross_total: '0', final_net_total: '0' });
    if (ep === '/technical-office/contracts/c0/income-summary') return json({ total_count: 3, draft_count: 3, final_count: 0, gross_total: '0', net_receivable_total: '0', final_net_receivable_total: '0' });
    if (ep === '/technical-office/contracts/c0' && method === 'DELETE') return route.fulfill({ status: 204, headers: { 'access-control-allow-origin': '*' } });
    if (ep === '/technical-office/statements') return json({ items: [stmt(1), stmt(2)], total: 2, summary: { total_count: 2, total_amount: '2000000000', final_count: 0, final_amount: '0', non_final_count: 2, non_final_amount: '2000000000', by_type: [{ type: 'وضعیت', count: 2, amount: '2000000000', final_count: 0, final_amount: '0' }, { type: 'تعدیل', count: 0, amount: '0', final_count: 0, final_amount: '0' }, { type: 'مابه‌التفاوت', count: 0, amount: '0', final_count: 0, final_amount: '0' }] } });
    if (ep === '/technical-office/incomes') return json({ items: [income(1), income(2), income(3)], total: 3, summary: { total_count: 3, draft_count: 3, final_count: 0, gross_total: '3000000000', net_receivable_total: '2970000000', final_net_receivable_total: '0' } });
    if (ep === '/technical-office/incomes/bulk-workflow') return json({ updated: 2, missing: [] });
    if (/^\/technical-office\/statements\/[^/]+\/incomes$/.test(ep) && method === 'GET') return json([income(1), income(2)]);
    if (/^\/technical-office\/incomes\/[^/]+\/letter\.pdf$/.test(ep)) return route.fulfill({ status: 200, contentType: 'application/pdf', headers: { 'access-control-allow-origin': '*' }, body: '%PDF-1.4' });
    if (ep.startsWith('/technical-office/statements/') && method === 'PATCH') return json(stmt(1));
    if (ep === '/chat/conversations') return json([]);
    return json([]);
  });
  await page.routeWebSocket(/\/ws/, () => {});

  const last = (predicate) => [...requests].reverse().find(predicate);
  const listCall = (ep) => last((item) => item.method === 'GET' && item.ep === ep);
  const waitList = async (ep, check, label) => {
    for (let attempt = 0; attempt < 40; attempt += 1) {
      const call = listCall(ep);
      if (call && check(call.query)) return call;
      await page.waitForTimeout(150);
    }
    assert.fail(`${label}: no matching request; last = ${listCall(ep)?.query}`);
  };
  const header = (name) => page.locator('th', { hasText: name }).first();

  // ---------------------------------------------------------------- contracts
  await page.goto(`${BASE}/technical-office/contracts`, { waitUntil: 'load', timeout: 120000 });
  await page.getByText('قرارداد 0').first().waitFor({ timeout: 60000 });
  let call = await waitList('/technical-office/contracts', (q) => q.get('order_by') === 'created_at', 'default sort');
  assert.equal(call.query.get('order'), 'desc');
  assert.equal(call.query.get('limit'), '25');
  console.log('PASS: contracts load with the default server-side sort and page size');

  await header('مبلغ').click();
  call = await waitList('/technical-office/contracts', (q) => q.get('order_by') === 'amount', 'sort by amount');
  assert.equal(call.query.get('order'), 'asc');
  assert.match(page.url(), /sort=amount%3Aasc|sort=amount:asc/);
  console.log('PASS: clicking a header sorts on the server and is kept in the URL');

  // third state + several columns at once
  await header('مبلغ').click();
  call = await waitList('/technical-office/contracts', (q) => q.get('order_by') === 'amount' && q.get('order') === 'desc', 'second click = descending');
  await header('مبلغ').click();
  call = await waitList('/technical-office/contracts', (q) => q.get('order_by') === 'created_at', 'third click clears the sort');
  assert.doesNotMatch(page.url(), /sort=/);
  await header('استان').click();
  await header('مبلغ').click();
  call = await waitList('/technical-office/contracts', (q) => q.get('order_by') === 'province,amount', 'two columns sorted together');
  assert.equal(call.query.get('order'), 'asc,asc');
  await page.getByRole('button', { name: 'حذف مرتب‌سازی استان' }).click();
  await waitList('/technical-office/contracts', (q) => q.get('order_by') === 'amount', 'sort chip removed');
  await header('مبلغ').click();
  await header('مبلغ').click();
  await waitList('/technical-office/contracts', (q) => q.get('order_by') === 'created_at', 'cleared again');
  await header('مبلغ').click();
  await waitList('/technical-office/contracts', (q) => q.get('order_by') === 'amount' && q.get('order') === 'asc', 'sorting works again after clearing');
  console.log('PASS: a column cycles ascending → descending → off, and several columns can be sorted together');

  await page.getByRole('textbox', { name: /جست‌وجوی نام/ }).fill('الف');
  call = await waitList('/technical-office/contracts', (q) => q.get('q') === 'الف', 'debounced search');
  assert.equal(call.query.get('offset'), '0');
  console.log('PASS: search is debounced into the q parameter');

  await header('استان').locator('.ant-table-filter-trigger').click();
  await page.locator('.to-filter-panel__option', { hasText: 'تهران' }).click();
  await waitList('/technical-office/contracts', (q) => q.get('province') === 'تهران', 'province filter');
  await page.getByText('استان:', { exact: false }).first().waitFor();
  assert.match(decodeURIComponent(page.url()), /province=تهران/);
  console.log('PASS: a column filter (from facets) filters on the server, shows a chip and updates the URL');

  await header('مبلغ').locator('.ant-table-filter-trigger').click();
  const panel = page.locator('.to-filter-panel:visible').filter({ has: page.getByRole('textbox', { name: 'حداقل مبلغ' }) });
  await panel.getByRole('textbox', { name: 'حداقل مبلغ' }).fill('2000000000');
  await panel.getByRole('button', { name: 'اعمال' }).click();
  await waitList('/technical-office/contracts', (q) => q.get('amount_min') === '2000000000', 'amount range');
  console.log('PASS: amount range filter sends amount_min with plain digits');

  await page.getByRole('button', { name: 'حذف فیلتر استان' }).click();
  await waitList('/technical-office/contracts', (q) => !q.get('province') && q.get('amount_min') === '2000000000', 'chip removal');
  await page.getByRole('button', { name: 'پاک کردن همه' }).click();
  await waitList('/technical-office/contracts', (q) => !q.get('amount_min') && !q.get('province'), 'clear all');
  console.log('PASS: chips remove one filter, «پاک کردن همه» removes all');

  await page.goto(`${BASE}/technical-office/contracts?sort=amount:desc&province=${encodeURIComponent('فارس')}&page=1`, { waitUntil: 'load' });
  await waitList('/technical-office/contracts', (q) => q.get('order_by') === 'amount' && q.get('order') === 'desc' && q.get('province') === 'فارس', 'state from URL');
  console.log('PASS: table state is restored from the URL');

  await page.getByRole('button', { name: 'ورود / خروجی' }).click();
  await page.getByText('خروجی اکسل').click();
  await waitList('/technical-office/contracts/export', (q) => q.get('format') === 'xlsx' && q.get('province') === 'فارس' && q.get('order_by') === 'amount', 'export');
  console.log('PASS: the export carries the table\'s filters and sort');

  // delete dialog shows the impact before deleting
  await page.getByRole('button', { name: 'اقدامات' }).first().click();
  await page.getByRole('menuitem', { name: 'حذف' }).click();
  await page.getByText('این موارد هم برای همیشه پاک می‌شوند').waitFor();
  assert.ok(await page.getByText('۵ صورت‌وضعیت').isVisible());
  const deleteButton = page.getByRole('button', { name: 'حذف', exact: true });
  assert.equal(await deleteButton.isDisabled(), true, 'delete stays disabled until the impact is acknowledged');
  await page.getByText('می‌دانم؛ همه را حذف کن').click();
  await deleteButton.click();
  await waitList('/technical-office/contracts', () => true, 'reload after delete');
  assert.ok(requests.some((item) => item.method === 'DELETE' && item.ep.startsWith('/technical-office/contracts/')));
  console.log('PASS: deleting a contract shows its dependents first and needs acknowledgement');

  // form inputs
  await page.goto(`${BASE}/technical-office/contracts`, { waitUntil: 'load' });
  await page.getByRole('button', { name: 'قرارداد جدید' }).first().click();
  await page.locator('#contract-contract_date').pressSequentially('۱۴۰۲۰۱۰۵', { delay: 25 });
  assert.equal(await page.locator('#contract-contract_date').inputValue(), '1402/01/05');
  await page.locator('#contract-amount').pressSequentially('1200000000', { delay: 15 });
  assert.equal(await page.locator('#contract-amount').inputValue(), '1,200,000,000');
  await page.getByText('≈ ۱٫۲ میلیارد ریال').waitFor();
  await page.locator('#contract-contract_date').click();
  await page.getByRole('dialog', { name: 'انتخاب تاریخ' }).waitFor();
  console.log('PASS: shamsi date input masks Persian digits, money input groups thousands, calendar opens');
  await page.keyboard.press('Escape');

  // ------------------------------------------------------------------ statements
  await page.goto(`${BASE}/technical-office/statements`, { waitUntil: 'load' });
  await page.getByText('پروژه 0').first().waitFor({ timeout: 60000 });
  assert.equal(await page.locator('.to-kpi__breakdown').first().locator('> span').count(), 3, 'each statements KPI lists the three types');
  assert.ok((await page.locator('.to-kpi__breakdown').count()) >= 4);
  await page.locator('.to-quick').getByText('تعدیل').click();
  await waitList('/technical-office/statements', (q) => q.get('type') === 'تعدیل', 'quick type filter');
  console.log('PASS: statements quick type switch filters on the server');

  // --------------------------------------------------------------------- incomes
  await page.goto(`${BASE}/technical-office/incomes`, { waitUntil: 'load' });
  await page.getByText('L-1').first().waitFor({ timeout: 60000 });
  const checkboxes = page.locator('tr.ant-table-row .ant-checkbox-input');
  await checkboxes.nth(0).check();
  await checkboxes.nth(1).check();
  await page.getByRole('region', { name: 'عملیات گروهی' }).getByRole('button', { name: 'تأیید نهایی' }).click();
  await waitList('/technical-office/incomes', () => true, 'reload after bulk');
  const bulk = last((item) => item.method === 'POST' && item.ep === '/technical-office/incomes/bulk-workflow');
  assert.ok(bulk, 'bulk request sent');
  assert.deepEqual(JSON.parse(bulk.body), { income_ids: ['i1', 'i2'], action: 'finalize' });
  console.log('PASS: selected income letters are finalized in one bulk call');

  // --------------------------------------------------- contract detail: nested letters
  await page.goto(`${BASE}/technical-office/contracts/c0`, { waitUntil: 'load' });
  await page.locator('tr.ant-table-row').first().waitFor({ timeout: 60000 });
  const statementRow = page.locator('tr.ant-table-row').first();
  await statementRow.locator('td').nth(2).click(); // any cell, not just the + icon
  const nested = page.getByRole('table', { name: 'نامه‌های درآمد این صورت‌وضعیت' });
  await nested.waitFor();
  assert.equal(await nested.getByRole('row').count(), 3, 'header + two letters');
  // header and rows share one grid: every row has the same seven cells
  assert.equal(await nested.getByRole('columnheader').count(), 7);
  assert.equal(await nested.getByRole('cell').count(), 14);
  await nested.getByRole('button', { name: /دانلود نامهٔ L-1/ }).click();
  await page.waitForTimeout(500);
  assert.ok(requests.some((item) => item.ep === '/technical-office/incomes/i1/letter.pdf'), 'letter PDF requested');
  await statementRow.locator('td').nth(2).click();
  await nested.waitFor({ state: 'detached' });
  console.log('PASS: a whole statement row expands its letters (aligned grid, per-letter download) and collapses again');

  assert.deepEqual(pageErrors, [], `page errors: ${pageErrors.join(' | ')}`);
  await browser.close();
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
