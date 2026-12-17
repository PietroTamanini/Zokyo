(() => {
  // Fecha popovers de ajuda/conta ao clicar fora ou pressionar Escape.
  const closeOpenHelpPopovers = () => {
    document.querySelectorAll('details.dashboard-help[open], .topbar-menu-icons details[open]').forEach((details) => {
      details.removeAttribute('open');
    });
  };
  document.addEventListener('click', (event) => {
    const inside = event.target?.closest?.('details.dashboard-help, .topbar-menu-icons details');
    if (!inside) closeOpenHelpPopovers();
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') closeOpenHelpPopovers();
  });

  const dialog = document.getElementById('zokyo-product-tour');
  if (!dialog || !dialog.showModal) return;
  const compactMenuTarget = window.matchMedia('(max-width: 900px)').matches || document.body.classList.contains('sidebar-collapsed');
  const atendimentoTarget = compactMenuTarget ? '.hamburger' : '[data-nav-module="atendimento"]';
  const oficinaTarget = compactMenuTarget ? '.hamburger' : '[data-nav-module="oficina"]';

  const ds = dialog.dataset || {};

  function splitDescription(description) {
    const sentences = String(description || '').split(/(?<=[.!?])\s+/).map((part) => part.trim()).filter(Boolean);
    return { summary: sentences[0] || '', howto: sentences.slice(1) };
  }

  // Constrói 1 etapa clara e completa por módulo da sidebar, com submódulos e telas clicáveis.
  function menuSteps() {
    const result = [];
    document.querySelectorAll('#sidebar [data-nav-module][data-tour-description]').forEach((module, modIdx) => {
      const moduleName = module.querySelector('.nav-group-toggle span')?.textContent?.trim() || '';
      const selector = `[data-nav-module="${module.dataset.navModule}"]`;
      const groups = [];
      const linksWrap = module.querySelector('.nav-module-links');
      if (!linksWrap) return;
      for (const item of linksWrap.children) {
        if (item.classList.contains('nav-sublabel')) {
          groups.push({ name: item.textContent.trim(), entries: [] });
        } else if (item.dataset?.tourDescription) {
          if (!groups.length) groups.push({ name: moduleName, entries: [] });
          groups.at(-1).entries.push(item);
        }
      }
      const available = groups.filter((group) => group.entries.length);
      if (!available.length) return;
      const getLabel = (item) => (item.querySelector('span:last-child') || item).textContent.trim();

      const flatScreens = [];
      const submodules = available.map((group) => ({
        name: group.name,
        screens: group.entries.map((item) => {
          const name = getLabel(item);
          const { summary, howto } = splitDescription(item.dataset.tourDescription);
          const screen = {
            name,
            el: item,
            summary,
            howto,
            href: ds.companyReview !== '1' || module.dataset.navModule === 'plataforma' ? item.href : null,
            flatIndex: flatScreens.length,
          };
          flatScreens.push(screen);
          return screen;
        }),
      }));

      result.push({
        badge: ds.mode === 'platform' ? 'ADMIN GLOBAL' : `MÓDULO ${modIdx + 1}`,
        title: moduleName,
        text: module.dataset.tourDescription,
        selector,
        inSidebar: true,
        mobileFallbackSelector: '.hamburger',
        mobileTip: `No celular, toque no menu lateral no canto superior esquerdo para abrir ${moduleName}.`,
        submodules,
        flatScreens,
      });
    });
    return result;
  }

  const modules = menuSteps();
  const accountEntries = Array.from(document.querySelectorAll('.topbar-dropdown a[data-tour-description]'), (item) => {
    const { summary } = splitDescription(item.dataset.tourDescription);
    return { title: item.textContent.trim(), desc: summary };
  });

  const assistanceSteps = [
    {
      badge: 'BEM-VINDO',
      title: 'Boas-vindas ao Zokyo',
      text: 'Conheça o sistema em poucos passos. A cada etapa, a área explicada fica iluminada na tela e todo o restante escurece para facilitar a leitura.',
      highlights: [
        { title: 'Painel inicial', desc: 'Busca rápida, atalhos de balcão, prioridades do dia e visão executiva.' },
        { title: 'Menu organizado em módulos', desc: 'Atendimento, Campo e Agenda, Oficina e Estoque, Financeiro, Documentos e Administração.' },
        { title: 'Explore cada tela', desc: 'Nos módulos do menu, clique em qualquer tela do cartão para ver como usar e iluminá-la na barra lateral.' },
      ],
      tip: 'Use Próximo / Voltar, as setas ← e → do teclado ou escolha qualquer assunto no seletor acima.',
    },
    {
      badge: 'NAVEGAÇÃO',
      title: 'Busca rápida e Início',
      text: 'Pesquise clientes, ordens de serviço ou produtos de qualquer lugar do sistema, e volte ao painel principal clicando em Início.',
      selector: '.sidebar-search',
      mobileFallbackSelector: '.hamburger',
      mobileTip: 'Em telas menores, toque no botão de menu no topo esquerdo para acessar a busca.',
      inSidebar: true,
      highlights: [
        { title: 'Busca imediata', desc: 'Procure por nome, CPF/CNPJ, telefone, código da peça ou número da OS.' },
        { title: 'Atalhos rápidos', desc: 'F1 Clientes · F2 Produtos · F3 Serviços · F4 OS · F6 Nova venda · F7 Financeiro.' },
      ],
    },
    {
      badge: 'ATENDIMENTO RÁPIDO',
      title: 'Comece aqui',
      text: 'Os atalhos mais usados no balcão ficam logo no topo para atender o cliente sem precisar procurar no menu.',
      selector: '[data-tour-target="start"]',
      href: ds.osNovaUrl,
      linkLabel: 'Abrir nova OS',
      highlights: [
        { title: '1. Cadastrar cliente', desc: 'Cadastro rápido com preenchimento automático de endereço pelo CEP.' },
        { title: '2. Abrir ordem de serviço', desc: 'Checklist de entrada, sugestões de defeito por aparelho e orçamento.' },
        { title: '3. Acompanhar e receber', desc: 'Consulte o andamento do reparo e registre o recebimento na entrega.' },
      ],
    },
    {
      badge: 'ATENÇÃO DO DIA',
      title: 'Prioridades de hoje',
      text: 'Mostra em segundos o que precisa ser resolvido primeiro para não atrasar entregas nem deixar o estoque zerar.',
      selector: '[data-tour-target="priorities"]',
      href: ds.osUrl,
      linkLabel: 'Ver ordens de serviço',
      highlights: [
        { title: 'Prazos e aprovações', desc: 'Ordens atrasadas e orçamentos aguardando resposta do cliente.' },
        { title: 'Prontas para entrega', desc: 'Aparelhos concluídos prontos para avisar o cliente.' },
        { title: 'Reposição e logística', desc: 'Alertas de estoque mínimo, coletas em aberto e compras pendentes.' },
      ],
    },
    {
      badge: 'GESTÃO',
      title: 'Visão executiva',
      text: 'Acompanhe os números da assistência por período (hoje, mês, trimestre ou ano) e identifique gargalos rapidamente.',
      selector: '[data-tour-target="overview"]',
      highlights: [
        { title: 'Resultado projetado', desc: 'Lucro, margem das OS e inadimplência atual (conforme sua permissão).' },
        { title: 'Ordens paradas e peças críticas', desc: 'OS sem atualização há 7+ dias e itens abaixo do estoque mínimo.' },
      ],
    },
    ...modules,
    {
      badge: 'CONTA E AJUDA',
      title: 'Tema, Conta e Central de Ajuda',
      text: 'Personalize o visual entre tema claro e escuro na barra superior, gerencie a segurança da sua conta e consulte guias passo a passo.',
      selector: '.dashboard-help',
      href: ds.helpUrl,
      linkLabel: 'Abrir Central de Ajuda',
      highlights: [
        ...accountEntries,
        { title: 'Como usar o Zokyo', desc: 'Atalho rápido no topo direito com guias práticos por rotina.' },
        { title: 'Rever apresentação', desc: 'Clique em "Tour guiado" no rodapé do menu lateral sempre que quiser.' },
      ],
    },
  ];

  const steps = (ds.mode === 'platform' ? [
    {
      badge: 'ADMIN GLOBAL',
      title: 'Tour da plataforma',
      text: 'Veja como administrar empresas, planos, domínios, operação, privacidade e segurança da conta.',
      highlights: [
        { title: 'Foco visual', desc: 'O módulo ou tela selecionada fica clara e o restante escurece.' },
        { title: 'Telas interativas', desc: 'Clique em qualquer tela dentro do módulo para ver como usar.' },
      ],
    },
    ...modules,
    {
      badge: 'ADMIN GLOBAL',
      title: 'Gerenciar uma assistência',
      text: 'Em Empresas, abra o detalhe de uma assistência para revisar configurações, assinatura e o tour operacional.',
      href: ds.helpUrl,
      linkLabel: 'Abrir Empresas',
    },
  ] : assistanceSteps).filter((step) => !step.selector || document.querySelector(step.selector));

  if (!steps.length) return;

  const badge = document.getElementById('tour-badge');
  const title = document.getElementById('tour-title');
  const copy = document.getElementById('tour-copy');
  const submodulesWrap = document.getElementById('tour-submodules');
  const highlightsList = document.getElementById('tour-highlights');
  const screenDetail = document.getElementById('tour-screen-detail');
  const screenTitle = document.getElementById('tour-screen-title');
  const screenSummary = document.getElementById('tour-screen-summary');
  const screenLink = document.getElementById('tour-screen-link');
  const screenLinkLabel = document.getElementById('tour-screen-link-label');
  const howtoList = document.getElementById('tour-howto');
  const tip = document.getElementById('tour-tip');
  const count = document.getElementById('tour-count');
  const jump = document.getElementById('tour-jump');
  const bar = document.getElementById('tour-progress-bar');
  const link = document.getElementById('tour-link');
  const linkLabel = document.getElementById('tour-link-label');
  const back = document.getElementById('tour-back');
  const next = document.getElementById('tour-next');
  const finish = document.getElementById('tour-finish');
  const form = document.getElementById('tour-preference-form');
  const spotlightEl = document.getElementById('tour-spotlight');
  const spotlightHole = document.getElementById('tour-spotlight-hole');
  const spotlightRing = document.getElementById('tour-spotlight-ring');

  let index = 0;
  let activeTarget = null;
  let activeStep = null;
  let temporarilyExpandedModule = null;
  let temporarilyUncollapsedSidebar = false;
  let previewSidebar = null;
  let formSubmitted = false;
  let spotlightRaf = null;

  function setHidden(el, isHidden) {
    if (!el) return;
    el.hidden = isHidden;
    if (isHidden) el.setAttribute?.('hidden', '');
    else el.removeAttribute?.('hidden');
  }

  function hideSpotlight() {
    dialog.classList.remove('has-target');
    setHidden(spotlightEl, true);
    [spotlightHole, spotlightRing].forEach((node) => {
      if (!node) return;
      node.setAttribute('x', '0');
      node.setAttribute('y', '0');
      node.setAttribute('width', '0');
      node.setAttribute('height', '0');
    });
  }

  function updateSpotlight() {
    if (!spotlightEl || !spotlightHole || !spotlightRing) return;
    if (!dialog.open || !activeTarget || typeof activeTarget.getBoundingClientRect !== 'function') {
      hideSpotlight();
      return;
    }
    const raw = activeTarget.getBoundingClientRect();
    if (!raw || raw.width <= 0 || raw.height <= 0) {
      hideSpotlight();
      return;
    }
    const vw = typeof window.innerWidth === 'number' ? window.innerWidth : 1280;
    const vh = typeof window.innerHeight === 'number' ? window.innerHeight : 800;
    const pad = activeStep?.inSidebar ? 6 : 10;
    let left = raw.left - pad;
    let top = raw.top - pad;
    let right = raw.right + pad;
    let bottom = raw.bottom + pad;

    if (activeStep?.inSidebar && activeTarget !== document.querySelector('.hamburger')) {
      const sidebarNav = document.querySelector('#sidebar > nav');
      const clip = typeof sidebarNav?.getBoundingClientRect === 'function' ? sidebarNav.getBoundingClientRect() : null;
      if (clip && clip.height > 0) {
        top = Math.max(top, clip.top + 2);
        bottom = Math.min(bottom, clip.bottom - 2);
      }
    }

    left = Math.max(4, left);
    top = Math.max(4, top);
    right = Math.min(vw - 4, right);
    bottom = Math.min(vh - 4, bottom);
    const gap = 12;
    const panelWidth = Math.min(510, vw - gap * 2);
    const side = Boolean(activeStep?.inSidebar) && vw - right >= panelWidth + gap * 2;
    const above = !side && top > vh - bottom;
    let available = vh - gap * 2;
    if (!side) {
      available = (above ? top : vh - bottom) - gap * 2;
      const reserved = Math.min(vw <= 640 ? 210 : 320, Math.floor(vh * 0.6));
      if (available < reserved) {
        // Reserve reading space when a dashboard section fills the viewport.
        const boundary = reserved + gap * 2;
        if (above && boundary < bottom - 12) {
          top = Math.max(top, boundary);
          available = reserved;
        } else if (!above && vh - boundary > top + 12) {
          bottom = Math.min(bottom, vh - boundary);
          available = reserved;
        }
      }
    }
    const width = Math.max(0, right - left);
    const height = Math.max(0, bottom - top);
    if (width <= 0 || height <= 0) {
      hideSpotlight();
      return;
    }

    const x = String(Math.round(left));
    const y = String(Math.round(top));
    const w = String(Math.round(width));
    const h = String(Math.round(height));
    [spotlightHole, spotlightRing].forEach((node) => {
      node.setAttribute('x', x);
      node.setAttribute('y', y);
      node.setAttribute('width', w);
      node.setAttribute('height', h);
    });
    setHidden(spotlightEl, false);
    dialog.classList.add('has-target');
    dialog.style?.setProperty('--tour-card-space', `${available}px`);

    dialog.classList.remove('tour-pos-bottom', 'tour-pos-top-right', 'tour-pos-side', 'tour-pos-center');
    if (side) {
      dialog.classList.add('tour-pos-side');
    } else if (above) {
      dialog.classList.add('tour-pos-top-right');
    } else {
      dialog.classList.add('tour-pos-bottom');
    }
  }

  function scheduleSpotlight() {
    if (!dialog.open || !activeTarget) return;
    if (typeof window.requestAnimationFrame === 'function') {
      if (spotlightRaf) return;
      spotlightRaf = window.requestAnimationFrame(() => {
        spotlightRaf = null;
        updateSpotlight();
      });
    } else {
      updateSpotlight();
    }
  }

  function restoreTemporaryUi() {
    activeTarget?.classList.remove('tour-highlight');
    activeTarget = null;
    activeStep = null;
    hideSpotlight();
    if (temporarilyExpandedModule) {
      const { button, panel } = temporarilyExpandedModule;
      button.setAttribute('aria-expanded', 'false');
      panel.hidden = true;
      temporarilyExpandedModule = null;
    }
    if (temporarilyUncollapsedSidebar) {
      document.body?.classList?.add('sidebar-collapsed');
      temporarilyUncollapsedSidebar = false;
    }
    previewSidebar?.classList.remove('tour-sidebar-preview');
    previewSidebar = null;
    dialog.classList.remove('is-screen');
    dialog.setAttribute('aria-describedby', 'tour-copy');
    dialog.classList.remove('has-target', 'tour-pos-bottom', 'tour-pos-top-right', 'tour-pos-side', 'tour-pos-center');
  }

  function resolveStepTarget(step, customEl = null) {
    if (!step.selector) return { el: null, usingMobileFallback: false };
    const sidebar = document.getElementById('sidebar');
    const isMobileViewport = typeof window.innerWidth === 'number' && window.innerWidth <= 900;
    const target = document.querySelector(step.selector);
    if (step.inSidebar && isMobileViewport && (!sidebar || !target)) {
      const fallback = step.mobileFallbackSelector ? document.querySelector(step.mobileFallbackSelector) : null;
      return { el: fallback, usingMobileFallback: true };
    }
    if (step.inSidebar && document.body?.classList?.contains('sidebar-collapsed')) {
      document.body.classList.remove('sidebar-collapsed');
      temporarilyUncollapsedSidebar = true;
    }
    if (step.inSidebar && sidebar && target) {
      sidebar.classList.add('tour-sidebar-preview');
      previewSidebar = sidebar;
    }
    if (step.inSidebar && target) {
      const toggle = target.querySelector?.('.nav-group-toggle');
      const panel = target.querySelector?.('.nav-module-links');
      if (toggle && panel && toggle.getAttribute('aria-expanded') === 'false') {
        toggle.setAttribute('aria-expanded', 'true');
        panel.hidden = false;
        temporarilyExpandedModule = { button: toggle, panel };
      }
    }
    return { el: customEl || (step.submodules && target?.querySelector('.nav-group-toggle')) || target, usingMobileFallback: false };
  }

  function focusTargetElement(el, step) {
    activeTarget?.classList.remove('tour-highlight');
    activeTarget = el;
    activeStep = step;
    if (!activeTarget) {
      hideSpotlight();
      dialog.style?.removeProperty?.('--tour-card-space');
      dialog.classList.remove('has-target', 'tour-pos-bottom', 'tour-pos-top-right', 'tour-pos-side');
      dialog.classList.add('tour-pos-center');
      return;
    }
    activeTarget.classList.add('tour-highlight');
    const blockPos = step?.inSidebar ? 'center' : 'start';
    activeTarget.scrollIntoView({ behavior: 'instant', block: blockPos, inline: 'nearest' });
    updateSpotlight();
    if (typeof window.setTimeout === 'function') {
      window.setTimeout(updateSpotlight, 120);
      window.setTimeout(updateSpotlight, 340);
    }
  }

  function renderHighlights(items) {
    if (!highlightsList || typeof document.createElement !== 'function') return;
    highlightsList.textContent = '';
    if (!Array.isArray(items) || !items.length) {
      setHidden(highlightsList, true);
      return;
    }
    items.forEach((item) => {
      const li = document.createElement('li');
      if (item && typeof item === 'object') {
        const strong = document.createElement('strong');
        strong.textContent = item.title || '';
        const span = document.createElement('span');
        span.textContent = item.desc || '';
        li.appendChild(strong);
        li.appendChild(span);
      } else {
        li.textContent = String(item || '');
      }
      highlightsList.appendChild(li);
    });
    setHidden(highlightsList, false);
  }

  function renderScreenDetail(screen) {
    if (!screenDetail) return;
    if (!screen) {
      setHidden(screenDetail, true);
      setHidden(screenLink, true);
      return;
    }
    if (screenTitle) screenTitle.textContent = screen.name;
    if (screenSummary) {
      screenSummary.textContent = screen.summary || '';
      setHidden(screenSummary, !screen.summary);
    }
    if (howtoList && typeof document.createElement === 'function') {
      howtoList.textContent = '';
      const list = Array.isArray(screen.howto) ? screen.howto : [];
      list.forEach((line) => {
        const li = document.createElement('li');
        li.textContent = line;
        howtoList.appendChild(li);
      });
      setHidden(howtoList, !list.length);
    }
    if (screenLink) {
      if (screen.href) {
        screenLink.href = screen.href;
        if (screenLinkLabel) screenLinkLabel.textContent = `Abrir ${screen.name}`;
        setHidden(screenLink, false);
      } else {
        setHidden(screenLink, true);
      }
    }
    setHidden(screenDetail, false);
  }

  function renderSubmodules(step, initialScreenIdx = null) {
    if (!submodulesWrap || typeof document.createElement !== 'function') {
      renderScreenDetail(null);
      return;
    }
    submodulesWrap.textContent = '';
    const groups = step.submodules;
    if (!Array.isArray(groups) || !groups.length) {
      setHidden(submodulesWrap, true);
      renderScreenDetail(null);
      return;
    }

    const flat = Array.isArray(step.flatScreens) ? step.flatScreens : groups.flatMap((g) => g.screens || []);
    let activeScreen = initialScreenIdx !== null && flat[initialScreenIdx] ? flat[initialScreenIdx] : null;
    const pillEntries = [];

    const head = document.createElement('div');
    head.className = 'tour-submodules-head';
    const hint = document.createElement('span');
    hint.className = 'tour-submodules-hint';
    hint.textContent = 'Telas deste módulo';
    const resetBtn = document.createElement('button');
    resetBtn.type = 'button';
    resetBtn.className = 'tour-module-reset';
    resetBtn.textContent = 'Ver módulo todo';
    setHidden(resetBtn, !activeScreen);
    head.appendChild(hint);
    head.appendChild(resetBtn);
    submodulesWrap.appendChild(head);

    const syncPills = () => {
      title.textContent = activeScreen?.name || step.title;
      if (activeScreen) dialog.classList.add('is-screen');
      else dialog.classList.remove('is-screen');
      dialog.setAttribute('aria-describedby', activeScreen?.summary ? 'tour-screen-summary' : 'tour-copy');
      pillEntries.forEach(({ btn, screen }) => {
        const isZoomed = screen === activeScreen;
        btn.className = isZoomed ? 'tour-screen-pill is-active' : 'tour-screen-pill';
        btn.classList?.remove?.('is-active');
        if (isZoomed) btn.classList?.add?.('is-active');
        btn.setAttribute?.('aria-pressed', isZoomed ? 'true' : 'false');
      });
      setHidden(resetBtn, !activeScreen);
    };

    resetBtn.addEventListener('click', () => {
      activeScreen = null;
      syncPills();
      renderScreenDetail(null);
      if (jump) jump.value = String(index);
      jump?.focus?.({ preventScroll: true });
      const { el } = resolveStepTarget(step);
      focusTargetElement(el, step);
    });

    groups.forEach((group) => {
      const block = document.createElement('div');
      block.className = 'tour-submodule-group';
      const heading = document.createElement('div');
      heading.className = 'tour-submodule-label';
      heading.textContent = group.name;
      const pills = document.createElement('div');
      pills.className = 'tour-screen-pills';

      group.screens.forEach((screen) => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.textContent = screen.name;
        btn.addEventListener('click', () => {
          activeScreen = screen;
          syncPills();
          renderScreenDetail(screen);
          resetBtn.focus?.({ preventScroll: true });
          if (jump) jump.value = `${index}:${screen.flatIndex}`;
          const { el } = resolveStepTarget(step, screen.el);
          focusTargetElement(el, step);
        });
        pillEntries.push({ btn, screen });
        pills.appendChild(btn);
      });

      block.appendChild(heading);
      block.appendChild(pills);
      submodulesWrap.appendChild(block);
    });

    syncPills();
    setHidden(submodulesWrap, false);
    renderScreenDetail(activeScreen);
    if (activeScreen) {
      const { el } = resolveStepTarget(step, activeScreen.el);
      focusTargetElement(el, step);
    }
  }

  if (jump && typeof document.createElement === 'function') {
    steps.forEach((step, idx) => {
      if (Array.isArray(step.flatScreens) && step.flatScreens.length) {
        const group = document.createElement('optgroup');
        group.label = `${idx + 1}. ${step.title}`;
        group.setAttribute?.('label', `${idx + 1}. ${step.title}`);
        const modOption = document.createElement('option');
        modOption.value = String(idx);
        modOption.textContent = `${idx + 1}. ${step.title}`;
        group.appendChild(modOption);
        step.flatScreens.forEach((screen) => {
          const scrOption = document.createElement('option');
          scrOption.value = `${idx}:${screen.flatIndex}`;
          scrOption.textContent = `${idx + 1}. ${screen.name}`;
          group.appendChild(scrOption);
        });
        jump.appendChild(group);
      } else {
        const option = document.createElement('option');
        option.value = String(idx);
        option.textContent = `${idx + 1}. ${step.title}`;
        jump.appendChild(option);
      }
    });
    jump.addEventListener('change', () => {
      const [stepPart, screenPart] = String(jump.value).split(':');
      index = Number(stepPart) || 0;
      render(screenPart !== undefined ? Number(screenPart) : null);
    });
  }

  function render(initialScreenIdx = null) {
    const step = steps[index];
    if (!step) return;
    restoreTemporaryUi();

    const { el, usingMobileFallback } = resolveStepTarget(step);
    focusTargetElement(el, step);

    if (badge) badge.textContent = step.badge || 'APRESENTAÇÃO';
    title.textContent = step.title;
    copy.textContent = step.text;
    renderHighlights(step.highlights);
    renderSubmodules(step, initialScreenIdx);

    if (tip) {
      const tipText = usingMobileFallback && step.mobileTip ? step.mobileTip : (step.tip || '');
      setHidden(tip, !tipText);
      tip.textContent = tipText;
    }
    count.textContent = `Etapa ${index + 1} de ${steps.length}`;
    if (bar) {
      bar.max = steps.length;
      bar.value = index + 1;
      bar.setAttribute?.('max', String(steps.length));
      bar.setAttribute?.('value', String(index + 1));
    }
    if (link) {
      const showStepLink = Boolean(step.href) && !(Array.isArray(step.submodules) && step.submodules.length);
      setHidden(link, !showStepLink);
      if (showStepLink) {
        link.href = step.href;
        if (linkLabel) linkLabel.textContent = step.linkLabel || 'Ir para esta área';
      }
    }
    back.disabled = index === 0;
    setHidden(next, index === steps.length - 1);
    setHidden(finish, index !== steps.length - 1);
    if (jump) jump.value = initialScreenIdx !== null ? `${index}:${initialScreenIdx}` : String(index);
    const content = dialog.querySelector?.('.tour-body');
    if (content) content.scrollTop = 0;
  }

  function startTour() {
    closeOpenHelpPopovers();
    formSubmitted = false;
    index = 0;
    if (!dialog.open) dialog.showModal();
    render();
    scheduleSpotlight();
    dialog.focus?.({ preventScroll: true });
  }

  window.addEventListener?.('resize', scheduleSpotlight);
  document.addEventListener('scroll', scheduleSpotlight, true);

  back.addEventListener('click', () => { if (index > 0) { index -= 1; render(); } });
  next.addEventListener('click', () => { if (index < steps.length - 1) { index += 1; render(); } });

  dialog.addEventListener('keydown', (event) => {
    const tag = (event.target?.tagName || '').toLowerCase();
    if (tag === 'input' || tag === 'textarea' || tag === 'select') return;
    if (event.key === 'ArrowRight' && index < steps.length - 1) {
      event.preventDefault();
      index += 1;
      render();
    } else if (event.key === 'ArrowLeft' && index > 0) {
      event.preventDefault();
      index -= 1;
      render();
    }
  });

  form?.addEventListener('submit', () => {
    formSubmitted = true;
  });

  dialog.addEventListener('cancel', () => {
    if (!formSubmitted && form?.method !== 'dialog' && form?.action && typeof fetch === 'function') {
      formSubmitted = true;
      fetch(form.action, { method: 'POST', body: new FormData(form), credentials: 'same-origin', redirect: 'manual' }).catch(() => {});
    }
  });

  [link, screenLink].forEach((anchor) => {
    anchor?.addEventListener('click', async (event) => {
      if (form?.method === 'dialog' || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      const destination = anchor.href;
      formSubmitted = true;
      try {
        await fetch(form.action, { method: 'POST', body: new FormData(form), credentials: 'same-origin', redirect: 'manual' });
      } finally {
        window.location.assign(destination);
      }
    });
  });

  dialog.addEventListener('close', () => restoreTemporaryUi());

  document.addEventListener('click', (event) => {
    const trigger = event.target?.closest?.('[data-action="start-product-tour"]');
    if (!trigger) return;
    event.preventDefault();
    startTour();
  });

  if (dialog.dataset.start === '1') {
    startTour();
  }
})();
