const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const vm = require('node:vm');

function makeClassList() {
  const set = new Set();
  return {
    add: (...c) => c.forEach((x) => set.add(x)),
    remove: (...c) => c.forEach((x) => set.delete(x)),
    contains: (x) => set.has(x),
  };
}

function loadUi({ withModal = true, fetchImpl = null, csrf = 'tok-123' } = {}) {
  const attrs = new Map();
  const focused = [];
  const toasts = [];
  const primaryInput = { focus: () => focused.push('primary') };
  const returnTrigger = { isConnected: true, focus: () => focused.push('trigger') };
  const titleEl = { textContent: '' };
  const bodyEl = { innerHTML: '' };
  const modalBox = { focus: () => focused.push('box') };
  const modalEl = {
    inert: true,
    classList: makeClassList(),
    setAttribute: (k, v) => attrs.set(k, v),
    getAttribute: (k) => attrs.get(k),
    querySelector: (sel) => (sel.includes('#m-body') ? primaryInput : modalBox),
    addEventListener() {},
  };

  const bodyClassList = makeClassList();
  const context = vm.createContext({
    document: {
      activeElement: returnTrigger,
      body: {
        classList: bodyClassList,
        appendChild: (node) => toasts.push(node),
      },
      getElementById: (id) => {
        if (!withModal && (id === 'modal' || id === 'm-title' || id === 'm-body')) return null;
        if (id === 'modal') return modalEl;
        if (id === 'm-title') return titleEl;
        if (id === 'm-body') return bodyEl;
        return null;
      },
      querySelector: (sel) => (sel === 'meta[name="csrf-token"]' ? { content: csrf } : null),
      querySelectorAll: () => [],
      createElement: () => {
        const elAttrs = {};
        return {
          className: '',
          textContent: '',
          removed: false,
          setAttribute: (k, v) => { elAttrs[k] = v; },
          getAttribute: (k) => elAttrs[k],
          remove() { this.removed = true; },
        };
      },
      addEventListener() {},
    },
    requestAnimationFrame: (fn) => fn(),
    setTimeout: (fn) => { fn(); return 1; },
    fetch: fetchImpl || (async () => ({ ok: true, status: 200, json: async () => ({ ok: true }) })),
  });
  const file = resolve(__dirname, '../../app/static/js/ui.js');
  vm.runInContext(readFileSync(file, 'utf8'), context, { filename: file });
  return { context, modalEl, titleEl, bodyEl, bodyClassList, focused, toasts, attrs };
}

test('openModal e closeModal gerenciam aria-hidden, inert, trava do body e retorno de foco', () => {
  const { context, modalEl, titleEl, bodyEl, bodyClassList, focused, attrs } = loadUi();
  context.openModal('Editar item', '<input type="text">');
  assert.equal(titleEl.textContent, 'Editar item');
  assert.equal(bodyEl.innerHTML, '<input type="text">');
  assert.equal(modalEl.inert, false);
  assert.equal(modalEl.classList.contains('show'), true);
  assert.equal(attrs.get('aria-hidden'), 'false');
  assert.equal(bodyClassList.contains('body-lock'), true);
  assert.deepEqual(focused, ['primary']);

  context.closeModal();
  assert.equal(modalEl.inert, true);
  assert.equal(modalEl.classList.contains('show'), false);
  assert.equal(attrs.get('aria-hidden'), 'true');
  assert.equal(bodyEl.innerHTML, '');
  assert.equal(bodyClassList.contains('body-lock'), false);
  assert.deepEqual(focused, ['primary', 'trigger']);
});

test('openModal e closeModal não falham em páginas sem elemento #modal', () => {
  const { context } = loadUi({ withModal: false });
  assert.doesNotThrow(() => context.openModal('Teste', '<p>ok</p>'));
  assert.doesNotThrow(() => context.closeModal());
});

test('showToast valida cor permitida e define role/aria-live adequados', () => {
  const { context, toasts } = loadUi();
  context.showToast('Falhou', 'red');
  context.showToast('Aviso', 'cor-invalida');
  assert.equal(toasts.length, 2);
  assert.equal(toasts[0].className, 'toast toast-red');
  assert.equal(toasts[0].getAttribute('role'), 'alert');
  assert.equal(toasts[0].getAttribute('aria-live'), 'assertive');
  assert.equal(toasts[1].className, 'toast toast-blue');
  assert.equal(toasts[1].getAttribute('role'), 'status');
  assert.equal(toasts[1].getAttribute('aria-live'), 'polite');
});

test('apiCall envia CSRF e trata falha de rede sem lançar exceção não capturada', async () => {
  let receivedOpts = null;
  const okEnv = loadUi({
    csrf: 'csrf-xyz',
    fetchImpl: async (_url, opts) => {
      receivedOpts = opts;
      return { ok: true, status: 201, json: async () => ({ id: 42 }) };
    },
  });
  const okRes = await okEnv.context.apiCall('POST', '/api/itens', { nome: 'Tela' });
  assert.equal(receivedOpts.headers['X-CSRFToken'], 'csrf-xyz');
  assert.equal(okRes.ok, true);
  assert.equal(okRes.status, 201);
  assert.deepEqual(okRes.data, { id: 42 });

  const failEnv = loadUi({
    fetchImpl: async () => { throw new Error('offline'); },
  });
  const failRes = await failEnv.context.apiCall('GET', '/api/itens');
  assert.equal(failRes.ok, false);
  assert.equal(failRes.status, 0);
  assert.match(failRes.data.erro, /conexão/i);
});
