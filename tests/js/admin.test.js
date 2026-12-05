const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const vm = require('node:vm');

function makeInput(value = '') {
  const listeners = {};
  return {
    value,
    checked: false,
    disabled: false,
    textContent: '',
    addEventListener(type, fn) { (listeners[type] = listeners[type] || []).push(fn); },
    trigger(type) { (listeners[type] || []).forEach((fn) => fn()); },
  };
}

test('admin.js normaliza subdomínio sem acentos e calcula prévia de hospedagem do plano', () => {
  const name = makeInput('Assistência São José!');
  const slug = makeInput('');
  const preview = makeInput('');
  const companyForm = {
    dataset: { baseDomain: 'tamanini.dev.br' },
    querySelector: (sel) => ({
      '[data-company-name]': name,
      '[data-company-slug]': slug,
      '[data-domain-preview]': preview,
    }[sel] || null),
  };

  const select = {
    value: '1',
    selectedIndex: 1,
    options: [
      { dataset: { planPrice: '0', hostingPercent: '0' } },
      { dataset: { planPrice: '100', hostingPercent: '20' } },
    ],
    _listeners: {},
    addEventListener(type, fn) { (this._listeners[type] = this._listeners[type] || []).push(fn); },
    trigger(type) { (this._listeners[type] || []).forEach((fn) => fn()); },
  };
  const checkbox = makeInput('');
  const summary = makeInput('');
  const hostingContainer = {
    closest: () => ({ querySelector: (sel) => (sel === '[data-plan-select]' ? select : null) }),
    querySelector: (sel) => ({
      '[data-hosting-checkbox]': checkbox,
      '[data-hosting-summary]': summary,
    }[sel] || null),
  };

  const context = vm.createContext({
    document: {
      querySelector: (sel) => (sel === '[data-company-form]' ? companyForm : null),
      querySelectorAll: (sel) => (sel === '[data-hosting-plan-form]' ? [hostingContainer] : []),
    },
  });
  const file = resolve(__dirname, '../../app/static/js/admin.js');
  vm.runInContext(readFileSync(file, 'utf8'), context, { filename: file });

  assert.equal(preview.textContent, 'assistencia-sao-jose.tamanini.dev.br');
  slug.value = '  DJ Tech 2026  ';
  slug.trigger('input');
  assert.equal(preview.textContent, 'dj-tech-2026.tamanini.dev.br');

  assert.match(summary.textContent, /Disponível por \+20%/);
  assert.match(summary.textContent, /120,00/);
  checkbox.checked = true;
  checkbox.trigger('change');
  assert.match(summary.textContent, /Hospedagem selecionada: \+20%/);

  select.value = '';
  select.selectedIndex = 0;
  select.trigger('change');
  assert.equal(checkbox.disabled, true);
  assert.equal(checkbox.checked, false);
});
