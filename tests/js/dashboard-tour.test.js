const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const vm = require('node:vm');

function makeNode(extra = {}) {
  const classes = new Set(extra.initialClasses || []);
  const attrs = new Map(Object.entries(extra.initialAttrs || {}));
  const listeners = {};
  const scrolls = [];
  const children = [];
  let text = extra.textContent !== undefined ? String(extra.textContent) : '';
  const base = {
    get textContent() { return text; },
    set textContent(v) { text = String(v ?? ''); if (text === '') children.length = 0; },
    className: '',
    hidden: false,
    disabled: false,
    href: '',
    value: 0,
    max: 0,
    dataset: {},
    children,
    classList: {
      add: (...cs) => cs.forEach((c) => classes.add(c)),
      remove: (...cs) => cs.forEach((c) => classes.delete(c)),
      contains: (c) => classes.has(c),
    },
    setAttribute: (k, v) => attrs.set(k, String(v)),
    getAttribute: (k) => (attrs.has(k) ? attrs.get(k) : null),
    removeAttribute: (k) => attrs.delete(k),
    appendChild: (child) => { children.push(child); return child; },
    scrollIntoView: (opts) => scrolls.push(opts),
    addEventListener: (type, fn) => { (listeners[type] = listeners[type] || []).push(fn); },
    trigger: (type, ev = {}) => (listeners[type] || []).forEach((fn) => fn(ev)),
    scrolls,
  };
  const rest = { ...extra };
  delete rest.textContent;
  delete rest.initialClasses;
  delete rest.initialAttrs;
  return Object.assign(base, rest);
}

const ALL_TOUR_SELECTORS = [
  '.sidebar-search',
  '[data-tour-target="start"]',
  '[data-tour-target="priorities"]',
  '[data-tour-target="overview"]',
  '[data-nav-module="atendimento"]',
  '[data-nav-module="agenda"]',
  '[data-nav-module="oficina"]',
  '[data-nav-module="financeiro"]',
  '[data-nav-module="documentos"]',
  '[data-nav-module="administracao"]',
  '.dashboard-help',
];

function loadTour({
  presentSelectors = ['[data-tour-target="start"]', '[data-nav-module="atendimento"]', '.dashboard-help'],
  reducedMotion = true,
  innerWidth = 1280,
  innerHeight = 900,
  sidebarCollapsed = false,
  start = '1',
} = {}) {
  const targets = new Map();
  const atendimentoToggle = makeNode({ initialAttrs: { 'aria-expanded': 'false' }, getBoundingClientRect: () => ({ left: 16, top: 120, right: 240, bottom: 154, width: 224, height: 34 }) });
  const atendimentoPanel = makeNode({ hidden: true });
  const modules = [];
  let kanbanEntry = null;

  for (const sel of presentSelectors) {
    const key = sel.match(/^\[data-nav-module="([^"]+)"\]$/)?.[1];
    if (key) {
      const label = makeNode({ textContent: key === 'atendimento' ? 'Ordens de Serviço' : `Tela de ${key}` });
      const heading = makeNode({ textContent: key === 'atendimento' ? 'Ordens de serviço' : `Grupo de ${key}`, initialClasses: ['nav-sublabel'] });
      const entry = makeNode({
        dataset: { tourDescription: `Como usar ${label.textContent}. Abra a tela. Confira os dados.` },
        href: key === 'atendimento' ? '/os' : `/${key}`,
        querySelector: () => label,
        getBoundingClientRect: () => ({ left: 16, top: 210, right: 240, bottom: 246, width: 224, height: 36 }),
      });
      const toggle = key === 'atendimento' ? atendimentoToggle : makeNode({ initialAttrs: { 'aria-expanded': 'true' } });
      const panel = key === 'atendimento' ? atendimentoPanel : makeNode();
      panel.appendChild(heading);
      panel.appendChild(entry);
      if (key === 'atendimento') {
        const kanbanLabel = makeNode({ textContent: 'Kanban de OS' });
        kanbanEntry = makeNode({
          dataset: { tourDescription: 'Veja as ordens em colunas. Arraste ou filtre por etapa.' },
          href: '/os/kanban',
          querySelector: () => kanbanLabel,
          getBoundingClientRect: () => ({ left: 16, top: 252, right: 240, bottom: 288, width: 224, height: 36 }),
        });
        panel.appendChild(kanbanEntry);
      }
      const module = makeNode({
        dataset: { navModule: key, tourDescription: `Resumo de ${key}` },
        querySelector: (childSel) => (
          childSel === '.nav-group-toggle' ? toggle
            : childSel === '.nav-module-links' ? panel
              : childSel === '.nav-group-toggle span' ? makeNode({ textContent: key }) : null
        ),
        getBoundingClientRect: () => ({ left: 12, top: 180, right: 244, bottom: 320, width: 232, height: 140 }),
      });
      targets.set(sel, module);
      modules.push(module);
    } else if (sel === '[data-tour-target="priorities"]') {
      targets.set(sel, makeNode({
        getBoundingClientRect: () => ({ left: 280, top: 560, right: 1220, bottom: 720, width: 940, height: 160 }),
      }));
    } else {
      targets.set(sel, makeNode({
        getBoundingClientRect: () => ({ left: 40, top: 100, right: 260, bottom: 180, width: 220, height: 80 }),
      }));
    }
  }
  const hamburger = makeNode({
    getBoundingClientRect: () => ({ left: 16, top: 16, right: 52, bottom: 52, width: 36, height: 36 }),
  });
  targets.set('.hamburger', hamburger);

  const openDetails = makeNode({ initialAttrs: { open: '' } });
  const docListeners = {};
  const fetchCalls = [];
  let shown = 0;
  const dialog = makeNode({
    open: false,
    dataset: {
      start,
      helpUrl: '/ajuda',
      osUrl: '/os',
      osNovaUrl: '/os/nova',
    },
    showModal() { shown += 1; this.open = true; },
    focus() {},
  });
  const body = makeNode({ initialClasses: sidebarCollapsed ? ['sidebar-collapsed'] : [] });
  const sidebar = makeNode({ inert: innerWidth <= 900 });
  const els = {
    'zokyo-product-tour': dialog,
    'tour-badge': makeNode(),
    'tour-title': makeNode(),
    'tour-copy': makeNode(),
    'tour-submodules': makeNode({ hidden: true, initialAttrs: { hidden: '' } }),
    'tour-highlights': makeNode({ hidden: true, initialAttrs: { hidden: '' } }),
    'tour-screen-detail': makeNode({ hidden: true, initialAttrs: { hidden: '' } }),
    'tour-screen-title': makeNode(),
    'tour-screen-summary': makeNode(),
    'tour-screen-link': makeNode({ hidden: true, initialAttrs: { hidden: '' } }),
    'tour-screen-link-label': makeNode(),
    'tour-howto': makeNode({ hidden: true, initialAttrs: { hidden: '' } }),
    'tour-tip': makeNode({ hidden: true, initialAttrs: { hidden: '' } }),
    'tour-count': makeNode(),
    'tour-jump': makeNode(),
    'tour-progress-bar': makeNode(),
    'tour-link': makeNode({ hidden: true, initialAttrs: { hidden: '' } }),
    'tour-link-label': makeNode(),
    'tour-back': makeNode(),
    'tour-next': makeNode(),
    'tour-finish': makeNode({ hidden: true, initialAttrs: { hidden: '' } }),
    'tour-preference-form': makeNode({ action: '/tour/pref' }),
    'tour-spotlight': makeNode({ hidden: true, initialAttrs: { hidden: '' } }),
    'tour-spotlight-hole': makeNode(),
    'tour-spotlight-ring': makeNode(),
    sidebar,
  };

  const context = vm.createContext({
    document: {
      body,
      getElementById: (id) => els[id] || null,
      querySelector: (sel) => targets.get(sel) || null,
      querySelectorAll: (sel) => (
        sel.startsWith('#sidebar') ? modules : sel.includes('dashboard-help') ? [openDetails] : []
      ),
      createElement: (tag) => makeNode({ tagName: String(tag || '').toUpperCase() }),
      addEventListener: (type, fn) => { (docListeners[type] = docListeners[type] || []).push(fn); },
    },
    window: {
      innerWidth,
      innerHeight,
      matchMedia: () => ({ matches: reducedMotion }),
      location: { assign() {} },
    },
    FormData: class {},
    fetch: async (url, opts) => { fetchCalls.push({ url, opts }); return { ok: true }; },
  });
  const file = resolve(__dirname, '../../app/static/js/pages/dashboard-tour.js');
  vm.runInContext(readFileSync(file, 'utf8'), context, { filename: file });
  return {
    els, targets, dialog, body, atendimentoToggle, atendimentoPanel, kanbanEntry,
    hamburger, openDetails, docListeners, fetchCalls, getShown: () => shown,
  };
}

function collectOptions(selectNode) {
  const out = [];
  for (const child of selectNode.children) {
    if (child.tagName === 'OPTGROUP') out.push(...child.children);
    else out.push(child);
  }
  return out;
}

test('tour percorre 12 etapas intuitivas e permite explorar submódulos e telas interativamente', () => {
  const env = loadTour({ presentSelectors: ALL_TOUR_SELECTORS });
  assert.equal(env.getShown(), 1);
  assert.equal(env.els['tour-title'].textContent, 'Boas-vindas ao Zokyo');
  assert.equal(env.els['tour-count'].textContent, 'Etapa 1 de 12');
  assert.equal(env.els['tour-progress-bar'].max, 12);
  assert.equal(env.els['tour-progress-bar'].value, 1);
  assert.equal(env.els['tour-highlights'].hidden, false);
  assert.equal(env.els['tour-highlights'].children.length, 3);
  assert.equal(env.els['tour-submodules'].hidden, true);

  // Seletor inclui etapas principais e cada tela dos módulos (ex.: "6. Kanban de OS")
  const allOpts = collectOptions(env.els['tour-jump']);
  assert.ok(allOpts.some((opt) => opt.textContent === '6. Kanban de OS'));

  // Pular direto para uma tela específica pelo seletor ilumina aquela tela no menu
  env.els['tour-jump'].value = '5:1';
  env.els['tour-jump'].trigger('change');
  assert.equal(env.els['tour-count'].textContent, 'Etapa 6 de 12');
  assert.equal(env.els['tour-title'].textContent, 'Kanban de OS');
  assert.equal(env.els['tour-screen-title'].textContent, 'Kanban de OS');
  assert.equal(env.els['tour-screen-link'].href, '/os/kanban');
  assert.equal(env.els['tour-screen-link-label'].textContent, 'Abrir Kanban de OS');
  assert.equal(env.kanbanEntry.classList.contains('tour-highlight'), true);

  // Voltar ao início pelo seletor
  env.els['tour-jump'].value = '0';
  env.els['tour-jump'].trigger('change');
  assert.equal(env.els['tour-count'].textContent, 'Etapa 1 de 12');

  for (let step = 2; step <= 12; step += 1) {
    env.els['tour-next'].trigger('click');
    assert.equal(env.els['tour-count'].textContent, `Etapa ${step} de 12`);
    assert.equal(env.els['tour-progress-bar'].value, step);
    if (step === 6) {
      const moduleEl = env.targets.get('[data-nav-module="atendimento"]');
      // Na entrada do módulo, ilumina o módulo inteiro e exibe prévia da primeira tela
      assert.equal(env.atendimentoToggle.classList.contains('tour-highlight'), true);
      assert.equal(env.els['tour-submodules'].hidden, false);
      assert.equal(env.els['tour-screen-detail'].hidden, true);

      // Clicar na pílula "Kanban de OS" move o spotlight para o link específico e habilita "Ver módulo todo"
      const head = env.els['tour-submodules'].children[0];
      const resetBtn = head.children[1];
      const group = env.els['tour-submodules'].children[1];
      const pills = group.children[1].children;
      assert.equal(resetBtn.hidden, true);
      pills[1].trigger('click');
      assert.equal(pills[1].classList.contains('is-active'), true);
      assert.equal(pills[0].classList.contains('is-active'), false);
      assert.equal(env.els['tour-screen-title'].textContent, 'Kanban de OS');
      assert.equal(env.kanbanEntry.classList.contains('tour-highlight'), true);
      assert.equal(moduleEl.classList.contains('tour-highlight'), false);
      assert.equal(env.els['tour-spotlight-hole'].getAttribute('y'), '246');
      assert.equal(resetBtn.hidden, false);

      // Clicar em "Ver módulo todo" restaura o spotlight no módulo completo
      resetBtn.trigger('click');
      assert.equal(env.atendimentoToggle.classList.contains('tour-highlight'), true);
      assert.equal(env.els['tour-screen-detail'].hidden, true);
      assert.equal(resetBtn.hidden, true);
    }
  }
  assert.equal(env.els['tour-next'].hidden, true);
  assert.equal(env.els['tour-finish'].hidden, false);
  assert.equal(env.els['tour-link'].href, '/ajuda');
  assert.equal(env.els['tour-link-label'].textContent, 'Abrir Central de Ajuda');
});

test('tour posiciona card sem tampar o alvo, expande menu lateral recolhido e restaura ao fechar', () => {
  const env = loadTour({
    presentSelectors: ['[data-tour-target="start"]', '[data-tour-target="priorities"]', '[data-nav-module="atendimento"]', '.dashboard-help'],
    sidebarCollapsed: true,
  });
  assert.equal(env.getShown(), 1);
  assert.equal(env.els['tour-count'].textContent, 'Etapa 1 de 5');
  assert.equal(env.dialog.classList.contains('tour-pos-center'), true);
  assert.equal(env.dialog.classList.contains('has-target'), false);

  // Etapa 2: Comece aqui (no topo -> card vai para baixo)
  env.els['tour-next'].trigger('click');
  assert.equal(env.els['tour-count'].textContent, 'Etapa 2 de 5');
  assert.equal(env.dialog.classList.contains('has-target'), true);
  assert.equal(env.dialog.classList.contains('tour-pos-bottom'), true);
  assert.equal(env.targets.get('[data-tour-target="start"]').scrolls[0].behavior, 'instant');

  // Etapa 3: Prioridades na metade inferior -> card sobe para top-right sem cobrir o painel
  env.els['tour-next'].trigger('click');
  assert.equal(env.els['tour-count'].textContent, 'Etapa 3 de 5');
  assert.equal(env.dialog.classList.contains('tour-pos-top-right'), true);

  // Etapa 4 (via ArrowRight): Atendimento (no sidebar): expande sidebar, abre grupo e posiciona ao lado
  env.dialog.trigger('keydown', { key: 'ArrowRight', target: { tagName: 'DIV' }, preventDefault() {} });
  assert.equal(env.els['tour-count'].textContent, 'Etapa 4 de 5');
  assert.equal(env.dialog.classList.contains('tour-pos-side'), true);
  assert.equal(env.body.classList.contains('sidebar-collapsed'), false);
  assert.equal(env.atendimentoToggle.getAttribute('aria-expanded'), 'true');
  assert.equal(env.atendimentoPanel.hidden, false);

  const jump = env.els['tour-jump'];
  jump.value = '4';
  jump.trigger('change');
  assert.equal(env.els['tour-count'].textContent, 'Etapa 5 de 5');
  assert.equal(env.atendimentoToggle.getAttribute('aria-expanded'), 'false');
  assert.equal(env.atendimentoPanel.hidden, true);
  assert.equal(env.body.classList.contains('sidebar-collapsed'), true);
  assert.equal(env.els['tour-progress-bar'].value, 5);
  assert.equal(env.els['tour-progress-bar'].max, 5);
  assert.equal(env.els['tour-next'].hidden, true);
  assert.equal(env.els['tour-finish'].hidden, false);
  assert.equal(env.els['tour-link'].hidden, false);

  // Cancelar com Escape envia a preferência em background e close limpa highlight
  env.dialog.trigger('cancel');
  assert.equal(env.fetchCalls.length, 1);
  assert.equal(env.fetchCalls[0].url, '/tour/pref');
  env.dialog.trigger('close');
  assert.equal(env.targets.get('.dashboard-help').classList.contains('tour-highlight'), false);
});

test('tour em tela mobile revela a seção do menu e restaura ao fechar', () => {
  const env = loadTour({
    presentSelectors: ['[data-nav-module="atendimento"]', '.dashboard-help'],
    innerWidth: 390,
    start: '0',
  });
  assert.equal(env.getShown(), 0);
  const triggerTarget = { closest: (sel) => (sel.includes('start-product-tour') ? {} : null) };
  env.docListeners.click.forEach((fn) => fn({ target: triggerTarget, preventDefault() {} }));
  assert.equal(env.getShown(), 1);
  assert.equal(env.openDetails.getAttribute('open'), null);

  env.els['tour-next'].trigger('click');
  assert.equal(env.atendimentoToggle.classList.contains('tour-highlight'), true);
  assert.equal(env.els.sidebar.classList.contains('tour-sidebar-preview'), true);
  env.dialog.trigger('close');
  assert.equal(env.els.sidebar.classList.contains('tour-sidebar-preview'), false);
});

test('tour recorta spotlight SVG removendo atributo hidden e esconde ao fechar', () => {
  const env = loadTour();
  // Etapa 1 (central): spotlight fica oculto tanto na propriedade quanto no atributo HTML
  assert.equal(env.els['tour-spotlight'].hidden, true);
  assert.equal(env.els['tour-spotlight'].getAttribute('hidden'), '');

  // Etapa 2 (com alvo): spotlight abre removendo atributo hidden com recorte exato + padding
  env.els['tour-next'].trigger('click');
  assert.equal(env.els['tour-spotlight'].hidden, false);
  assert.equal(env.els['tour-spotlight'].getAttribute('hidden'), null);
  assert.equal(env.els['tour-spotlight-hole'].getAttribute('x'), '30');
  assert.equal(env.els['tour-spotlight-hole'].getAttribute('y'), '90');
  assert.equal(env.els['tour-spotlight-hole'].getAttribute('width'), '240');
  assert.equal(env.els['tour-spotlight-hole'].getAttribute('height'), '100');
  assert.equal(env.els['tour-spotlight-ring'].getAttribute('x'), '30');

  // Ao fechar o tour, spotlight volta a ficar oculto
  env.dialog.trigger('close');
  assert.equal(env.els['tour-spotlight'].hidden, true);
  assert.equal(env.els['tour-spotlight'].getAttribute('hidden'), '');
  assert.equal(env.els['tour-spotlight-hole'].getAttribute('width'), '0');
});
