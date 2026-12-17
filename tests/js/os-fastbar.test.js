const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const vm = require('node:vm');

const source = readFileSync(resolve(__dirname, '../../app/static/js/pages/os_form.js'), 'utf8').replace(/\r\n/g, '\n');
const template = readFileSync(resolve(__dirname, '../../app/templates/pages/os_form.html'), 'utf8').replace(/\r\n/g, '\n');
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
  assert.match(suggestions, /'Lava e seca'/);
  assert.match(suggestions, /'Ar condicionado'/);
  assert.match(template, /aria-label="Sugestões rápidas de defeito"/);
  assert.match(template, /'Lava e seca'/);
  assert.match(template, /'Ar condicionado'/);
  assert.match(template, /'Editar OS #' ~ os\.codigo_os/);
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

test('fluxos de peças da OS mantêm UTF-8 íntegro, formulário externo com _csrf_token e modos estoque/avulsa/nova', async () => {
  assert.doesNotMatch(source, /peÃ§a|Ã£|Ã©|Ã³/);

  const mainFormClose = template.indexOf('</form>');
  const newPartFormOpen = template.indexOf('<form id="os-peca-nova-form"');
  assert.ok(mainFormClose > 0 && newPartFormOpen > mainFormClose, 'os-peca-nova-form must not be nested inside data-os-form');
  const newPartFormHtml = template.slice(newPartFormOpen, template.indexOf('</form>', newPartFormOpen));
  assert.match(newPartFormHtml, /name="_csrf_token"/);

  let mode = 'nova';
  let submitted = 0;
  const apiCalls = [];
  const toasts = [];
  const novaForm = {
    elements: {
      nome: { value: '' },
      quantidade: { value: '0' },
      custo: { value: '0' },
      lucro: { value: '0' },
      margem: { value: '0' },
      quantidade_os: { value: '' },
      valor_unitario_os: { value: '' },
      link_compra_os: { value: '' },
    },
    requestSubmit() { submitted += 1; },
  };
  const partFields = [
    { dataset: { osPartField: 'estoque' }, hidden: false, classList: { toggle() {} } },
    { dataset: { osPartField: 'avulsa nova' }, hidden: false, classList: { toggle() {} } },
  ];
  const addBtn = { disabled: false, textContent: 'Adicionar peça' };
  const fields = {
    'os-peca-id': { value: '' },
    'os-peca-busca': { value: '', addEventListener() {} },
    'peca-dropdown': { classList: { remove() {}, add() {} } },
    'os-peca-qtd': { value: '3', required: true },
    'os-peca-custo': { value: '40', addEventListener() {} },
    'os-peca-lucro': { value: '25', addEventListener() {} },
    'os-peca-preco-calculado': { textContent: '' },
    'os-peca-nome': { value: 'Cabo flat LVDS', required: true },
    'os-peca-link': { value: 'https://fornecedor.example/cabo' },
    'os-peca-nova-form': novaForm,
  };
  const context = vm.createContext({
    PECAS_DATA: [],
    CLIENTES_DATA: [],
    CHECKLISTS_DATA: [],
    URLSearchParams,
    confirm: () => true,
    location: { reload() {} },
    setInterval: () => 1,
    setTimeout: () => 1,
    clearTimeout: () => {},
    window: {},
    document: {
      getElementById: (id) => fields[id] || null,
      querySelector: (sel) => {
        if (sel === '[name="os-peca-modo"]:checked') return { value: mode };
        if (sel === '[data-action="os-peca-adicionar"]') return addBtn;
        return null;
      },
      querySelectorAll: (sel) => (sel === '[data-os-part-field]' ? partFields : []),
      addEventListener() {},
    },
    apiCall: async (method, url, body) => {
      apiCalls.push({ method, url, body });
      return { ok: true, status: 200, data: {} };
    },
    showToast: (msg, color) => toasts.push({ msg, color }),
  });

  vm.runInContext(source, context, { filename: 'os_form.js' });

  context.atualizarModoPecaOS();
  assert.equal(fields['os-peca-qtd'].required, false);
  assert.equal(fields['os-peca-nome'].required, false);
  assert.equal(addBtn.textContent, 'Cadastrar e adicionar');

  context.atualizarPrecoPecaCalculado();
  assert.equal(fields['os-peca-preco-calculado'].textContent, 'R$ 65,00');

  context.selecionarPeca({ id: 12, nome: 'SSD NVMe', codigo: 'SSD-1', custo: '100.00', preco: '145.50' });
  assert.equal(fields['os-peca-custo'].value, '100.00');
  assert.equal(fields['os-peca-lucro'].value, '45.50');
  assert.equal(fields['os-peca-preco-calculado'].textContent, 'R$ 145,50');

  fields['os-peca-custo'].value = '40';
  fields['os-peca-lucro'].value = '25';
  await context.adicionarPecaOS(42, addBtn);
  assert.equal(submitted, 1);
  assert.equal(novaForm.elements.nome.value, 'Cabo flat LVDS');
  assert.equal(novaForm.elements.quantidade.value, '3');
  assert.equal(novaForm.elements.custo.value, '40');
  assert.equal(novaForm.elements.lucro.value, '25');
  assert.equal(novaForm.elements.quantidade_os.value, '3');
  assert.equal(novaForm.elements.valor_unitario_os.value, '65');
  assert.equal(novaForm.elements.link_compra_os.value, 'https://fornecedor.example/cabo');

  addBtn.disabled = false;
  mode = 'avulsa';
  await context.adicionarPecaOS(42, addBtn);
  assert.equal(apiCalls.length, 1);
  assert.deepEqual(JSON.parse(JSON.stringify(apiCalls[0])), {
    method: 'POST',
    url: '/api/os/42/pecas',
    body: {
      modo: 'avulsa',
      nome: 'Cabo flat LVDS',
      quantidade: 3,
      custo_unitario: 40,
      lucro_unitario: 25,
      link_compra: 'https://fornecedor.example/cabo',
    },
  });
  assert.equal(addBtn.disabled, false);

  await context.removerPecaOS(42, 7, { disabled: false, getAttribute: () => 'avulsa' });
  assert.equal(apiCalls[1].method, 'DELETE');
  assert.equal(apiCalls[1].url, '/api/os/42/pecas/7?tipo=avulsa');
  assert.equal(toasts.length, 0);
});
