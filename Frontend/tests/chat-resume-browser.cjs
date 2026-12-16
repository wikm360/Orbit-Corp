// Run against the local frontend (APP_URL, default http://localhost:3000/chat). All API traffic is mocked.
// Covers the two behaviours added with detached chat turns:
//  1. opening a conversation whose last reply is still `generating` shows the partial text + live trace, re-attaches to
//     the turn (`GET …/stream`) and ends with the final text; Stop asks the server (`POST …/stop`) instead of dropping the reply.
//  2. the send animation lands on the real bubble and leaves no flying copy behind.
// Use localhost (not 127.0.0.1): Next dev blocks cross-origin dev resources, which stops hydration.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');

const user = { id: 'u1', full_name: 'سارا احمدی', email: 'sara@example.test', role: 'user', created_at: '2026-09-25T08:00:00Z' };
const frame = (name, data, id) => `id: ${id}\nevent: ${name}\ndata: ${JSON.stringify(data)}\n\n`;
const iso = () => new Date().toISOString();
const conversation = (id, title, extra = {}) => ({ id, type: 'personal', title, project_id: null, linked_project_id: null, created_by: 'u1', created_at: iso(), messages: [], ...extra });
const message = (id, sender, content, extra = {}) => ({ id, sender_type: sender, sender_id: sender === 'user' ? 'u1' : null, content, sources: [], artifacts: [], reply_to_message_id: null, created_at: iso(), status: 'completed', ...extra });

(async () => {
  const browser = await chromium.launch({ headless: true, ...(process.env.BROWSER_CHANNEL ? { channel: process.env.BROWSER_CHANNEL } : {}) });
  const context = await browser.newContext({ viewport: { width: 1280, height: 860 }, locale: 'fa-IR' });
  const requests = [];
  try {
    await context.addInitScript(({ user }) => {
      localStorage.setItem('auth_token', 'local-test-token');
      localStorage.setItem('auth-store', JSON.stringify({ state: { token: 'local-test-token', user }, version: 0 }));
    }, { user });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', (error) => errors.push(error.message));
    const steps = [
      { id: '0', status: 'searching', tool: 'search_knowledge_base', args: { query: 'نقدینگی' }, state: 'completed', timestamp: Date.now() - 9000 },
      { id: '1', status: 'querying_database', tool: 'ask_accounting_db', args: { question: 'چک‌های سررسید' }, state: 'running', timestamp: Date.now() - 5000 },
    ];
    const running = conversation('c-run', 'گزارش نقدینگی', { has_active_turn: true, messages: [
      message('u-1', 'user', 'گزارش نقدینگی این هفته را بده'),
      message('a-1', 'assistant', 'مجموع پرداخت‌های هفتهٔ جاری', { status: 'generating', steps }),
    ] });
    let stopRequested = false;
    await page.route('**/api/v1/**', async (route) => {
      const req = route.request(), endpoint = new URL(req.url()).pathname.replace('/api/v1', ''), method = req.method();
      requests.push(`${method} ${endpoint}`);
      const json = (body, status = 200) => route.fulfill({ status, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' }, body: JSON.stringify(body) });
      if (method === 'OPTIONS') return route.fulfill({ status: 204, headers: { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': '*' } });
      if (endpoint === '/teams/mine') return json([{ id: 't1', name: 'تیم', description: '' }]);
      if (endpoint === '/projects/mine' || endpoint === '/teams/t1/projects') return json([]);
      if (endpoint.includes('documents')) return json([]);
      if (endpoint === '/chat/conversations' && method === 'GET') return json([{ ...running, messages: undefined }]);
      if (endpoint === '/chat/conversations/c-run/stream') {
        await new Promise((resolve) => setTimeout(resolve, 1500)); // the reply is still being written while we watch
        return route.fulfill({ status: 200, contentType: 'text/event-stream', headers: { 'access-control-allow-origin': '*' },
          body: frame('snapshot', { message_id: 'a-1', content: 'مجموع پرداخت‌های هفتهٔ جاری', artifacts: [], steps, status: 'generating' }, 0)
            + frame('status', { status: 'generating' }, 1) + frame('delta', { content: ' برابر ۱۲٫۴ میلیارد ریال است.' }, 2)
            + frame('done', { sources: [], artifacts: [], message_id: 'a-1', unverified_numbers: [], status: 'completed' }, 3) });
      }
      if (endpoint === '/chat/conversations/c-run/stop') { stopRequested = true; return json({ stopped: true }); }
      if (endpoint === '/chat/conversations/c-run') return json(running);
      if (endpoint === '/chat' && method === 'POST') {
        return route.fulfill({ status: 200, contentType: 'text/event-stream', headers: { 'access-control-allow-origin': '*' },
          body: frame('start', { conversation_id: 'c-new', title: 't', message_id: 'a-new' }, 0) + frame('delta', { content: 'پاسخ آزمایشی.' }, 1)
            + frame('done', { sources: [], artifacts: [], message_id: 'a-new', unverified_numbers: [], status: 'completed' }, 2) });
      }
      if (endpoint.startsWith('/chat/conversations/c-new')) return json(conversation('c-new', 't'));
      return json({ detail: `Unmocked: ${endpoint}` }, 404);
    });
    await page.routeWebSocket(/\/ws/, () => {});

    // 1. Resume a reply that is still being generated.
    const url = new URL(process.env.APP_URL || 'http://localhost:3000/chat');
    await page.goto(`${url.origin}/chat?conversation=c-run`);
    await page.getByText('مجموع پرداخت‌های هفتهٔ جاری', { exact: false }).first().waitFor();
    await page.getByRole('button', { name: 'توقف دریافت پاسخ' }).waitFor();
    assert.ok(requests.includes('GET /chat/conversations/c-run/stream'), 'the client re-attaches to the running reply');
    assert.equal(await page.getByRole('textbox', { name: 'پیام', exact: true }).isEnabled(), false, 'composer is busy while the reply is running');
    await page.getByText(/برابر ۱۲٫۴ میلیارد ریال است/).waitFor();
    await page.getByRole('button', { name: 'توقف دریافت پاسخ' }).waitFor({ state: 'hidden' });
    assert.equal(await page.getByRole('textbox', { name: 'پیام', exact: true }).isEnabled(), true);
    console.log('PASS: a reply that is still generating is resumed and completed after reopening the conversation');

    // 2. Stop is a server request; the stream stays open for the saved partial answer.
    await page.goto(`${url.origin}/chat?conversation=c-run`);
    await page.getByRole('button', { name: 'توقف دریافت پاسخ' }).waitFor();
    await page.getByRole('button', { name: 'توقف دریافت پاسخ' }).click();
    await page.waitForTimeout(200);
    assert.equal(stopRequested, true, 'Stop calls POST …/stop');
    console.log('PASS: stop asks the server to stop the turn');

    // 3. The send animation leaves nothing behind and the real bubble ends up visible.
    await page.goto(`${url.origin}/chat`);
    await page.getByRole('textbox', { name: 'پیام', exact: true }).fill('سلام، وضعیت پروژه چطور است؟');
    await page.getByRole('button', { name: 'ارسال پیام', exact: true }).click();
    await page.locator('[data-user-bubble]').first().waitFor();
    await page.waitForFunction(() => document.querySelectorAll('body > div[aria-hidden="true"][style*="position: fixed"]').length === 0, null, { timeout: 4000 });
    assert.equal(await page.locator('[data-user-bubble]').first().isVisible(), true);
    assert.equal(await page.locator('[data-user-bubble]').first().evaluate((node) => node.style.visibility), '', 'the real bubble is revealed after landing');
    console.log('PASS: send animation lands on the real bubble and cleans up');

    assert.deepEqual(errors, [], 'no page errors');
  } finally {
    await browser.close();
  }
})().catch((error) => { console.error(error); process.exit(1); });
