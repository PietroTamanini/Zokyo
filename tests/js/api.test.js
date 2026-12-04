const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const vm = require('node:vm');

function loadApi({ fetchImpl, csrf = 'csrf-abc', pathname = '/os' } = {}) {
  const toasts = [];
  const loc = { pathname, href: pathname };
  const context = vm.createContext({
    document: {
      querySelector: (sel) => (sel === 'meta[name="csrf-token"]' ? { content: csrf } : null),
    },
    location: loc,
    showToast: (msg, color) => toasts.push({ msg, color }),
    fetch: fetchImpl,
  });
  const file = resolve(__dirname, '../../app/static/js/api.js');
  vm.runInContext(
    `${readFileSync(file, 'utf8')}\nglobalThis.__api = { apiFetch, apiGet, apiPost, apiPut, apiDel };`,
    context,
    { filename: file },
  );
  return { api: context.__api, toasts, loc };
}

function makeResponse({ ok = true, status = 200, body = {}, headers = { 'content-type': 'application/json' } } = {}) {
  const map = new Map(Object.entries(headers).map(([k, v]) => [k.toLowerCase(), v]));
  return {
    ok,
    status,
    headers: { get: (name) => map.get(name.toLowerCase()) || null },
    json: async () => body,
  };
}

test('apiGet omite CSRF e apiPost envia CSRF com JSON', async () => {
  const calls = [];
  const { api } = loadApi({
    fetchImpl: async (path, opts) => {
      calls.push({ path, opts });
      return makeResponse({ body: { ok: true } });
    },
  });
  await api.apiGet('/api/os');
  await api.apiPost('/api/os', { cliente_id: 1 });
  assert.equal(calls[0].opts.headers['X-CSRFToken'], undefined);
  assert.equal(calls[1].opts.headers['X-CSRFToken'], 'csrf-abc');
  assert.equal(calls[1].opts.body, JSON.stringify({ cliente_id: 1 }));
});

test('apiFetch trata 401, 403, 429, 500 com X-Request-ID e erro de rede', async () => {
  const env401 = loadApi({ fetchImpl: async () => makeResponse({ ok: false, status: 401 }) });
  assert.equal(await env401.api.apiGet('/api/os'), null);
  assert.equal(env401.loc.href, '/login');
  assert.equal(env401.toasts[0].color, 'amber');

  const env403 = loadApi({ fetchImpl: async () => makeResponse({ ok: false, status: 403 }) });
  assert.equal(await env403.api.apiGet('/api/os'), null);
  assert.equal(env403.toasts[0].msg, 'Acesso negado.');

  const env429 = loadApi({ fetchImpl: async () => makeResponse({ ok: false, status: 429, body: { retry_after: 30 } }) });
  assert.equal(await env429.api.apiGet('/api/os'), null);
  assert.match(env429.toasts[0].msg, /30s/);

  const env500 = loadApi({
    fetchImpl: async () => makeResponse({
      ok: false,
      status: 500,
      body: { erro: 'Falha interna.' },
      headers: { 'content-type': 'application/json', 'x-request-id': 'req-99' },
    }),
  });
  assert.equal(await env500.api.apiGet('/api/os'), null);
  assert.match(env500.toasts[0].msg, /Referência: req-99/);

  const envNet = loadApi({ fetchImpl: async () => { throw new Error('boom'); } });
  assert.equal(await envNet.api.apiGet('/api/os'), null);
  assert.match(envNet.toasts[0].msg, /conexão/i);
});
