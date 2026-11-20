(() => {
  const dialog = document.getElementById('zokyo-product-tour');
  if (!dialog || !dialog.showModal) return;

  const steps = [
    { title: 'Boas-vindas ao Zokyo', text: 'Este é o seu ponto de partida. A tela reúne atendimento, ordens em andamento e sinais importantes da operação.' },
    { title: 'Atendimento', text: 'No menu lateral ficam clientes, equipamentos, coletas e ordens de serviço. Use esta área para receber o aparelho e acompanhar cada etapa.', selector: '[data-nav-module="atendimento"]' },
    { title: 'Atalhos para começar', text: 'Cadastre o cliente, abra uma OS e acompanhe o reparo. Esses atalhos levam direto às tarefas mais comuns.', selector: '[data-tour-target="start"]' },
    { title: 'Prioridades de hoje', text: 'Acompanhe atrasos, aprovações pendentes, equipamentos prontos e peças que precisam de reposição.', selector: '[data-tour-target="priorities"]' },
    { title: 'Visão da operação', text: 'Acompanhe indicadores e filtre os dados por período. Os valores financeiros respeitam as permissões da sua conta.', selector: '[data-tour-target="overview"]' },
    { title: 'Encontre cada módulo', text: 'Oficina, comercial, financeiro e documentos ficam organizados em grupos no menu. Abra um grupo para acessar suas rotinas.', selector: '[data-nav-module="oficina"]' },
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
  let index = 0;
  let activeTarget = null;

  function render() {
    const step = steps[index];
    activeTarget?.classList.remove('tour-highlight');
    activeTarget = step.selector ? document.querySelector(step.selector) : null;
    activeTarget?.classList.add('tour-highlight');
    activeTarget?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    title.textContent = step.title;
    copy.textContent = step.text;
    count.textContent = `Etapa ${index + 1} de ${steps.length}`;
    bar.className = `tour-progress-step-${index + 1}`;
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
  dialog.addEventListener('close', () => activeTarget?.classList.remove('tour-highlight'));
  if (dialog.dataset.start === '1') {
    render();
    dialog.showModal();
  }
})();
