const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const vm = require('node:vm');

function loadOsDetalhe({ fetchImpl, osData = { id: 15 } } = {}) {
  const toasts = [];
  const opened = [];
  const btnStates = [];
  const btn = {
    _disabled: false,
    _text: 'WhatsApp',
    get disabled() { return this._disabled; },
    set disabled(v) { this._disabled = v; },
    get textContent() { return this._text; },
    set textContent(v) { this._text = v; btnStates.push(v); },
  };
  const loc = { pathname: '/os/15', href: '/os/15', reloaded: 0, reload() { this.reloaded += 1; } };
  const context = vm.createContext({
    OS_DATA: osData,
    confirm: () => true,
    document: {
      getElementById: (id) => (id === 'btn-whatsapp' ? btn : null),
      querySelector: (sel) => (sel === 'meta[name="csrf-token"]' ? { content: 'csrf-os' } : null),
    },
    location: loc,
    window: { open: (url, target, features) => opened.push({ url, target, features }) },
    showToast: (msg, color) => toasts.push({ msg, color }),
    fetch: fetchImpl,
  });
  const file = resolve(__dirname, '../../app/static/js/pages/os_detalhe.js');
  vm.runInContext(readFileSync(file, 'utf8'), context, { filename: file });
  return { context, toasts, opened, btn, btnStates, loc };
}

test('enviarWhatsApp não usa emoji, abre wa.me com noopener/noreferrer e reabilita botão', async () => {
  const env = loadOsDetalhe({
    fetchImpl: async () => ({
      ok: true,
      status: 200,
      json: async () => ({ link: 'https://wa.me/5547999990000', modo: 'fallback' }),
    }),
  });
  await env.context.enviarWhatsApp();
  assert.deepEqual(env.btnStates, ['Enviando...', 'WhatsApp']);
  assert.equal(env.btn.disabled, false);
  assert.equal(env.opened.length, 1);
  assert.equal(env.opened[0].features, 'noopener,noreferrer');
  assert.equal(env.toasts[0].msg, 'Envio automático indisponível. Abrindo wa.me.');
  assert.equal(env.toasts[0].color, 'amber');
});

test('enviarWhatsApp lida com sucesso Meta Cloud, revisão manual e resposta HTML 502 sem quebrar', async () => {
  const cloud = loadOsDetalhe({
    fetchImpl: async () => ({
      ok: true,
      status: 200,
      json: async () => ({ modo: 'whatsapp_cloud', sucesso: true }),
    }),
  });
  await cloud.context.enviarWhatsApp();
  assert.equal(cloud.toasts[0].color, 'green');

  const review = loadOsDetalhe({
    fetchImpl: async () => ({
      ok: true,
      status: 200,
      json: async () => ({ requires_manual_review: true, aviso: 'Confira o histórico.' }),
    }),
  });
  await review.context.enviarWhatsApp();
  assert.equal(review.toasts[0].msg, 'Confira o histórico.');

  const badGateway = loadOsDetalhe({
    fetchImpl: async () => ({
      ok: false,
      status: 502,
      json: async () => { throw new SyntaxError('Unexpected token <'); },
    }),
  });
  await badGateway.context.enviarWhatsApp();
  assert.equal(badGateway.toasts[0].color, 'red');
  assert.match(badGateway.toasts[0].msg, /Não foi possível enviar/);
  assert.equal(badGateway.btn.disabled, false);
});

test('os_detalhe remove peças de estoque e avulsas sem onclick inline bloqueado por CSP', async () => {
  const detailTemplate = readFileSync(resolve(__dirname, '../../app/templates/pages/os_detalhe.html'), 'utf8');
  assert.doesNotMatch(detailTemplate, /\sonclick=/i);
  assert.match(detailTemplate, /window\.removerPecaOS/);

  const calls = [];
  const env = loadOsDetalhe({
    fetchImpl: async (url, options) => {
      calls.push({ url, options });
      return { ok: true, status: 200, json: async () => ({}) };
    },
  });

  const avulsaBtn = { disabled: false, dataset: { tipo: 'avulsa' } };
  await env.context.window.removerPecaOS(15, 9, avulsaBtn);
  assert.equal(calls[0].url, '/api/os/15/pecas/9?tipo=avulsa');
  assert.equal(calls[0].options.method, 'DELETE');
  assert.equal(calls[0].options.headers['X-CSRFToken'], 'csrf-os');
  assert.equal(avulsaBtn.disabled, false);
  assert.equal(env.loc.reloaded, 1);

  const stockBtn = { disabled: false, dataset: { tipo: 'estoque' } };
  await env.context.window.removerPecaOS(15, 4, stockBtn);
  assert.equal(calls[1].url, '/api/os/15/pecas/4');
  assert.equal(stockBtn.disabled, false);
});
