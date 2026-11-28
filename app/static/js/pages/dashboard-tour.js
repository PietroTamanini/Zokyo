(() => {
  const dialog = document.getElementById('zokyo-product-tour');
  if (!dialog || !dialog.showModal) return;
  const compactMenuTarget = window.matchMedia('(max-width: 900px)').matches || document.body.classList.contains('sidebar-collapsed');
  const atendimentoTarget = compactMenuTarget ? '.hamburger' : '[data-nav-module="atendimento"]';
  const oficinaTarget = compactMenuTarget ? '.hamburger' : '[data-nav-module="oficina"]';

  const steps = [
    { title: 'Boas-vindas ao Zokyo', text: 'Este é o seu ponto de partida. A tela reúne atendimento, ordens em andamento e sinais importantes da operação.' },
    { title: 'Atendimento', text: compactMenuTarget ? 'Use o botão de menu para abrir a navegação. Ali você encontra clientes, equipamentos, coletas e ordens de serviço.' : 'No menu lateral ficam clientes, equipamentos, coletas e ordens de serviço. Use esta área para receber o aparelho e acompanhar cada etapa.', selector: atendimentoTarget },
    { title: 'Atalhos para começar', text: 'Cadastre o cliente, abra uma OS e acompanhe o reparo. Esses atalhos levam direto às tarefas mais comuns.', selector: '[data-tour-target="start"]' },
    { title: 'Prioridades de hoje', text: 'Acompanhe atrasos, aprovações pendentes, equipamentos prontos e peças que precisam de reposição.', selector: '[data-tour-target="priorities"]' },
    { title: 'Visão da operação', text: 'Acompanhe indicadores e filtre os dados por período. Os valores financeiros respeitam as permissões da sua conta.', selector: '[data-tour-target="overview"]' },
    { title: 'Encontre cada módulo', text: compactMenuTarget ? 'No menu, oficina, comercial, financeiro e documentos ficam organizados por área. Abra o menu depois do tour para acessar cada rotina.' : 'Oficina, comercial, financeiro e documentos ficam organizados em grupos no menu. Abra um grupo para acessar suas rotinas.', selector: oficinaTarget },
    { title: 'Ajuda sempre à mão', text: 'Consulte os guias por rotina ou reveja este tour quando precisar. Sua preferência de exibição pode ser alterada nas configurações.', selector: '.dashboard-help', href: dialog.dataset.helpUrl },
  ].filter(step => !step.selector || document.querySelector(step.selector));
  const title = document.getElementById('tour-title');
  const copy = document.getElementById('tour-copy');
  const count = document.getElementById('tour-count');
  const bar = document.getElementById('tour-progress-bar');
  const link = document.getElementById('tour-link');
  const back = document.getElementById('tour-back');
  const next = document.getElementById('tour-next');
  const finish = document.getElementById('tour-finish');
  const form = document.getElementById('tour-preference-form');
  const spotlight = document.createElement('div');
  spotlight.className = 'tour-spotlight';
  spotlight.setAttribute('aria-hidden', 'true');
  const spotlightStyle = document.createElement('style');
  spotlightStyle.setAttribute('nonce', dialog.dataset.styleNonce || '');
  const shadePanels = Array.from({ length: 4 }, (_, index) => {
    const panel = document.createElement('span');
    panel.className = `tour-spotlight-panel tour-spotlight-panel-${index + 1}`;
    spotlight.append(panel);
    return panel;
  });
  let index = 0;
  let activeTarget = null;

  function updateSpotlight() {
    if (!dialog.open) return;
    const width = document.documentElement.clientWidth;
    const height = document.documentElement.clientHeight;
    const rect = activeTarget?.getBoundingClientRect();
    const bounds = rect && rect.width && rect.height
      ? {
        left: Math.min(width, Math.max(0, rect.left - 8)),
        top: Math.min(height, Math.max(0, rect.top - 8)),
        right: Math.max(0, Math.min(width, rect.right + 8)),
        bottom: Math.max(0, Math.min(height, rect.bottom + 8)),
      }
      : { left: 0, top: 0, right: 0, bottom: 0 };
    const regions = [
      [0, 0, bounds.left, height],
      [bounds.right, 0, width - bounds.right, height],
      [bounds.left, 0, bounds.right - bounds.left, bounds.top],
      [bounds.left, bounds.bottom, bounds.right - bounds.left, height - bounds.bottom],
    ];
    const rules = [];
    shadePanels.forEach((panel, panelIndex) => {
      const [left, top, panelWidth, panelHeight] = regions[panelIndex];
      rules.push(`.tour-spotlight-panel-${panelIndex + 1}{left:${left}px;top:${top}px;width:${Math.max(0, panelWidth)}px;height:${Math.max(0, panelHeight)}px}`);
    });
    rules.push(`#tour-progress-bar{width:${(((index + 1) / steps.length) * 100).toFixed(1)}%}`);
    spotlightStyle.textContent = rules.join('\n');
  }

  function render() {
    const step = steps[index];
    activeTarget?.classList.remove('tour-highlight');
    activeTarget = step.selector ? document.querySelector(step.selector) : null;
    activeTarget?.classList.add('tour-highlight');
    activeTarget?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    requestAnimationFrame(updateSpotlight);
    title.textContent = step.title;
    copy.textContent = step.text;
    count.textContent = `Etapa ${index + 1} de ${steps.length}`;
    link.hidden = !step.href;
    if (step.href) link.href = step.href;
    back.disabled = index === 0;
    next.hidden = index === steps.length - 1;
    finish.hidden = index !== steps.length - 1;
  }

  back.addEventListener('click', () => { if (index > 0) { index -= 1; render(); } });
  next.addEventListener('click', () => { if (index < steps.length - 1) { index += 1; render(); } });
  link.addEventListener('click', async (event) => {
    event.preventDefault();
    const destination = link.href;
    try {
      await fetch(form.action, { method: 'POST', body: new FormData(form), credentials: 'same-origin', redirect: 'manual' });
    } finally {
      window.location.assign(destination);
    }
  });
  dialog.addEventListener('close', () => {
    activeTarget?.classList.remove('tour-highlight');
    spotlight.remove();
    spotlightStyle.remove();
  });
  window.addEventListener('resize', updateSpotlight, { passive: true });
  window.addEventListener('scroll', updateSpotlight, { passive: true, capture: true });
  if (dialog.dataset.start === '1') {
    document.body.append(spotlight);
    document.head.append(spotlightStyle);
    dialog.showModal();
    render();
  }
})();
