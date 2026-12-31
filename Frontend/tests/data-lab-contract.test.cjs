const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');
const React = require('react');
const { renderToStaticMarkup } = require('react-dom/server');

// Runs the real TypeScript/TSX modules under src/, with only the framework boundary replaced.
function load(relativeToSrc, mocks = {}) {
  const filename = path.resolve(__dirname, '../src', relativeToSrc);
  const code = ts.transpileModule(fs.readFileSync(filename, 'utf8'), {
    fileName: filename,
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX },
  }).outputText;
  const compiled = { exports: {} };
  const resolveLocal = (base, id) => {
    for (const ext of ['.ts', '.tsx', '/index.ts', '/index.tsx']) {
      const candidate = path.resolve(base, `${id}${ext}`);
      if (fs.existsSync(candidate)) return path.relative(path.resolve(__dirname, '../src'), candidate);
    }
    throw new Error(`cannot resolve ${id} from ${filename}`);
  };
  const requireModule = (id) => {
    if (id in mocks) return mocks[id];
    if (id.startsWith('@/')) return load(resolveLocal(path.resolve(__dirname, '../src'), id.slice(2)), mocks);
    if (id.startsWith('.')) return load(resolveLocal(path.dirname(filename), id), mocks);
    return require(id);
  };
  vm.runInThisContext(`(function(require,module,exports){${code}\n})`, { filename })(requireModule, compiled, compiled.exports);
  return compiled.exports;
}

const labels = load('features/data-lab/lib/labels.ts');
const grid = load('features/data-lab/lib/grid.ts');
const nav = load('shared/components/layout/sidebar/nav.ts');
const { CoverageMatrix } = load('features/data-lab/components/CoverageMatrix.tsx');
const { SheetGridView } = load('features/data-lab/components/SheetGridView.tsx');

const block = (over) => ({ id: 'b', kind: 'machines', status: 'extracted', r0: 0, c0: 0, r1: 0, c1: 0, check: 'none', ...over });
const context = (over) => ({
  user: { role: 'user' }, volumeEnabled: false, technicalOfficeEnabled: false, dailyPaymentsEnabled: false,
  dailyExpensesEnabled: false, dataLabEnabled: false, managesProjects: false, ...over,
});

test('the lab has its own menu entry, shown only when the probe says this user may enter', () => {
  assert.equal(nav.sectionForPath('/data-lab/sheets/x'), 'lab');
  assert.ok(!nav.getRailItems(context({})).some((item) => item.key === 'lab'));
  assert.ok(!nav.getRailItems(context({ dataLabEnabled: null })).some((item) => item.key === 'lab'));
  const rail = nav.getRailItems(context({ dataLabEnabled: true }));
  assert.equal(rail.find((item) => item.key === 'lab').href, '/data-lab');
  const reports = nav.getSubNavItems('reports', context({ volumeEnabled: true }));
  assert.equal(reports.find((item) => item.href === '/volume-reports/insights').label, 'داشبورد پایش');
});

test('the workspace section is only shown to people who have something to manage', () => {
  const rail = (over) => nav.getRailItems(context(over)).find((item) => item.key === 'workspace');
  const subPages = (over) => nav.getSubNavItems('workspace', context(over)).map((item) => item.href);
  assert.equal(rail({}), undefined);
  assert.equal(rail({ managesProjects: null }), undefined);
  assert.equal(rail({ managesProjects: true }).href, '/memories');
  assert.deepEqual(subPages({ managesProjects: true }), ['/memories']);
  assert.equal(rail({ user: { role: 'user', workspace_access: true } }).href, '/workspace');
  assert.deepEqual(subPages({ user: { role: 'user', workspace_access: true } }), ['/workspace']);
});

test('spreadsheet column names and cells are shown the way the file numbers them', () => {
  assert.deepEqual([0, 25, 26, 51, 52].map(labels.columnName), ['A', 'Z', 'AA', 'AZ', 'BA']);
  assert.equal(labels.formatCell(null), '');
  assert.equal(labels.formatCell(1234567.5), '۱٬۲۳۴٬۵۶۷٫۵');
  assert.equal(labels.formatCell('لودر'), 'لودر');
});

test('coverage counts knowingly ignored cells as accounted for, and nothing is not zero percent', () => {
  assert.equal(labels.coverageRatio({ cells: 200, extracted: 150, ignored: 20, unknown: 30 }), 85);
  assert.equal(labels.coverageRatio({}), null);
  assert.equal(labels.formatPercent(null), '—');
});

test('only columns that carry something are shown, and money keeps every digit', () => {
  const rows = [{ row_no: 1, name: 'لودر', cost: '12345678901234567', weather: null, family: 'loader', flags: [] }];
  const columns = labels.visibleColumns('machine', rows);
  assert.deepEqual(columns.map((column) => column.key), ['name', 'family', 'cost']);
  assert.equal(labels.formatRecordValue(rows[0], columns[2]), '۱۲٬۳۴۵٬۶۷۸٬۹۰۱٬۲۳۴٬۵۶۷');
  assert.equal(labels.formatRecordValue(rows[0], columns[1]), 'لودر');
  const hours = { key: 'active', type: 'number' };
  assert.equal(labels.formatRecordValue({ active: '54' }, hours), '۵۴');
  assert.equal(labels.formatRecordValue({ active: '54.5' }, hours), '۵۴٫۵۰');
});

test('a cell belongs to the smallest block covering it', () => {
  const blocks = [block({ id: 'large', r1: 9, c1: 9 }), block({ id: 'title', kind: 'title', r1: 0, c1: 1 })];
  assert.equal(grid.blockAt(blocks, 0, 1).id, 'title');
  assert.equal(grid.blockAt(blocks, 5, 5).id, 'large');
  assert.equal(grid.blockAt(blocks, 10, 0), null);
  assert.equal(grid.gridWidth([['a', null, 'c', '']], []), 3);
});

test('the source viewer draws every row, marks hidden rows and the record being looked up', () => {
  const html = renderToStaticMarkup(React.createElement(SheetGridView, {
    grid: [['کد', 'هزینه'], ['L1', 1500]], hiddenRows: [1], blocks: [block({ r1: 1, c1: 1 })],
    highlight: { row: 1, from: 0, to: 1 }, selectedBlock: null, onSelectBlock: () => {},
  }));
  assert.match(html, /<th scope="col">B<\/th>/);
  assert.match(html, /data-hidden="true"/);
  assert.equal((html.match(/data-marked="true"/g) ?? []).length, 2);
  assert.match(html, /۱٬۵۰۰/);
  assert.match(html, /data-status="extracted"/);
});

test('the week × company matrix shows a missing file as a gap and flags a mismatch', () => {
  const period = (over) => ({
    week: '2026-11-23', company: 'الف', files: 2, failed_files: 0, cells: 100, extracted: 80, ignored: 10, unknown: 10,
    reconciled: 3, explained: 0, mismatch: 0, no_total: 0, ...over,
  });
  const html = renderToStaticMarkup(React.createElement(CoverageMatrix, {
    periods: [period({}), period({ week: '2026-11-16', company: 'ب', mismatch: 1 }), period({ week: null, company: null })],
    onPick: () => {},
  }));
  assert.match(html, /lab-matrix__missing/);
  assert.match(html, /data-tone="bad"/);
  assert.match(html, /پوشش ۹۰٪/);
  assert.ok(html.indexOf('الف') < html.indexOf('بدون شرکت'));
  assert.ok(html.includes('بدون دوره'));
});
