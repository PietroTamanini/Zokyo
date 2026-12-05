const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const vm = require('node:vm');

function makeField(value = '') {
  const classes = new Set();
  const events = [];
  return {
    value,
    focused: 0,
    focus() { this.focused += 1; },
    classList: {
      add: (c) => classes.add(c),
      remove: (c) => classes.delete(c),
      contains: (c) => classes.has(c),
    },
    dispatchEvent: (ev) => events.push(ev.type),
    events,
  };
}

function loadViaCep(fetchImpl) {
  const toasts = [];
  const icon = { className: 'cep-status', innerHTML: '', textContent: '', title: '' };
  const wrapper = {
    classList: { add() {} },
    querySelector: () => icon,
    appendChild() {},
  };
  const logradouro = makeField('');
  const cidade = makeField('Cidade já digitada');
  const uf = makeField('');
  const form = {
    querySelector: (sel) => ({
      '[name=endereco]': logradouro,
      '[name=cidade]': cidade,
      '[name=uf]': uf,
    }[sel] || null),
  };
  const cepEl = {
    parentElement: wrapper,
    dataset: { fillLogradouro: '[name=endereco]', fillCidade: '[name=cidade]', fillUf: '[name=uf]' },
    classList: { add() {}, remove() {} },
    closest: (sel) => (sel === 'form' ? form : null),
  };

  const context = vm.createContext({
    document: {
      addEventListener() {},
      createElement: () => icon,
      querySelector: () => null,
    },
    Event: class { constructor(type) { this.type = type; } },
    AbortSignal: { timeout: () => ({}) },
    setTimeout: () => 1,
    clearTimeout() {},
    showToast: (msg, color) => toasts.push({ msg, color }),
    fetch: fetchImpl,
  });
  const file = resolve(__dirname, '../../app/static/js/viacep.js');
  vm.runInContext(`${readFileSync(file, 'utf8')}\nglobalThis.__viaCep = ViaCEP;`, context, { filename: file });
  return { viaCep: context.__viaCep, cepEl, logradouro, cidade, uf, toasts, icon };
}

test('ViaCEP preenche campos vazios sem sobrescrever preenchidos e trata CEP inexistente/timeout', async () => {
  const okEnv = loadViaCep(async () => ({
    ok: true,
    json: async () => ({ logradouro: 'Rua das Flores', bairro: 'Centro', localidade: 'Joinville', uf: 'sc' }),
  }));
  await okEnv.viaCep.buscar(okEnv.cepEl, '89201000');
  assert.equal(okEnv.logradouro.value, 'Rua das Flores, Centro');
  assert.equal(okEnv.cidade.value, 'Cidade já digitada');
  assert.equal(okEnv.uf.value, 'SC');

  const notFound = loadViaCep(async () => ({ ok: true, json: async () => ({ erro: true }) }));
  await notFound.viaCep.buscar(notFound.cepEl, '99999999');
  assert.match(notFound.toasts[0].msg, /99999-999 não encontrado/);

  const timeoutEnv = loadViaCep(async () => {
    const err = new Error('timeout');
    err.name = 'TimeoutError';
    throw err;
  });
  await timeoutEnv.viaCep.buscar(timeoutEnv.cepEl, '89201000');
  assert.match(timeoutEnv.toasts[0].msg, /Tempo esgotado/);
});
