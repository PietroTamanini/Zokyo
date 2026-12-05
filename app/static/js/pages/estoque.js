const CSRF = document.querySelector('meta[name="csrf-token"]')?.content || '';

function escapeHtml(value) {
  return String(value || '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');
}

function abrirModalNovaPeca() {
  openModal('Cadastrar peça', `
    <form method="POST" action="/estoque/nova">
      <input type="hidden" name="_csrf_token" value="${CSRF}">
      <div class="form-row fr2">
        <div class="form-group"><label>Nome *</label><input type="text" name="nome" required autofocus></div>
        <div class="form-group"><label>Código SKU</label><input type="text" name="codigo"></div>
      </div>
      <div class="form-row fr2">
        <div class="form-group"><label>Categoria</label><input type="text" name="categoria" placeholder="Ex: memória, fonte, HD"></div>
        <div class="form-group"><label>Localização</label><input type="text" name="localizacao" placeholder="Ex: Prateleira A3"></div>
      </div>
      <div class="form-row fr3">
        <div class="form-group"><label>Corredor</label><input name="corredor" maxlength="50" value=""></div>
        <div class="form-group"><label>Prateleira</label><input name="prateleira" maxlength="50" value=""></div>
        <div class="form-group"><label>Posição</label><input name="posicao" maxlength="50" value=""></div>
      </div>
      <div class="form-row fr3">
        <div class="form-group"><label>Quantidade</label><input type="number" name="quantidade" value="0" min="0"></div>
        <div class="form-group"><label>Estoque mínimo</label><input type="number" name="estoque_minimo" value="5" min="0"></div>
        <div class="form-group"><label>Margem %</label><input type="number" name="margem" value="0" step="0.01" min="0"></div>
      </div>
      <div class="form-group"><label>Custo (R$)</label><input type="number" name="custo" value="0" step="0.01" min="0"></div>
      <div class="modal-actions">
        <button type="button" class="btn btn-ghost" data-action="close-modal">Cancelar</button>
        <button type="submit" class="btn btn-primary">Salvar</button>
      </div>
    </form>`);
}

function abrirModalMovimentacao(id) {
  const p = PECAS_DATA.find(x => x.id === id);
  if (!p) return;
  openModal(`Atualizar estoque - ${p.nome}`, `
    <form method="POST" action="/estoque/${id}/movimentacao">
      <input type="hidden" name="_csrf_token" value="${CSRF}">
      <div class="alert a-blue mb16">Estoque atual: <strong>${p.quantidade}</strong> unidades (mínimo: ${p.estoque_minimo})</div>
      <div class="form-row fr2">
        <div class="form-group"><label>Tipo *</label>
          <select name="tipo" id="mov-tipo">
            <option value="entrada">Entrada por compra</option>
            <option value="saida">Saída por uso ou perda</option>
            <option value="ajuste">Ajuste manual</option>
          </select>
        </div>
        <div class="form-group"><label>Quantidade *</label><input type="number" name="quantidade" min="0" value="1" required></div>
      </div>
      <div class="form-group"><label>Justificativa *</label><input type="text" name="justificativa" minlength="5" maxlength="300" required placeholder="Ex: compra, perda ou conferência de estoque"></div>
      <div class="modal-actions">
        <button type="button" class="btn btn-ghost" data-action="close-modal">Cancelar</button>
        <button type="submit" class="btn btn-primary">Confirmar</button>
      </div>
    </form>`);
}

function abrirModalEditarPeca(id) {
  const p = PECAS_DATA.find(x => x.id === id);
  if (!p) return;
  openModal(`Editar produto - ${p.nome}`, `
    <form method="POST" action="/produtos/editar/${id}">
      <input type="hidden" name="_csrf_token" value="${CSRF}">
      <div class="form-row fr2">
        <div class="form-group"><label>Nome *</label><input type="text" name="nome" required autofocus value="${escapeHtml(p.nome || '')}"></div>
        <div class="form-group"><label>Código SKU</label><input type="text" name="codigo" value="${escapeHtml(p.codigo || '')}"></div>
      </div>
      <div class="form-row fr2">
        <div class="form-group"><label>Categoria</label><input type="text" name="categoria" value="${escapeHtml(p.categoria || '')}"></div>
        <div class="form-group"><label>Localização</label><input type="text" name="localizacao" value="${escapeHtml(p.localizacao || '')}"></div>
      </div>
      <div class="form-row fr3">
        <div class="form-group"><label>Corredor</label><input name="corredor" maxlength="50" value="${escapeHtml(p.corredor || '')}"></div>
        <div class="form-group"><label>Prateleira</label><input name="prateleira" maxlength="50" value="${escapeHtml(p.prateleira || '')}"></div>
        <div class="form-group"><label>Posição</label><input name="posicao" maxlength="50" value="${escapeHtml(p.posicao || '')}"></div>
      </div>
      <div class="form-row fr3">
        <div class="form-group"><label>Estoque mínimo</label><input type="number" name="estoque_minimo" value="${p.estoque_minimo || 0}" min="0"></div>
        <div class="form-group"><label>Margem %</label><input type="number" name="margem" value="${p.margem || 0}" step="0.01" min="0"></div>
        <div class="form-group"><label>Custo (R$)</label><input type="number" name="custo" value="${p.custo || 0}" step="0.01" min="0"></div>
      </div>
      <div class="modal-actions">
        <button type="button" class="btn btn-ghost" data-action="close-modal">Cancelar</button>
        <button type="submit" class="btn btn-primary">Salvar</button>
      </div>
    </form>`);
}

function abrirModalLote(id) {
  const p = PECAS_DATA.find(x => x.id === id);
  if (!p) return;
  openModal(`Receber lote - ${p.nome}`, `
    <div class="form-row fr2"><div class="form-group"><label>Código do lote *</label><input id="lot-code" maxlength="100" required></div><div class="form-group"><label>Localização</label><input id="lot-location" maxlength="100"></div></div>
    <div class="form-row fr3"><div class="form-group"><label>Quantidade *</label><input id="lot-quantity" type="number" min="1" value="1"></div><div class="form-group"><label>Custo unitário *</label><input id="lot-cost" type="number" min="0" step="0.01" value="${p.custo || 0}"></div><div class="form-group"><label>Validade</label><input id="lot-expiry" type="date"></div></div>
    <div class="form-group"><label>Justificativa *</label><input id="lot-reason" minlength="5" maxlength="300" value="Entrada de mercadoria"></div>
    <div class="modal-actions"><button type="button" class="btn btn-ghost" data-action="close-modal">Cancelar</button><button type="button" class="btn btn-primary" data-action="peca-lote-salvar" data-id="${id}">Receber lote</button></div>`);
}

async function salvarLote(id, triggerBtn = null) {
  if (triggerBtn) triggerBtn.disabled = true;
  try {
    const payload = {
      codigo: document.getElementById('lot-code')?.value || '',
      localizacao: document.getElementById('lot-location')?.value || '',
      quantidade: parseInt(document.getElementById('lot-quantity')?.value || 0, 10),
      custo_unitario: parseFloat(document.getElementById('lot-cost')?.value || 0),
      validade: document.getElementById('lot-expiry')?.value || '',
      justificativa: document.getElementById('lot-reason')?.value || '',
    };
    const result = await apiFetch('POST', `/api/pecas/${id}/lotes`, payload);
    if (result) location.reload();
  } finally {
    if (triggerBtn) triggerBtn.disabled = false;
  }
}

document.addEventListener('click', (e) => {
  const el = e.target.closest('[data-action]');
  if (!el) return;
  const action = el.getAttribute('data-action');
  if (action === 'peca-nova') return abrirModalNovaPeca();
  if (action === 'peca-movimentar') {
    const id = parseInt(el.getAttribute('data-id'), 10);
    if (id) return abrirModalMovimentacao(id);
  }
  if (action === 'peca-editar') {
    const id = parseInt(el.getAttribute('data-id'), 10);
    if (id) return abrirModalEditarPeca(id);
  }
  if (action === 'peca-lote') {
    const id = parseInt(el.getAttribute('data-id'), 10);
    if (id) return abrirModalLote(id);
  }
  if (action === 'peca-lote-salvar') {
    const id = parseInt(el.getAttribute('data-id'), 10);
    if (id) return salvarLote(id, el);
  }
});

document.addEventListener('DOMContentLoaded', () => {
  const params = new URLSearchParams(window.location.search);
  if (params.get('novo') === '1') abrirModalNovaPeca();
  const editId = parseInt(params.get('editar') || '');
  if (editId) abrirModalEditarPeca(editId);
});
