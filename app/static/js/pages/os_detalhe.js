/**
 * pages/os_detalhe.js
 * Lógica do detalhe da OS: envio de WhatsApp pela Meta Cloud API ou link manual.
 */

async function enviarWhatsApp() {
  if (!OS_DATA || !OS_DATA.id) return;

  const btn = document.getElementById('btn-whatsapp');
  if (btn) {
    btn.disabled = true;
    btn.textContent = 'Enviando...';
  }

  try {
    const resp = await fetch(`/api/os/${OS_DATA.id}/whatsapp`, {
      method: 'POST',
      credentials: 'same-origin',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': document.querySelector('meta[name="csrf-token"]')?.content || ''
      }
    });

    const data = await resp.json().catch(() => ({}));

    if (resp.status === 401) {
      showToast('Sessão expirada. Faça login novamente.', 'amber');
      if (location.pathname !== '/login') location.href = '/login';
      return;
    }
    if (resp.status === 403) {
      showToast('Acesso negado.', 'red');
      return;
    }

    if (data.erro || !resp.ok) {
      showToast('Erro: ' + (data.erro || 'Não foi possível enviar a mensagem.'), 'red');
      return;
    }

    if (data.modo === 'whatsapp_cloud' && data.sucesso) {
      showToast('Mensagem aceita pela Meta. Acompanhe a confirmação de entrega no histórico.', 'green');
      return;
    }

    if (data.requires_manual_review) {
      showToast(data.aviso || 'Sem confirmação. Confira o envio antes de tentar novamente.', 'amber');
      return;
    }

    if (data.link) {
      window.open(data.link, '_blank', 'noopener,noreferrer');
      if (data.modo === 'simulacao') {
        showToast('WhatsApp aberto. Clique em Enviar no app.', 'blue');
      } else {
        showToast('Envio automático indisponível. Abrindo wa.me.', 'amber');
      }
    }

  } catch (err) {
    showToast('Erro de conexão: ' + err.message, 'red');
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = 'WhatsApp';
    }
  }
}

window.removerPecaOS = async function removerPecaOS(osId, pecaId, triggerBtn = null) {
  if (!confirm('Remover esta peça da OS?')) return;
  if (triggerBtn) triggerBtn.disabled = true;
  try {
    const tipo = triggerBtn?.dataset.tipo;
    const response = await fetch(`/api/os/${osId}/pecas/${pecaId}${tipo === 'avulsa' ? '?tipo=avulsa' : ''}`, {
      method: 'DELETE',
      credentials: 'same-origin',
      headers: {
        'Accept': 'application/json',
        'Content-Type': 'application/json',
        'X-CSRFToken': document.querySelector('meta[name="csrf-token"]')?.content || '',
      },
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      showToast(data.erro || 'Não foi possível remover a peça.', 'red');
      return;
    }
    location.reload();
  } finally {
    if (triggerBtn) triggerBtn.disabled = false;
  }
}
