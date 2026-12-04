const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const vm = require('node:vm');

function loadPwa({ storageThrows = false, tourOpen = false } = {}) {
  const store = new Map();
  const winListeners = {};
  const docListeners = {};
  const timers = [];
  const promptEl = { hidden: true };
  const primaryBtn = { textContent: '', _fn: null, addEventListener(_t, fn) { this._fn = fn; } };
  const closeBtn = { _fn: null, addEventListener(_t, fn) { this._fn = fn; } };
  const helpEl = { hidden: true, innerHTML: '', textContent: '' };
  const textEl = { textContent: '' };
  const tourEl = { open: tourOpen };

  const localStorage = {
    getItem(k) {
      if (storageThrows) throw new Error('SecurityError');
      return store.has(k) ? store.get(k) : null;
    },
    setItem(k, v) {
      if (storageThrows) throw new Error('SecurityError');
      store.set(k, String(v));
    },
  };

  const context = vm.createContext({
    localStorage,
    navigator: { userAgent: 'Mozilla/5.0 (Windows NT 10.0)', platform: 'Win32', maxTouchPoints: 0 },
    window: {
      navigator: { userAgent: 'Mozilla/5.0 (Windows NT 10.0)', standalone: false },
      location: { hostname: 'localhost' },
      isSecureContext: true,
      matchMedia: () => ({ matches: false }),
      addEventListener: (t, fn) => { (winListeners[t] = winListeners[t] || []).push(fn); },
      setTimeout: (fn, ms) => { timers.push({ fn, ms }); return 1; },
    },
    document: {
      getElementById: (id) => ({
        'pwa-install': promptEl,
        'pwa-install-primary': primaryBtn,
        'pwa-install-close': closeBtn,
        'pwa-install-help': helpEl,
        'pwa-install-text': textEl,
        'zokyo-product-tour': tourEl,
      }[id] || null),
      addEventListener: (t, fn) => { (docListeners[t] = docListeners[t] || []).push(fn); },
    },
  });

  const file = resolve(__dirname, '../../app/static/js/pwa-install.js');
  vm.runInContext(readFileSync(file, 'utf8'), context, { filename: file });
  docListeners.DOMContentLoaded.forEach((fn) => fn());
  return { promptEl, primaryBtn, closeBtn, helpEl, tourEl, winListeners, timers, store };
}

test('pwa-install.js suprime banner enquanto tour está aberto e sobrevive a localStorage bloqueado', () => {
  const blocked = loadPwa({ storageThrows: true, tourOpen: true });
  assert.doesNotThrow(() => blocked.timers.forEach((t) => t.fn()));
  assert.equal(blocked.promptEl.hidden, true);

  blocked.tourEl.open = false;
  blocked.timers.forEach((t) => t.fn());
  assert.equal(blocked.promptEl.hidden, false);
  assert.equal(blocked.primaryBtn.textContent, 'Entendi');
});

test('pwa-install.js persiste dispensa e aceita instalação nativa', async () => {
  const dismissEnv = loadPwa();
  dismissEnv.timers.forEach((t) => t.fn());
  assert.equal(dismissEnv.promptEl.hidden, false);
  dismissEnv.closeBtn._fn();
  assert.equal(dismissEnv.promptEl.hidden, true);
  assert.equal(dismissEnv.store.get('zokyo:pwa:v4:dismissed'), '1');

  const env = loadPwa();
  let prompted = 0;
  env.winListeners.beforeinstallprompt.forEach((fn) => fn({
    preventDefault() {},
    prompt() { prompted += 1; },
    userChoice: Promise.resolve({ outcome: 'accepted' }),
  }));
  assert.equal(env.promptEl.hidden, false);
  assert.equal(env.primaryBtn.textContent, 'Instalar agora');

  env.primaryBtn._fn();
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(prompted, 1);
  assert.equal(env.promptEl.hidden, true);
  assert.equal(env.store.get('zokyo:pwa:v3:installed'), '1');
});
