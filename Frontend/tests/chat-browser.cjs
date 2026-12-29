// Run against the local frontend. All API and WebSocket traffic is mocked in an isolated browser context.
// PLAYWRIGHT_MODULE can point to an existing Playwright installation.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const artifactDir = process.env.ARTIFACT_DIR || '/tmp/orbit-frontend-qa';
fs.mkdirSync(artifactDir, { recursive: true });
const user = { id: 'u1', full_name: 'سارا احمدی', email: 'sara@example.test', role: 'user', created_at: '2026-09-25T08:00:00Z' };
const project = { id: 'p1', team_id: 't1', name: 'توسعهٔ زیرساخت', description: 'برنامه‌ریزی و اجرای پروژه' };
const conversations = [
  { id: 'c1', type: 'personal', title: 'بررسی قرارداد پیمانکار', linked_project_id: 'p1', project_id: null },
  { id: 'g1', type: 'project_group', title: 'هماهنگی تیم پروژه', project_id: 'p1', linked_project_id: null },
];
conversations.forEach((item) => Object.assign(item, { created_by: 'u1', created_at: '2026-09-25T08:00:00Z', messages: [] }));
const requests = [], sockets = new Map(), errors = [], conversationDocuments = new Map();
let lateChatRoute;
let uploadCount = 0;
let nextUploadStatus = 'processing';
let holdNextUpload = false;
let heldUpload;
let documentReadFailures = 0;
async function waitForHeldUpload() {
  const deadline = Date.now() + 5000;
  while (!heldUpload) {
    assert.ok(Date.now() < deadline, 'the delayed upload must reach the mocked server');
    await new Promise((resolve) => setTimeout(resolve, 10));
  }
}
function message(id, content, replyId = null, sender = 'assistant') {
  return { id, sender_type: sender, sender_id: sender === 'user' ? 'u1' : null, content, sources: [], reply_to_message_id: replyId, created_at: new Date().toISOString() };
}
function frame(name, data) { return `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`; }

(async () => {
  const browser = await chromium.launch({ headless: true, ...(process.env.BROWSER_CHANNEL ? { channel: process.env.BROWSER_CHANNEL } : {}) });
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, reducedMotion: 'reduce' });
  try {
    await context.addInitScript(({ user }) => {
      localStorage.setItem('auth_token', 'local-test-token');
      localStorage.setItem('auth-store', JSON.stringify({ state: { token: 'local-test-token', user }, version: 0 }));
    }, { user });
    const page = await context.newPage();
    page.on('pageerror', (error) => errors.push(error.message));
    page.on('console', (message) => { if (message.type() === 'error') errors.push(message.text()); });
    await page.route('**/api/v1/**', async (route) => {
      const req = route.request(), url = new URL(req.url()), endpoint = url.pathname.replace('/api/v1', ''), method = req.method();
      const json = (body, status = 200) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) });
      if (method === 'OPTIONS') return route.fulfill({ status: 204, headers: { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': '*' } });
      const body = method === 'GET' ? null : req.headers()['content-type']?.includes('application/json') ? req.postDataJSON() : null;
      requests.push({ endpoint, method, body });
      if (endpoint === '/teams/mine') return json([{ id: 't1', name: 'تیم مهندسی', description: '' }]);
      if (endpoint === '/projects/mine' || endpoint === '/teams/t1/projects') return json([project]);
      if (endpoint.endsWith('/members')) return json([{ user, role: 'leader' }]);
      if (endpoint.startsWith('/chat/conversations/') && endpoint.endsWith('/documents')) {
        const conversationId = endpoint.split('/')[3];
        if (method === 'POST') {
          const document = { id: `d-${conversationId}-${++uploadCount}`, filename: 'sample.txt', content_type: 'text/plain', status: nextUploadStatus, error_message: null, project_id: null, conversation_id: conversationId, uploaded_by: 'u1', created_at: new Date().toISOString() };
          nextUploadStatus = 'processing';
          conversationDocuments.set(conversationId, [document, ...(conversationDocuments.get(conversationId) || [])]);
          if (holdNextUpload) {
            holdNextUpload = false;
            heldUpload = { document, release: () => json({ document: { ...document, status: 'processing' }, message: 'Document accepted for processing' }) };
            return;
          }
          return json({ document, message: 'Document accepted for processing' });
        }
        if (documentReadFailures > 0) {
          documentReadFailures -= 1;
          return route.fulfill({ contentType: 'application/json', body: '{' });
        }
        return json(conversationDocuments.get(conversationId) || []);
      }
      if (method === 'DELETE' && /\/documents\/[^/]+$/.test(endpoint)) {
        const [, , , conversationId, , documentId] = endpoint.split('/');
        conversationDocuments.set(conversationId, (conversationDocuments.get(conversationId) || []).filter((item) => item.id !== documentId));
        return route.fulfill({ status: 204, headers: { 'access-control-allow-origin': '*' } });
      }
      if (endpoint.includes('documents')) return json([]);
      if (endpoint === '/chat/conversations' && method === 'GET') return json(conversations);
      if (endpoint === '/chat/conversations' && method === 'POST') {
        const item = { id: `new-${conversations.length}`, ...body, title: body.title || 'New group conversation', linked_project_id: body.linked_project_id ?? null, project_id: body.project_id ?? null, messages: [], created_by: 'u1', created_at: new Date().toISOString() };
        conversations.push(item);
        return json(item);
      }
      const id = endpoint.split('/')[3], conversation = conversations.find((item) => item.id === id);
      if (endpoint.endsWith('/messages')) {
        if (method === 'POST') return json(message(`user-${Date.now()}`, body.content, null, 'user'));
        return json([]);
      }
      if (conversation && method === 'PATCH') { Object.assign(conversation, body); return json(conversation); }
      if (conversation && method === 'GET') return json(conversation);
      if (endpoint === '/chat') {
        if (body.message === 'پاسخ دیررس') { lateChatRoute = route; return; }
        const item = body.conversation_id ? conversations.find((item) => item.id === body.conversation_id) : { ...conversations[0], id: 'sse-new', title: 'گفتگوی تازه', messages: [] };
        if (!conversations.some((entry) => entry.id === item.id)) conversations.push(item);
        const finalMessage = message('answer-1', 'پاسخ مستند بر اساس اسناد پروژه.');
        const source = { document_id: 'd1', document_filename: 'قرارداد.pdf', chunk_index: 0, snippet: 'تحویل پروژه در پایان مهر', score: 0.9 };
        finalMessage.sources = [source, { ...source }];
        const question = message('question-1', body.message, null, 'user');
        question.attachments = (conversationDocuments.get(item.id) || []).filter((document) => (body.attachment_ids || []).includes(document.id));
        question.attachments.forEach((document) => { document.message_id = question.id; });
        item.messages = [question, finalMessage];
        return route.fulfill({ contentType: 'text/event-stream', body: frame('start', { conversation_id: item.id }) + frame('status', { status: 'searching', tool: 'search_knowledge_base', args: { query: 'test' } }) + frame('status', { status: 'generating' }) + frame('delta', { content: finalMessage.content }) + frame('done', { message_id: finalMessage.id, sources: finalMessage.sources }) });
      }
      return json({ detail: `Unmocked: ${endpoint}` }, 404);
    });
    await page.routeWebSocket(/\/chat\/conversations\/.*\/ws/, (socket) => {
      const id = new URL(socket.url()).pathname.split('/')[5];
      sockets.set(id, socket);
    });
    await page.goto(process.env.APP_URL || 'http://127.0.0.1:3000/chat');
    await page.getByRole('heading', { name: /دانش سازمان/ }).waitFor();
    const knowledgeDropdown = page.getByRole('combobox', { name: 'محدودهٔ دانش', exact: true });
    await knowledgeDropdown.click();
    await page.getByRole('listbox').waitFor();
    await page.screenshot({ path: path.join(artifactDir, 'dropdown.png'), fullPage: true });
    await page.getByRole('option', { name: /توسعهٔ زیرساخت/ }).click();
    assert.match(await knowledgeDropdown.textContent(), /توسعهٔ زیرساخت/);
    console.log('PASS: advanced project dropdown opens, renders and selects');
    await page.getByRole('button', { name: /خلاصهٔ یک سند/ }).click();
    assert.match(await page.getByRole('textbox', { name: 'پیام', exact: true }).inputValue(), /خلاصه/);
    assert.equal(requests.filter((item) => item.endpoint === '/chat').length, 0, 'suggestions must not send immediately');
    await page.getByRole('textbox', { name: 'پیام', exact: true }).fill('');
    await page.screenshot({ path: path.join(artifactDir, 'desktop.png'), fullPage: true });
    console.log('PASS: desktop, editable suggestions');

    const projectToggle = page.getByRole('button', { name: /توسعهٔ زیرساخت/ }).first();
    assert.equal(await page.getByRole('button', { name: 'هماهنگی تیم پروژه', exact: true }).count(), 0, 'project chats start collapsed');
    await projectToggle.click();
    await page.getByRole('button', { name: 'هماهنگی تیم پروژه', exact: true }).waitFor();
    await page.getByRole('button', { name: 'بررسی قرارداد پیمانکار', exact: true }).waitFor();
    console.log('PASS: project conversations are nested under their project');

    await page.getByRole('textbox', { name: 'جست‌وجوی گفتگوها' }).fill('قرارداد');
    assert.equal(await page.getByRole('button', { name: 'هماهنگی تیم پروژه', exact: true }).count(), 0);
    await page.getByRole('button', { name: 'بررسی قرارداد پیمانکار', exact: true }).click();
    await page.getByRole('heading', { name: 'بررسی قرارداد پیمانکار', exact: true }).waitFor();
    await page.reload();
    await page.getByRole('heading', { name: 'بررسی قرارداد پیمانکار', exact: true }).waitFor();
    await page.getByRole('textbox', { name: 'پیام', exact: true }).waitFor();
    assert.equal(await page.getByRole('textbox', { name: 'پیام', exact: true }).isEnabled(), true);
    await page.getByRole('button', { name: 'ویرایش عنوان گفتگو' }).click();
    await page.getByRole('textbox', { name: 'عنوان گفتگو', exact: true }).fill('   ');
    assert.equal(await page.getByRole('button', { name: 'ذخیرهٔ عنوان' }).isDisabled(), true);
    await page.getByRole('textbox', { name: 'عنوان گفتگو', exact: true }).fill('مرور قرارداد جدید');
    await page.getByRole('button', { name: 'ذخیرهٔ عنوان' }).click();
    await page.getByRole('heading', { name: 'مرور قرارداد جدید', exact: true }).waitFor();
    assert.deepEqual(requests.find((item) => item.method === 'PATCH').body, { title: 'مرور قرارداد جدید', linked_project_id: 'p1' });
    console.log('PASS: search, personal rename preserves linked project');

    await page.getByRole('textbox', { name: 'پیام', exact: true }).fill('خلاصه قرارداد');
    await page.getByRole('button', { name: 'ارسال پیام', exact: true }).click();
    await page.getByText('پاسخ مستند بر اساس اسناد پروژه.', { exact: true }).waitFor();
    await page.getByText('[1] قرارداد.pdf', { exact: true }).waitFor();
    assert.equal(await page.getByText('[2] قرارداد.pdf', { exact: true }).count(), 0, 'duplicate citations are removed');
    assert.equal(await page.getByRole('button', { name: 'توقف دریافت پاسخ' }).count(), 0);
    console.log('PASS: SSE completion and citations');

    await page.getByRole('button', { name: 'گفتگوی گروهی جدید', exact: true }).click();
    await page.getByRole('textbox', { name: 'عنوان گفتگو (اختیاری)' }).fill('جلسهٔ طراحی');
    await page.getByRole('button', { name: 'ساخت گفتگو', exact: true }).click();
    await page.getByRole('heading', { name: 'جلسهٔ طراحی', exact: true }).waitFor();
    assert.equal(requests.find((item) => item.method === 'POST' && item.body?.title === 'جلسهٔ طراحی').body.project_id, 'p1');
    await page.getByText(/توسعهٔ زیرساخت · متصل/).waitFor();
    const groupId = new URL(page.url()).searchParams.get('conversation'), socket = sockets.get(groupId);
    assert.ok(socket, 'group websocket is available');
    const send = (data) => socket.send(JSON.stringify(data));
    send({ event: 'assistant_start', reply_to_message_id: 'reply-1' });
    send({ event: 'assistant_status', reply_to_message_id: 'reply-1', status: 'reading_documents', tool: 'read_document_pages', args: { secret: 'NEVER-RENDER' } });
    await page.getByRole('status').filter({ hasText: 'خواندن صفحه‌های سند' }).waitFor();
    send({ event: 'assistant_status', reply_to_message_id: 'reply-1', status: 'searching', tool: 'recall_project_insights', args: {} });
    await page.getByRole('status').filter({ hasText: 'مرور حافظهٔ پروژه' }).waitFor();
    assert.equal(await page.getByText('خواندن صفحه‌های سند', { exact: true }).count(), 0);
    assert.equal(await page.getByText('NEVER-RENDER').count(), 0);
    send({ event: 'assistant_start', reply_to_message_id: 'reply-2' });
    send({ event: 'assistant_status', reply_to_message_id: 'reply-2', status: 'searching', tool: 'remember_project_insight', args: {} });
    send({ event: 'message', message: message('group-answer-1', 'تصمیم‌های پروژه مرور شد.', 'reply-1') });
    await page.getByRole('status').filter({ hasText: 'ذخیرهٔ نکته در حافظهٔ پروژه' }).waitFor();
    assert.equal(await page.getByRole('textbox', { name: 'پیام', exact: true }).isEnabled(), true);
    await page.screenshot({ path: path.join(artifactDir, 'group-activity.png'), fullPage: true });
    send({ event: 'assistant_status', reply_to_message_id: 'reply-2', status: 'generating' });
    send({ event: 'assistant_delta', reply_to_message_id: 'reply-2', delta: 'تصمیم ثبت شد.' });
    await page.getByText('تصمیم ثبت شد.', { exact: true }).waitFor();
    assert.equal(await page.getByText('در حال نوشتن پاسخ', { exact: true }).count(), 0);
    send({ event: 'message', message: message('group-answer-2', 'تصمیم ثبت شد.', 'reply-2') });
    await page.getByRole('button', { name: 'ویرایش عنوان گفتگو' }).click();
    await page.getByRole('textbox', { name: 'عنوان گفتگو', exact: true }).fill('تصمیم‌های طراحی');
    await page.getByRole('button', { name: 'ذخیرهٔ عنوان' }).click();
    await page.getByRole('heading', { name: 'تصمیم‌های طراحی', exact: true }).waitFor();
    assert.equal(requests.filter((item) => item.method === 'PATCH').at(-1).body.linked_project_id, null);
    console.log('PASS: group creation, structured stages, concurrent replies, group rename');

    await page.getByLabel('فایل پیوست گفتگو').setInputFiles({ name: 'sample.txt', mimeType: 'text/plain', buffer: Buffer.from('Group document') });
    await page.getByRole('textbox', { name: 'پیام', exact: true }).fill('@bot سند را بخوان');
    await page.getByRole('button', { name: 'در حال پردازش فایل‌ها', exact: true }).waitFor();
    assert.equal(await page.getByRole('button', { name: 'در حال پردازش فایل‌ها', exact: true }).isDisabled(), true);
    const groupDocument = conversationDocuments.get(groupId)[0];
    groupDocument.status = 'ready';
    send({ event: 'document_status', document_id: groupDocument.id, status: 'ready', filename: 'sample.txt' });
    await page.getByRole('button', { name: 'ارسال پیام', exact: true }).waitFor();
    assert.equal(await page.getByRole('button', { name: 'ارسال پیام', exact: true }).isEnabled(), true);
    console.log('PASS: group upload blocks sending until the matching socket event');

    await page.getByLabel('فایل پیوست گفتگو').setInputFiles({ name: 'sample.txt', mimeType: 'text/plain', buffer: Buffer.from('Group reconnect document') });
    await page.getByRole('button', { name: 'در حال پردازش فایل‌ها', exact: true }).waitFor();
    socket.close();
    await page.getByText(/توسعهٔ زیرساخت · در حال اتصال مجدد/).waitFor();
    conversationDocuments.get(groupId)[0].status = 'ready';
    await page.getByText(/توسعهٔ زیرساخت · متصل/).waitFor();
    await page.getByRole('button', { name: 'ارسال پیام', exact: true }).waitFor();
    assert.equal(await page.getByRole('button', { name: 'ارسال پیام', exact: true }).isEnabled(), true);
    await page.getByRole('textbox', { name: 'پیام', exact: true }).fill('');
    console.log('PASS: reconnect fetches a document event missed while disconnected');

    await page.getByRole('button', { name: 'گفتگوی گروهی جدید', exact: true }).click();
    await page.getByRole('button', { name: 'ساخت گفتگو', exact: true }).click();
    await page.getByRole('heading', { name: 'New group conversation', exact: true }).waitFor();
    assert.equal('title' in requests.filter((item) => item.method === 'POST' && item.endpoint === '/chat/conversations').at(-1).body, false);
    console.log('PASS: server default group title');

    await page.getByRole('button', { name: 'گفتگوی جدید', exact: true }).first().click();
    await page.getByRole('heading', { name: /دانش سازمان/ }).waitFor();
    await page.getByRole('textbox', { name: 'پیام', exact: true }).fill('پاسخ دیررس');
    await page.getByRole('button', { name: 'ارسال پیام', exact: true }).click();
    await page.getByRole('button', { name: 'توقف دریافت پاسخ' }).waitFor();
    await page.getByRole('button', { name: 'گفتگوی جدید', exact: true }).first().click();
    await page.getByRole('heading', { name: /دانش سازمان/ }).waitFor();
    if (lateChatRoute) await lateChatRoute.fulfill({ contentType: 'text/event-stream', body: frame('start', { conversation_id: 'old-id' }) + frame('delta', { content: 'نباید نمایش داده شود' }) + frame('done', { message_id: 'late', sources: [] }) }).catch(() => {});
    assert.equal(await page.getByText('نباید نمایش داده شود', { exact: true }).count(), 0);
    console.log('PASS: navigating away cancels pending personal response');

    await page.getByRole('textbox', { name: 'پیام', exact: true }).fill('پاسخ دیررس');
    await page.getByRole('button', { name: 'ارسال پیام', exact: true }).click();
    await page.getByRole('button', { name: 'توقف دریافت پاسخ' }).click();
    await page.getByRole('button', { name: 'توقف دریافت پاسخ' }).waitFor({ state: 'hidden' });
    assert.equal(await page.getByRole('textbox', { name: 'پیام', exact: true }).isEnabled(), true);
    if (lateChatRoute) await lateChatRoute.abort().catch(() => {});
    await page.getByRole('button', { name: 'گفتگوی جدید', exact: true }).first().click();
    await page.getByRole('heading', { name: /دانش سازمان/ }).waitFor();
    console.log('PASS: explicit stop releases composer');

    await page.getByLabel('فایل پیوست گفتگو').setInputFiles({ name: 'sample.txt', mimeType: 'text/plain', buffer: Buffer.from('Example document') });
    await page.locator('[data-tray-attachment]').waitFor();
    await page.getByRole('heading', { name: 'sample.txt', exact: true }).waitFor();
    assert.equal(await page.getByRole('textbox', { name: 'پیام', exact: true }).isEnabled(), true);
    await page.getByRole('textbox', { name: 'پیام', exact: true }).fill('پرسش درباره سند');
    assert.equal(await page.getByRole('button', { name: 'در حال پردازش فایل‌ها', exact: true }).isDisabled(), true);
    assert.ok(requests.some((request) => request.endpoint.includes('/chat/conversations/') && request.endpoint.endsWith('/documents') && request.method === 'POST'));
    const uploadedConversationId = new URL(page.url()).searchParams.get('conversation');
    const uploadedSocket = sockets.get(uploadedConversationId);
    assert.ok(uploadedSocket, 'personal chat websocket is available for document status');
    const uploadedDocuments = conversationDocuments.get(uploadedConversationId);
    uploadedDocuments[0].status = 'ready';
    uploadedSocket.send(JSON.stringify({ event: 'document_status', document_id: uploadedDocuments[0].id, status: 'ready', filename: 'sample.txt' }));
    await page.getByRole('button', { name: 'ارسال پیام', exact: true }).waitFor();
    assert.equal(await page.getByRole('button', { name: 'ارسال پیام', exact: true }).isEnabled(), true);
    // Recover current attachment status after reload, then complete without a socket event.
    uploadedDocuments[0].status = 'processing';
    await page.reload();
    await page.getByRole('heading', { name: 'sample.txt', exact: true }).waitFor();
    await page.getByRole('textbox', { name: 'پیام', exact: true }).fill('وضعیت بازیابی شد');
    await page.getByRole('button', { name: 'در حال پردازش فایل‌ها', exact: true }).waitFor();
    assert.equal(await page.getByRole('button', { name: 'در حال پردازش فایل‌ها', exact: true }).isDisabled(), true);
    // Establish socket catch-up before changing the mocked server state.
    await page.waitForFunction(() => document.readyState === 'complete');
    uploadedDocuments[0].status = 'ready';
    await page.getByRole('button', { name: 'ارسال پیام', exact: true }).waitFor();
    assert.equal(await page.getByRole('button', { name: 'ارسال پیام', exact: true }).isEnabled(), true);
    console.log('PASS: reload catch-up and polling completion without a socket event');

    // Failure event has no reason; the list endpoint supplies it.
    await page.getByLabel('فایل پیوست گفتگو').setInputFiles({ name: 'sample.txt', mimeType: 'text/plain', buffer: Buffer.from('Broken document') });
    await page.getByRole('button', { name: 'در حال پردازش فایل‌ها', exact: true }).waitFor();
    const failedDocument = conversationDocuments.get(uploadedConversationId)[0];
    failedDocument.status = 'failed';
    failedDocument.error_message = 'متن سند قابل استخراج نیست';
    sockets.get(uploadedConversationId).send(JSON.stringify({ event: 'document_status', document_id: failedDocument.id, status: 'failed', filename: 'sample.txt' }));
    await page.getByRole('alert').filter({ hasText: 'متن سند قابل استخراج نیست' }).waitFor();
    assert.equal(await page.getByRole('button', { name: 'ارسال پیام', exact: true }).isEnabled(), true);
    console.log('PASS: failed processing fetches error details and releases sending');

    nextUploadStatus = 'ready';
    await page.getByLabel('فایل پیوست گفتگو').setInputFiles({ name: 'sample.txt', mimeType: 'text/plain', buffer: Buffer.from('Cached document') });
    await page.locator('[data-tray-attachment]').nth(2).waitFor();
    assert.equal(await page.getByRole('button', { name: 'ارسال پیام', exact: true }).isEnabled(), true);
    console.log('PASS: immediate ready upload keeps sending enabled');

    holdNextUpload = true;
    heldUpload = undefined;
    const accepted = page.waitForRequest((request) => request.method() === 'POST' && request.url().endsWith(`/conversations/${uploadedConversationId}/documents`));
    await page.getByLabel('فایل پیوست گفتگو').setInputFiles({ name: 'sample.txt', mimeType: 'text/plain', buffer: Buffer.from('Fast ingestion') });
    await accepted;
    // The server accepted the upload but its HTTP response is deliberately delayed.
    await waitForHeldUpload();
    heldUpload.document.status = 'ready';
    const syncAfterEvent = page.waitForResponse((response) => response.request().method() === 'GET' && response.url().endsWith(`/conversations/${uploadedConversationId}/documents`));
    sockets.get(uploadedConversationId).send(JSON.stringify({ event: 'document_status', document_id: heldUpload.document.id, status: 'ready', filename: 'sample.txt' }));
    await syncAfterEvent;
    await heldUpload.release();
    await page.getByRole('textbox', { name: 'پیام', exact: true }).waitFor();
    await page.locator('[data-tray-attachment]').nth(3).waitFor();
    assert.equal(await page.getByRole('button', { name: 'ارسال پیام', exact: true }).isEnabled(), true);
    console.log('PASS: ready event before upload response is preserved');

    holdNextUpload = true;
    heldUpload = undefined;
    await page.getByLabel('فایل پیوست گفتگو').setInputFiles({ name: 'sample.txt', mimeType: 'text/plain', buffer: Buffer.from('Late upload') });
    await waitForHeldUpload();
    await page.getByRole('button', { name: 'گفتگوی جدید', exact: true }).first().click();
    await page.locator('[data-tray-attachment]').first().waitFor({ state: 'detached' });
    await page.getByRole('heading', { name: /دانش سازمان/ }).waitFor();
    const lateUploadResponse = page.waitForResponse((response) => response.request().method() === 'POST' && response.url().endsWith(`/conversations/${uploadedConversationId}/documents`));
    await heldUpload.release();
    await lateUploadResponse;
    await page.getByRole('textbox', { name: 'پیام', exact: true }).fill('گفتگوی دیگری');
    assert.equal(await page.locator('[data-tray-attachment]').count(), 0);
    assert.equal(await page.getByRole('button', { name: 'ارسال پیام', exact: true }).isEnabled(), true);
    await page.getByRole('textbox', { name: 'پیام', exact: true }).fill('');
    console.log('PASS: late upload response cannot leak into another conversation');
    console.log('PASS: uploading into a new conversation retains the attachment state');

    await page.goto(process.env.APP_URL || 'http://127.0.0.1:3000/chat');
    await page.getByRole('heading', { name: /دانش سازمان/ }).waitFor();
    nextUploadStatus = 'ready';
    await page.getByLabel('فایل پیوست گفتگو').setInputFiles({ name: 'sample.txt', mimeType: 'text/plain', buffer: Buffer.from('Keep') });
    await page.locator('[data-tray-attachment]').waitFor();
    nextUploadStatus = 'ready';
    await page.getByLabel('فایل پیوست گفتگو').setInputFiles({ name: 'sample.txt', mimeType: 'text/plain', buffer: Buffer.from('Drop') });
    await page.locator('[data-tray-attachment]').nth(1).waitFor();
    await page.screenshot({ path: path.join(artifactDir, 'tray.png') });
    await page.getByRole('button', { name: 'حذف فایل sample.txt' }).last().click();
    await page.locator('[data-tray-attachment]').nth(1).waitFor({ state: 'detached' });
    assert.equal(await page.locator('[data-tray-attachment]').count(), 1);
    console.log('PASS: a waiting file can be removed from the composer');

    await page.getByRole('button', { name: 'ارسال پیام', exact: true }).click();
    await page.getByRole('list', { name: 'فایل‌های این پیام' }).waitFor();
    await page.locator('[data-tray-attachment]').waitFor({ state: 'detached' });
    assert.equal(requests.filter((item) => item.endpoint === '/chat').at(-1).body.attachment_ids.length, 1);
    assert.equal(requests.filter((item) => item.endpoint === '/chat').at(-1).body.message, '');
    console.log('PASS: a file-only message carries its attachment into the chat');

    await page.getByRole('button', { name: /فایل‌های گفتگو/ }).click();
    await page.getByRole('dialog').getByText('sample.txt').waitFor();
    await page.screenshot({ path: path.join(artifactDir, 'files-dialog.png') });
    await page.keyboard.press('Escape');
    console.log('PASS: conversation files dialog');

    // A failed initial GET and failed socket catch-up must still be retried,
    // even though no processing attachment was available to start polling.
    documentReadFailures = 2;
    conversationDocuments.set('c1', [{ ...uploadedDocuments[0], id: 'recovered-d1', conversation_id: 'c1', status: 'ready' }]);
    await page.goto(`${process.env.APP_URL || 'http://127.0.0.1:3000/chat'}?conversation=c1`);
    await page.getByRole('button', { name: 'در حال دریافت وضعیت فایل‌ها', exact: true }).waitFor();
    await page.getByRole('textbox', { name: 'پیام', exact: true }).fill('پیوست بازیابی شد');
    assert.equal(await page.getByRole('button', { name: 'در حال دریافت وضعیت فایل‌ها', exact: true }).isDisabled(), true);
    await page.getByRole('button', { name: 'ارسال پیام', exact: true }).waitFor();
    assert.equal(await page.getByRole('button', { name: 'ارسال پیام', exact: true }).isEnabled(), true);
    await page.locator('[data-tray-attachment]').waitFor();
    await page.getByRole('button', { name: 'گفتگوی جدید', exact: true }).first().click();
    await page.locator('[data-tray-attachment]').first().waitFor({ state: 'detached' });
    console.log('PASS: failed initial attachment reads retry and recover before sending');

    await page.setViewportSize({ width: 390, height: 844 });
    await page.screenshot({ path: path.join(artifactDir, 'mobile.png'), fullPage: true });
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), 'mobile must not horizontally overflow');
    await page.getByRole('button', { name: 'باز کردن نوار کناری', exact: true }).click();
    await page.getByRole('textbox', { name: 'جست‌وجوی گفتگوها' }).fill('');
    await page.getByRole('link', { name: 'اسناد', exact: true }).click();
    await page.getByRole('heading', { name: 'پایگاه اسناد و دانش' }).waitFor();
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
    await page.getByRole('combobox', { name: 'انتخاب پروژه', exact: true }).click();
    await page.getByRole('listbox').waitFor();
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), 'mobile dropdown must stay inside viewport');
    await page.screenshot({ path: path.join(artifactDir, 'mobile-dropdown.png'), fullPage: true });
    await page.keyboard.press('Escape');
    await page.screenshot({ path: path.join(artifactDir, 'mobile-documents.png'), fullPage: true });
    assert.deepEqual(errors, []);
    console.log('PASS: mobile navigation, documents, no horizontal overflow, no browser runtime errors');
    console.log(`Screenshots: ${artifactDir}`);
  } finally { await browser.close(); }
})().catch((error) => { console.error(error); process.exitCode = 1; });
