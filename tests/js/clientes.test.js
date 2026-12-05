const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const vm = require('node:vm');

function loadClientes({ apiImpl, clients = [] } = {}) {
  const modalCalls = [];
  const toasts = [];
  const saveBtn = { disabled: false };
  const nomeInput = {
    value: 'João',
    focused: 0,
    focus() { this.focused += 1; },
    classList: { add() {}, remove() {} },
    parentElement: {
      _hint: null,
      querySelector() { return this._hint; },
      appendChild(node) { this._hint = node; },
    },
  };
  const form = {
    elements: { nome: nomeInput },
    querySelector: (sel) => (sel.includes('cliente-salvar') ? saveBtn : null),
    querySelectorAll: () => [],
  };
  let reloaded = 0;

  const DJValidators = { validate: () => true };
  const context = vm.createContext({
    CLIENTES_EDITAR: clients,
    DJValidators,
    soDigitos: (v) => String(v || '').replace(/\D/g, ''),
    formatarCPF: (v) => v,
    formatarCNPJ: (v) => v,
    formatarTelefone: (v) => v,
    formatarCEP: (v) => v,
    document: {
      getElementById: (id) => (id === 'cliente-form' ? form : null),
      querySelector: () => ({ content: 'csrf-cli' }),
      createElement: () => ({ className: '', textContent: '', classList: { remove() {} } }),
      addEventListener() {},
    },
    window: {
      location: { search: '', reload: () => { reloaded += 1; } },
      DJValidators,
    },
    openModal: (title, html) => modalCalls.push({ title, html }),
    showToast: (msg, color) => toasts.push({ msg, color }),
    apiCall: apiImpl || (async () => ({ ok: true, data: { success: true } })),
  });

  const file = resolve(__dirname, '../../app/static/js/pages/clientes.js');
  vm.runInContext(readFileSync(file, 'utf8'), context, { filename: file });
  return { context, modalCalls, toasts, saveBtn, nomeInput, getReloaded: () => reloaded };
}

test('clientes.js escapa HTML no modal de edição e reabilita botão salvar após erro', async () => {
  const env = loadClientes({
    clients: [{ id: 5, nome: 'Maria "<img src=x>', endereco: "Rua '1' & 2", ativo: true }],
    apiImpl: async () => ({ ok: false, status: 400, data: { field: 'nome', message: 'Nome inválido.' } }),
  });

  env.context.abrirModalEditarCliente(5);
  assert.equal(env.modalCalls.length, 1);
  assert.doesNotMatch(env.modalCalls[0].html, /<img src=x>/);
  assert.match(env.modalCalls[0].html, /&quot;&lt;img src=x&gt;/);

  await env.context.salvarCliente(5);
  assert.equal(env.saveBtn.disabled, false);
  assert.equal(env.nomeInput.focused, 1);
  assert.equal(env.nomeInput.parentElement._hint.textContent, 'Nome inválido.');
  assert.equal(env.getReloaded(), 0);
});
