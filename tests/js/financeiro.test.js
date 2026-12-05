const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const vm = require('node:vm');

function loadFinanceiro({ search = '', csrf = 'tok-"<x>' } = {}) {
  const listeners = {};
  const modals = [];
  const context = vm.createContext({
    URLSearchParams,
    document: {
      querySelector: (sel) => (sel === 'meta[name="csrf-token"]' ? { content: csrf } : null),
      addEventListener: (type, fn) => {
        (listeners[type] = listeners[type] || []).push(fn);
      },
    },
    window: { location: { search } },
    openModal: (title, html) => modals.push({ title, html }),
  });

  const file = resolve(__dirname, '../../app/static/js/pages/financeiro.js');
  vm.runInContext(readFileSync(file, 'utf8'), context, { filename: file });
  return { context, listeners, modals };
}

test('financeiro.js usa data local YYYY-MM-DD, escapa CSRF e abre modal via ?novo=1', () => {
  const env = loadFinanceiro({ search: '?novo=1' });
  const lateLocal = new Date(2026, 10, 29, 23, 30, 0);
  assert.equal(env.context.hojeLocalISO(lateLocal), '2026-11-29');

  env.listeners.DOMContentLoaded.forEach((fn) => fn());
  assert.equal(env.modals.length, 1);
  assert.equal(env.modals[0].title, 'Receber ou pagar');
  assert.match(env.modals[0].html, /value="tok-&quot;&lt;x&gt;"/);
  assert.match(env.modals[0].html, /inputmode="decimal"/);
  assert.doesNotMatch(env.modals[0].html, /value="tok-"<x>"/);
});
