const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const vm = require('node:vm');

function makeEl(extra = {}) {
  const attrs = new Map();
  const listeners = {};
  return {
    type: 'password',
    textContent: '',
    hidden: true,
    disabled: false,
    focused: 0,
    focus() { this.focused += 1; },
    setAttribute: (k, v) => attrs.set(k, String(v)),
    getAttribute: (k) => (attrs.has(k) ? attrs.get(k) : null),
    removeAttribute: (k) => attrs.delete(k),
    addEventListener: (t, fn) => { (listeners[t] = listeners[t] || []).push(fn); },
    trigger: (t, ev = {}) => (listeners[t] || []).forEach((fn) => fn(ev)),
    ...extra,
  };
}

test('login.js alterna visibilidade da senha, exibe Caps Lock e restaura botão ao voltar do bfcache', () => {
  const form = makeEl();
  const password = makeEl({ type: 'password' });
  const toggle = makeEl({ textContent: 'Mostrar' });
  const caps = makeEl({ hidden: true });
  const submit = makeEl({ textContent: 'Entrar' });
  const docListeners = {};
  const winListeners = {};

  const context = vm.createContext({
    document: {
      getElementById: (id) => ({
        'login-form': form,
        senha: password,
        'toggle-password': toggle,
        'caps-lock-status': caps,
        'login-submit': submit,
      }[id] || null),
      addEventListener: (t, fn) => { (docListeners[t] = docListeners[t] || []).push(fn); },
    },
    window: {
      addEventListener: (t, fn) => { (winListeners[t] = winListeners[t] || []).push(fn); },
    },
  });
  const file = resolve(__dirname, '../../app/static/js/pages/login.js');
  vm.runInContext(readFileSync(file, 'utf8'), context, { filename: file });
  docListeners.DOMContentLoaded.forEach((fn) => fn());

  toggle.trigger('click');
  assert.equal(password.type, 'text');
  assert.equal(toggle.textContent, 'Ocultar');
  assert.equal(toggle.getAttribute('aria-pressed'), 'true');
  assert.equal(password.focused, 1);

  password.trigger('keydown', { getModifierState: (k) => k === 'CapsLock' });
  assert.equal(caps.hidden, false);
  password.trigger('blur');
  assert.equal(caps.hidden, true);

  form.trigger('submit');
  assert.equal(form.getAttribute('aria-busy'), 'true');
  assert.equal(submit.disabled, true);
  assert.equal(submit.textContent, 'Entrando...');

  winListeners.pageshow.forEach((fn) => fn({ persisted: true }));
  assert.equal(form.getAttribute('aria-busy'), null);
  assert.equal(submit.disabled, false);
  assert.equal(submit.textContent, 'Entrar');
});
