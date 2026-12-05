const CSRF = document.querySelector('meta[name="csrf-token"]')?.content || '';

function escapeAttr(value) {
  return String(value || '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');
}

function hojeLocalISO(now = new Date()) {
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');
  const d = String(now.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

function abrirModalNovaTransacao() {
  const hoje = hojeLocalISO();
  openModal('Receber ou pagar', `
    <form method="POST" action="/financeiro/nova">
      <input type="hidden" name="_csrf_token" value="${escapeAttr(CSRF)}">
      <div class="form-row fr2">
        <div class="form-group"><label>Tipo *</label>
          <select name="tipo">
            <option value="receita">Receita</option>
            <option value="despesa">Despesa</option>
          </select>
        </div>
        <div class="form-group"><label>Categoria</label>
          <select name="categoria">
            <option value="servico">Serviço</option>
            <option value="peca">Peça</option>
            <option value="aluguel">Aluguel</option>
            <option value="salario">Salário</option>
            <option value="fornecedor">Fornecedor</option>
            <option value="imposto">Imposto</option>
            <option value="outros">Outros</option>
          </select>
        </div>
      </div>
      <div class="form-group"><label>Descrição *</label><input type="text" name="descricao" required autofocus placeholder="Ex: Reparo notebook Dell"></div>
      <div class="form-row fr2">
        <div class="form-group"><label>Valor (R$) *</label><input type="number" name="valor" step="0.01" min="0" inputmode="decimal" required></div>
        <div class="form-group"><label>Vencimento</label><input type="date" name="data_vencimento" value="${hoje}"></div>
      </div>
      <div class="form-row fr2">
        <div class="form-group"><label>Status</label>
          <select name="status">
            <option value="pendente">Pendente</option>
            <option value="pago">Pago</option>
          </select>
        </div>
        <div class="form-group"><label>Forma de pagamento</label>
          <select name="forma_pagamento">
            <option value="">Selecione</option>
            <option value="Dinheiro">Dinheiro</option><option value="PIX">PIX</option>
            <option value="Cartao Debito">Cartão de débito</option><option value="Cartao Credito">Cartão de crédito</option>
            <option value="Transferencia">Transferência</option>
          </select>
        </div>
      </div>
      <div class="form-row fr3">
        <div class="form-group"><label>Parcelas</label><input type="number" name="parcelas" value="1" min="1" max="60"></div>
        <div class="form-group"><label>Recorrência</label><select name="recorrencia"><option value="">Não recorrente</option><option value="mensal">Mensal</option></select></div>
        <div class="form-group"><label>Comissão %</label><input type="number" name="comissao_percentual" value="0" min="0" max="100" step="0.01"></div>
      </div>
      <div class="modal-actions">
        <button type="button" class="btn btn-ghost" data-action="close-modal">Cancelar</button>
        <button type="submit" class="btn btn-primary">Salvar</button>
      </div>
    </form>`);
}

document.addEventListener('click', (e) => {
  const el = e.target.closest('[data-action]');
  if (!el) return;
  if (el.getAttribute('data-action') === 'transacao-nova') {
    return abrirModalNovaTransacao();
  }
});

document.addEventListener('DOMContentLoaded', () => {
  const params = new URLSearchParams(window.location.search);
  if (params.get('novo') === '1') abrirModalNovaTransacao();
});
