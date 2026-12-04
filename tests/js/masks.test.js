const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const vm = require('node:vm');

function loadMasks() {
  const listeners = {};
  const currencyEls = [];
  const context = vm.createContext({
    document: {
      body: {},
      addEventListener(type, fn) {
        listeners[type] = listeners[type] || [];
        listeners[type].push(fn);
      },
      querySelectorAll(selector) {
        return selector === '.mask-currency' ? currencyEls : [];
      },
    },
    MutationObserver: class {
      observe() {}
    },
  });
  const file = resolve(__dirname, '../../app/static/js/masks.js');
  vm.runInContext(readFileSync(file, 'utf8'), context, { filename: file });
  return { context, listeners, currencyEls };
}

function makeInput(value, classes, selectionStart = value.length) {
  let range = null;
  return {
    value,
    selectionStart,
    classList: { contains: (cls) => classes.includes(cls) },
    setSelectionRange(start, end) { range = [start, end]; },
    get range() { return range; },
  };
}

test('formatadores de CPF, CNPJ, CPF/CNPJ, CEP e telefone', () => {
  const { context } = loadMasks();
  assert.equal(context.soDigitos('12a.34b-5'), '12345');
  assert.equal(context.soDigitos(null), '');
  assert.equal(context.formatarCPF('12345678901'), '123.456.789-01');
  assert.equal(context.formatarCNPJ('12345678000199'), '12.345.678/0001-99');
  assert.equal(context.formatarCpfCnpj('12345678901'), '123.456.789-01');
  assert.equal(context.formatarCpfCnpj('12345678000199'), '12.345.678/0001-99');
  assert.equal(context.formatarCEP('89010123'), '89010-123');
  assert.equal(context.formatarTelefone('4733221100'), '(47) 3322-1100');
  assert.equal(context.formatarTelefone('47999887766'), '(47) 99988-7766');
});

test('aplicarMascara cobre inteiros, decimais, moeda e reposicionamento seguro do cursor', () => {
  const { context } = loadMasks();

  const intEl = makeInput('12a34567890123', ['mask-int']);
  context.aplicarMascara(intEl);
  assert.equal(intEl.value, '123456789');

  const decEl = makeInput('12.3.4a5', ['mask-decimal']);
  context.aplicarMascara(decEl);
  assert.equal(decEl.value, '12.345');

  const curEl = makeInput('123456', ['mask-currency']);
  context.aplicarMascara(curEl);
  assert.match(curEl.value, /^R\$ 1\.?234,56$/);

  const emptyCur = makeInput('abc', ['mask-currency']);
  context.aplicarMascara(emptyCur);
  assert.equal(emptyCur.value, '');

  const noCursor = makeInput('89010123', ['mask-cep'], null);
  context.aplicarMascara(noCursor);
  assert.equal(noCursor.value, '89010-123');
  assert.equal(noCursor.range, null);
});

test('campos moeda expõem _getRawValue após DOMContentLoaded', () => {
  const { listeners, currencyEls } = loadMasks();
  const el = makeInput('R$ 150,75', ['mask-currency']);
  currencyEls.push(el);
  listeners.DOMContentLoaded.forEach((fn) => fn());
  assert.equal(typeof el._getRawValue, 'function');
  assert.equal(el._getRawValue(), 150.75);
  el.value = '';
  assert.equal(el._getRawValue(), 0);
});
