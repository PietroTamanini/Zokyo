document.addEventListener('DOMContentLoaded', () => {
  const form = document.getElementById('login-form');
  const password = document.getElementById('senha');
  const toggle = document.getElementById('toggle-password');
  const caps = document.getElementById('caps-lock-status');
  const submit = document.getElementById('login-submit');

  const defaultSubmitText = submit?.textContent || 'Entrar';

  toggle?.addEventListener('click', () => {
    if (!password) return;
    const visible = password.type === 'text';
    password.type = visible ? 'password' : 'text';
    toggle.textContent = visible ? 'Mostrar' : 'Ocultar';
    toggle.setAttribute('aria-pressed', String(!visible));
    password.focus();
  });

  const updateCaps = event => {
    if (!caps) return;
    const active = Boolean(event.getModifierState?.('CapsLock'));
    caps.hidden = !active;
  };
  password?.addEventListener('keydown', updateCaps);
  password?.addEventListener('keyup', updateCaps);
  password?.addEventListener('blur', () => { if (caps) caps.hidden = true; });

  form?.addEventListener('submit', () => {
    form.setAttribute('aria-busy', 'true');
    if (submit) {
      submit.disabled = true;
      submit.textContent = 'Entrando...';
    }
  });

  window.addEventListener('pageshow', (event) => {
    if (!event.persisted) return;
    form?.removeAttribute('aria-busy');
    if (submit) {
      submit.disabled = false;
      submit.textContent = defaultSubmitText;
    }
  });
});
