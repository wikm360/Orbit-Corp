const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');

function load(relativeToSrc, mocks = {}) {
  const filename = path.resolve(__dirname, '../src', relativeToSrc);
  const code = ts.transpileModule(fs.readFileSync(filename, 'utf8'), {
    fileName: filename,
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  const compiled = { exports: {} };
  const requireModule = (id) => {
    if (id in mocks) return mocks[id];
    throw new Error(`unexpected dependency ${id} from ${filename}`);
  };
  vm.runInThisContext(`(function(require,module,exports){${code}\n})`, { filename })(requireModule, compiled, compiled.exports);
  return compiled.exports;
}

test('analytics and expense clients call the opt-in report endpoints', async () => {
  const requests = [];
  const client = {
    API_BASE_URL: '',
    ApiError: class ApiError extends Error {},
    apiRequest: (path) => { requests.push(path); return Promise.resolve(path); },
    authorizedFetch: async () => ({ ok: false }),
    parseErrorMessage: async () => 'error',
  };
  const { volumeReportApi } = load('features/volume-reports/api/volumeReportApi.ts', { '@/shared/lib/apiClient': client });
  assert.equal(await volumeReportApi.analytics('report-42'), '/volume-reports/report-42/analytics');
  assert.equal(await volumeReportApi.expenses('report-42'), '/volume-reports/report-42/expenses');
  assert.deepEqual(requests, ['/volume-reports/report-42/analytics', '/volume-reports/report-42/expenses']);
});
