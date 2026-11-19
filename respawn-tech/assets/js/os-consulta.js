(() => {
  const form=document.querySelector('#os-form'), result=document.querySelector('#os-result');
  if(!form||!result)return;
  const apiBase=String(window.RESPAWN_SITE?.apiBase||'').replace(/\/$/,'');
  const digits=v=>String(v||'').replace(/\D/g,'');
  const escape=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#039;'}[c]));
  const date=v=>{if(!v)return 'Ainda não definido';const d=new Date(/^\d{4}-\d{2}-\d{2}$/.test(v)?v+'T12:00:00':v);return Number.isNaN(d.getTime())?'Ainda não definido':d.toLocaleDateString('pt-BR');};
  function state(type,html){result.className=`result-panel is-${type}`;result.innerHTML=html;result.hidden=false;}
  form.addEventListener('submit',async event=>{
    event.preventDefault();const button=form.querySelector('[type=submit]');if(button.disabled)return;
    const numero=digits(form.elements.numero.value),documento=digits(form.elements.documento.value);
    const validNumber=numero.length>0&&numero.length<=10,validDocument=[11,14].includes(documento.length);
    form.elements.numero.setAttribute('aria-invalid',String(!validNumber));form.elements.documento.setAttribute('aria-invalid',String(!validDocument));
    if(!validNumber||!validDocument){state('warn','<strong>Confira os dados.</strong><span>Informe um número de OS com até 10 dígitos e o CPF com 11 dígitos ou CNPJ com 14 dígitos usado no atendimento.</span>');(!validNumber?form.elements.numero:form.elements.documento).focus();return;}
    button.disabled=true;button.textContent='Consultando…';form.setAttribute('aria-busy','true');
    state('loading','<strong>Buscando sua OS…</strong><span>Aguarde enquanto consultamos o atendimento.</span>');
    const controller=new AbortController();const timeout=setTimeout(()=>controller.abort(),15000);
    try{
      const response=await fetch(`${apiBase}/api/public/os-consulta`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({numero,documento}),signal:controller.signal,cache:'no-store'});
      const payload=await response.json();
      if(response.status>=500||response.status===429)throw new Error('Unavailable');
      if(!response.ok||!payload.status){state('warn',`<strong>Não encontramos essa OS.</strong><span>${escape(payload.message||'Confira o número e o documento informado.')}</span>`);return;}
      const os=payload.result;if(!os||typeof os!=='object')throw new Error('Invalid response');
      const warranty=os.garantia_dias===null||os.garantia_dias===undefined?'Consulte a equipe':`${escape(os.garantia_dias)} dias`;
      state('success',`<div class="result-head"><div><span>Ordem de serviço</span><strong>OS #${escape(os.numero)}</strong></div><b>${escape(os.status_label||os.status||'Em atendimento')}</b></div><div class="result-grid"><div><span>Cliente</span><strong>${escape(os.cliente||'Não informado')}</strong></div><div><span>Equipamento</span><strong>${escape(os.equipamento||'Não informado')}</strong></div><div><span>Entrada</span><strong>${date(os.entrada)}</strong></div><div><span>Previsão</span><strong>${date(os.previsao)}</strong></div><div><span>Saída</span><strong>${date(os.saida)}</strong></div><div><span>Garantia</span><strong>${warranty}</strong></div></div><p>Para mais detalhes, <a href="https://wa.me/5547999596049" target="_blank" rel="noopener noreferrer">fale com a equipe pelo WhatsApp ↗</a>.</p>`);
    }catch{state('error','<strong>Não foi possível consultar agora.</strong><span>Tente novamente em instantes ou fale com a equipe da Respawn.</span>');}
    finally{clearTimeout(timeout);button.disabled=false;button.textContent='Consultar OS ↗';form.removeAttribute('aria-busy');}
  });
})();
