const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const vm = require('node:vm');

const source = readFileSync(resolve(__dirname, '../../app/static/js/pages/os_form.js'), 'utf8');
const template = readFileSync(resolve(__dirname, '../../app/templates/pages/os_form.html'), 'utf8');
const start = source.indexOf('function navigateToFastbarStep(');
const end = source.indexOf('\n}\n', start) + 2;
assert.ok(start >= 0 && end > start, 'fastbar navigation function must exist');
const navigationFunction = source.slice(start, end);

function navigate({ target = '#os-step-cliente', reducedMotion = true } = {}) {
  const calls = { selectors: [], scroll: [], focused: 0, queries: 0 };
  const field = { focus: options => { calls.focused += 1; calls.focusOptions = options; } };
  const section = {
    scrollIntoView: options => calls.scroll.push(options),
    querySelector: selector => { calls.selectors.push(selector); return field; },
  };
  const button = { getAttribute: () => target };
  const context = vm.createContext({
    window: { matchMedia: () => ({ matches: reducedMotion }) },
    document: { querySelector: selector => { calls.queries += 1; calls.target = selector; return section; } },
    button,
  });
  vm.runInContext(`${navigationFunction}\nnavigateToFastbarStep(button);`, context);
  return calls;
}

test('fastbar rola com movimento reduzido e foca campo visível sem mover a tela de novo', () => {
  const calls = navigate();
  assert.equal(calls.target, '#os-step-cliente');
  assert.equal(calls.scroll.length, 1);
  assert.equal(calls.scroll[0].behavior, 'auto');
  assert.equal(calls.scroll[0].block, 'start');
  assert.match(calls.selectors[0], /input:not\(\[type="hidden"\]\)/);
  assert.equal(calls.focused, 1);
  assert.equal(calls.focusOptions.preventScroll, true);
});

test('fastbar mantém rolagem suave quando movimento reduzido não está ativo', () => {
  const calls = navigate({ reducedMotion: false });
  assert.equal(calls.scroll.length, 1);
  assert.equal(calls.scroll[0].behavior, 'smooth');
  assert.equal(calls.scroll[0].block, 'start');
});

test('fastbar ignora botão sem seção de destino', () => {
  const calls = navigate({ target: null });
  assert.equal(calls.queries, 0);
  assert.equal(calls.focused, 0);
});

test('sugestões de defeito usam ortografia portuguesa e rótulo acessível acentuado', () => {
  const suggestions = source.match(/const DEFECT_SUGGESTIONS = \{([\s\S]*?)\n\};/)?.[1];
  assert.ok(suggestions, 'defect suggestions must exist');
  assert.doesNotMatch(suggestions, /\bNao\b|\brapido\b|\baudio\b|\bvideo\b|\bconexao\b|\bImpressao\b|\bTouch\b/);
  assert.match(suggestions, /'Não liga'/);
  assert.match(suggestions, /'Bateria descarrega rápido'/);
  assert.match(template, /aria-label="Sugestões rápidas de defeito"/);
});

test('os_form.js trata falha de rede em fetchJson, recalcula total e reabilita botão de cliente rápido', async () => {
  const saveBtn = { disabled: false };
  const nomeInput = {
    value: 'Ana',
    focused: 0,
    focus() { this.focused += 1; },
    classList: { add() {}, remove() {} },
    parentElement: {
      _hint: null,
      querySelector() { return this._hint; },
      appendChild(node) { this._hint = node; },
    },
  };
  const quickForm = {
    elements: { nome: nomeInput },
    querySelector: (sel) => (sel.includes('quick-client-save') ? saveBtn : null),
    querySelectorAll: () => [],
  };
  const totalDisplay = { textContent: '' };
  const fields = {
    'f-mo': { value: '150.5' },
    'f-vp': { value: '49.5' },
    'f-dc': { value: '20' },
    'total-display': totalDisplay,
    'quick-client-form': quickForm,
  };
  const context = vm.createContext({
    PECAS_DATA: [],
    CLIENTES_DATA: [],
    CHECKLISTS_DATA: [],
    URLSearchParams,
    fetch: async () => { throw new Error('offline'); },
    setInterval: () => 1,
    setTimeout: () => 1,
    clearTimeout: () => {},
    window: { DJValidators: { validate: () => true } },
    document: {
      getElementById: (id) => fields[id] || null,
      querySelector: () => null,
      querySelectorAll: () => [],
      createElement: () => ({ className: '', textContent: '', classList: { remove() {} } }),
      addEventListener() {},
    },
    apiCall: async () => ({ ok: false, status: 400, data: { field: 'nome', message: 'Nome já existe.' } }),
    showToast() {},
    closeModal() {},
  });

  vm.runInContext(source, context, { filename: 'os_form.js' });
  const fallback = await context.fetchJson('/api/clientes?q=ana');
  assert.deepEqual(Array.from(fallback), []);

  context.calcTotal();
  assert.equal(totalDisplay.textContent, 'R$ 180,00');

  await context.salvarClienteRapido();
  assert.equal(saveBtn.disabled, false);
  assert.equal(nomeInput.focused, 1);
  assert.equal(nomeInput.parentElement._hint.textContent, 'Nome já existe.');
});
