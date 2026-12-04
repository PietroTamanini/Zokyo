const test = require('node:test');
const assert = require('node:assert/strict');
const { readdirSync, readFileSync } = require('node:fs');
const { join, resolve } = require('node:path');

const css = file => readFileSync(resolve(__dirname, `../../app/static/css/${file}`), 'utf8');
const themeCss = css('settings/theme.css');
const buttonsCss = css('components/buttons.css');
const cardsCss = css('components/cards.css');
const badgesCss = css('components/badges.css');
const formsCss = css('components/forms.css');
const miscCss = css('components/misc.css');
const tablesCss = css('components/tables.css');
const serviceOrderCss = css('components/service-order.css');
const errorsCss = css('errors.css');
const publicCss = css('components/public.css');
const clientPortalCss = css('components/client-portal.css');

function declarations(source, selector) {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const match = source.match(new RegExp(`${escaped}\\s*\\{([^}]+)\\}`));
  assert.ok(match, `CSS selector not found: ${selector}`);
  return new Map([...match[1].matchAll(/((?:--)?[\w-]+)\s*:\s*([^;]+);/g)].map(([, key, value]) => [key, value.trim()]));
}

function colorFrom(value, variables) {
  const reference = value.match(/^var\((--[\w-]+)\)$/);
  const color = reference ? variables.get(reference[1]) : value;
  assert.match(color || '', /^#[\da-f]{6}$/i, `Expected a six digit color, got ${color}`);
  return color;
}

function compositeHex(color, surface) {
  if (color.startsWith('#')) return color;
  const values = color.match(/^rgba\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*([\d.]+)\s*\)$/);
  assert.ok(values, `Unsupported background color: ${color}`);
  const alpha = Number(values[4]);
  const channels = values.slice(1, 4).map(Number);
  const base = surface.slice(1).match(/../g).map(value => parseInt(value, 16));
  const blended = channels.map((channel, index) => Math.round(channel * alpha + base[index] * (1 - alpha)));
  return `#${blended.map(value => value.toString(16).padStart(2, '0')).join('')}`;
}

function luminance(hex) {
  const channels = hex.slice(1).match(/../g).map(value => parseInt(value, 16) / 255);
  const linear = channels.map(value => value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4);
  return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2];
}

function contrast(foreground, background) {
  const values = [luminance(foreground), luminance(background)].sort((a, b) => b - a);
  return (values[0] + 0.05) / (values[1] + 0.05);
}

for (const [theme, successToken, dangerToken] of [
  ['dark', '--text-on-success', '--text-on-danger'],
  ['light', '--text-on-success', '--text-on-danger'],
]) {
  test(`${theme} theme keeps success and danger button text at WCAG AA contrast`, () => {
    const variables = declarations(themeCss, `[data-theme="${theme}"]`);
    const success = declarations(buttonsCss, '.btn-success');
    const danger = declarations(buttonsCss, '.btn-danger');
    assert.equal(success.get('background'), 'var(--green)');
    assert.equal(success.get('color'), `var(${successToken})`);
    assert.equal(danger.get('background'), 'var(--red)');
    assert.equal(danger.get('color'), `var(${dangerToken})`);

    const successRatio = contrast(colorFrom(variables.get(successToken), variables), colorFrom(variables.get('--green'), variables));
    const dangerRatio = contrast(colorFrom(variables.get(dangerToken), variables), colorFrom(variables.get('--red'), variables));
    assert.ok(successRatio >= 4.5, `success contrast ${successRatio.toFixed(2)}:1`);
    assert.ok(dangerRatio >= 4.5, `danger contrast ${dangerRatio.toFixed(2)}:1`);
  });

  test(`${theme} theme keeps semantic status badges readable and tokenized`, () => {
    const variables = declarations(themeCss, `[data-theme="${theme}"]`);
    const badges = [
      ['.b-blue', '--blue-text', '--blue-glow'],
      ['.b-green', '--green-text', '--green-g'],
      ['.b-red', '--red-text', '--red-g'],
      ['.b-amber', '--amber-text', '--amber-g'],
      ['.b-sky', '--sky-text', '--sky-g'],
      ['.b-indigo', '--indigo-text', '--indigo-g'],
      ['.b-gray', '--gray-badge-text', '--gray-badge-bg'],
    ];
    const surface = variables.get('--surface');

    for (const [selector, foregroundToken, backgroundToken] of badges) {
      const rule = declarations(badgesCss, selector);
      assert.equal(rule.get('color'), `var(${foregroundToken})`);
      assert.equal(rule.get('background'), `var(${backgroundToken})`);
      const foreground = colorFrom(variables.get(foregroundToken), variables);
      const background = compositeHex(variables.get(backgroundToken), surface);
      const ratio = contrast(foreground, background);
      assert.ok(ratio >= 4.5, `${selector} contrast ${ratio.toFixed(2)}:1`);
    }
  });

  test(`${theme} theme keeps all password strength labels at WCAG AA contrast`, () => {
    const variables = declarations(themeCss, `[data-theme="${theme}"]`);
    const surface = colorFrom(variables.get('--surface'), variables);

    for (let strength = 1; strength <= 5; strength += 1) {
      const token = `--password-strength-${strength}`;
      const rule = declarations(formsCss, `.strength-${strength}`);
      assert.equal(rule.get('color'), `var(${token})`);
      const foreground = colorFrom(variables.get(token), variables);
      const ratio = contrast(foreground, surface);
      assert.ok(ratio >= 4.5, `strength ${strength} contrast ${ratio.toFixed(2)}:1`);
    }
  });

  test(`${theme} theme keeps alerts, toasts, form errors, and blue table cells at WCAG AA contrast`, () => {
    const variables = declarations(themeCss, `[data-theme="${theme}"]`);
    const surface = colorFrom(variables.get('--surface'), variables);
    const surface2 = colorFrom(variables.get('--surface2'), variables);

    const semanticBoxes = [
      ['.a-blue', '--blue-text', '--blue-glow'],
      ['.a-green', '--green-text', '--green-g'],
      ['.a-red', '--red-text', '--red-g'],
      ['.a-amber', '--amber-text', '--amber-g'],
      ['.toast-blue', '--blue-text', '--blue-glow'],
      ['.toast-green', '--green-text', '--green-g'],
      ['.toast-red', '--red-text', '--red-g'],
      ['.toast-amber', '--amber-text', '--amber-g'],
    ];
    for (const [selector, fgToken, bgToken] of semanticBoxes) {
      const rule = declarations(miscCss, selector);
      assert.equal(rule.get('color'), `var(${fgToken})`);
      assert.equal(rule.get('background'), `var(${bgToken})`);
      const ratio = contrast(colorFrom(variables.get(fgToken), variables), compositeHex(variables.get(bgToken), surface));
      assert.ok(ratio >= 4.5, `${selector} contrast ${ratio.toFixed(2)}:1`);
    }

    assert.equal(declarations(formsCss, '.field-error').get('color'), 'var(--red-text)');
    assert.equal(declarations(formsCss, '.input-hint.error').get('color'), 'var(--red-text)');
    assert.equal(declarations(miscCss, '.password-error').get('color'), 'var(--red-text)');
    assert.equal(declarations(serviceOrderCss, '.notification-error').get('color'), 'var(--red-text)');
    assert.equal(declarations(tablesCss, '.td-blue').get('color'), 'var(--blue-text)');

    const redOnSurface2 = contrast(colorFrom(variables.get('--red-text'), variables), surface2);
    const blueOnSurface = contrast(colorFrom(variables.get('--blue-text'), variables), surface);
    assert.ok(redOnSurface2 >= 4.5, `red text on surface2 contrast ${redOnSurface2.toFixed(2)}:1`);
    assert.ok(blueOnSurface >= 4.5, `blue text on surface contrast ${blueOnSurface.toFixed(2)}:1`);
  });
}

test('standalone error pages keep primary button and tone colors at WCAG AA contrast', () => {
  const buttonRule = declarations(errorsCss, '.zk-error-button-primary');
  assert.equal(buttonRule.get('background'), 'var(--error-blue)');
  assert.equal(buttonRule.get('color'), 'var(--error-on-primary)');

  for (const selector of [':root', '[data-theme="dark"]']) {
    const vars = declarations(errorsCss, selector);
    const bg = colorFrom(vars.get('--error-bg'), vars);
    const btnRatio = contrast(colorFrom(vars.get('--error-on-primary'), vars), colorFrom(vars.get('--error-blue'), vars));
    const textRatio = contrast(colorFrom(vars.get('--error-text'), vars), bg);
    const mutedRatio = contrast(colorFrom(vars.get('--error-muted'), vars), bg);
    const dangerRatio = contrast(colorFrom(vars.get('--error-danger'), vars), bg);
    const warningRatio = contrast(colorFrom(vars.get('--error-warning'), vars), bg);
    assert.ok(btnRatio >= 4.5, `${selector} error primary button ${btnRatio.toFixed(2)}:1`);
    assert.ok(textRatio >= 4.5, `${selector} error text ${textRatio.toFixed(2)}:1`);
    assert.ok(mutedRatio >= 4.5, `${selector} error muted ${mutedRatio.toFixed(2)}:1`);
    assert.ok(dangerRatio >= 4.5, `${selector} error danger ${dangerRatio.toFixed(2)}:1`);
    assert.ok(warningRatio >= 4.5, `${selector} error warning ${warningRatio.toFixed(2)}:1`);
  }
});

test('public portal and client area keep status, notice, error, and buttons readable in light and dark modes', () => {
  const lightVars = declarations(publicCss, ':root');
  const darkMediaMatch = clientPortalCss.match(/@media\s*\(prefers-color-scheme:\s*dark\)\s*\{([\s\S]+)\}\s*$/);
  assert.ok(darkMediaMatch, 'dark media query missing in client-portal.css');
  const darkVars = new Map([...lightVars, ...declarations(darkMediaMatch[1], ':root')]);

  const resolvePublic = (value, vars) => {
    let current = value;
    while (current && /^var\(--[\w-]+\)$/.test(current)) {
      current = vars.get(current.slice(4, -1));
    }
    return colorFrom(current, vars);
  };

  for (const [mode, vars] of [['light', lightVars], ['dark', darkVars]]) {
    const pairs = [
      ['status', '--public-status-text', '--public-status-bg'],
      ['notice', '--public-notice-text', '--public-notice-bg'],
      ['notice link', '--public-blue', '--public-notice-bg'],
      ['error', '--public-error-text', '--public-error-bg'],
      ['primary button', '--public-on-primary', '--public-button-bg'],
      ['reject button', '--public-red', '--public-reject-bg'],
    ];
    for (const [label, fgToken, bgToken] of pairs) {
      const ratio = contrast(resolvePublic(vars.get(fgToken), vars), resolvePublic(vars.get(bgToken), vars));
      assert.ok(ratio >= 4.5, `${mode} public ${label} contrast ${ratio.toFixed(2)}:1`);
    }
  }
});

test('primary buttons and gradient headers use shared theme tokens', () => {
  assert.match(buttonsCss, /\.btn-primary\s*\{[^}]*background:\s*var\(--blue-dk\)/s);
  assert.match(buttonsCss, /\.btn-primary\s*\{[^}]*color:\s*var\(--text-on-primary\)/s);
  assert.match(cardsCss, /\.card-header-gradient\s*\{[^}]*background:\s*var\(--blue-dk\)/s);
  assert.match(cardsCss, /\.card-header-gradient \.card-title\s*\{[^}]*color:\s*var\(--text-on-primary\)/s);
});

test('CSS rules outside token declarations avoid literal hex colors', () => {
  const cssRoot = resolve(__dirname, '../../app/static/css');
  const collect = (dir) => readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = join(dir, entry.name);
    return entry.isDirectory() ? collect(full) : entry.name.endsWith('.css') ? [full] : [];
  });
  for (const file of collect(cssRoot)) {
    const stripped = readFileSync(file, 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
    for (const line of stripped.split(/\r?\n/)) {
      if (/^\s*--[\w-]+\s*:/.test(line)) continue;
      assert.doesNotMatch(line, /#[\da-f]{3,8}\b/i, `Literal hex color outside token declaration in ${file}: ${line.trim()}`);
    }
  }
});

test('laudo form organizes long technical sections into navigable steps and fixes Portuguese microcopy', () => {
  const read = (rel) => readFileSync(resolve(__dirname, `../../${rel}`), 'utf8');
  const laudoForm = read('app/templates/pages/laudo_form.html');
  for (const step of ['identificacao', 'avaliacao', 'diagnostico', 'conclusao']) {
    assert.match(laudoForm, new RegExp(`data-laudo-step="${step}"`));
  }
  assert.match(laudoForm, /id="laudo-etapa-identificacao"/);
  assert.match(laudoForm, /id="laudo-etapa-\{\{ section_key \}\}"/);
  for (const group of ['avaliacao', 'diagnostico', 'conclusao']) {
    assert.match(laudoForm, new RegExp(`\\('${group}',`));
  }
  assert.doesNotMatch(laudoForm, /PDF\?Depois/);

  const laudoDetalhe = read('app/templates/pages/laudo_detalhe.html');
  for (const expected of ['Inspeção visual', 'Instrumentos e métodos', 'Medições', 'Causa provável', 'Recomendações', 'Riscos e limitações', 'Justificativa obrigatória']) {
    assert.ok(laudoDetalhe.includes(expected), `Missing corrected label in laudo_detalhe.html: ${expected}`);
  }
  assert.ok(read('app/templates/pages/laudo_templates.html').includes('Versões existentes'));
  assert.ok(read('app/templates/pages/usuarios.html').includes('Mapa de permissões'));
  assert.ok(read('app/templates/pages/site_config.html').includes('Aqui você envia'));
  assert.ok(read('app/static/js/pages/os_form.js').includes('Nenhuma peça encontrada'));
  assert.ok(read('app/static/js/pages/os_form.js').includes('Cliente rápido'));
  assert.ok(read('app/static/js/pages/os_detalhe.js').includes('Envio automático indisponível'));
  assert.ok(read('app/static/js/pages/clientes.js').includes('Erro no formulário.'));
});

test('templates include CSP nonces on inline style and executable script tags, and fix public tracking and transaction form', () => {
  const templatesRoot = resolve(__dirname, '../../app/templates');
  const collect = (dir) => readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = join(dir, entry.name);
    return entry.isDirectory() ? collect(full) : entry.name.endsWith('.html') ? [full] : [];
  });
  for (const file of collect(templatesRoot)) {
    const content = readFileSync(file, 'utf8');
    for (const match of content.matchAll(/<(style|script)\b([^>]*)>/gi)) {
      const attrs = match[2] || '';
      if (/\bsrc\s*=/i.test(attrs)) continue;
      if (/type\s*=\s*["']application\/ld\+json["']/i.test(attrs)) continue;
      assert.match(attrs, /\bnonce\s*=/i, `Missing CSP nonce on <${match[1]}> in ${file}`);
    }
    for (const match of content.matchAll(/<(div|span|p)\b([^>]*\baria-label\s*=[^>]*)>/gi)) {
      const attrs = match[2] || '';
      assert.match(attrs, /\brole\s*=/i, `Generic <${match[1]}> with aria-label needs an explicit role in ${file}`);
    }
  }

  const txForm = readFileSync(resolve(__dirname, '../../app/templates/pages/zokyo_transacao_form.html'), 'utf8');
  assert.doesNotMatch(txForm, /var\(--(?:ink|muted|line)\b/);
  assert.match(txForm, /color:var\(--text\)/);
  assert.match(txForm, /background:var\(--surface2\)/);

  const tracking = readFileSync(resolve(__dirname, '../../app/templates/pages/public_tracking.html'), 'utf8');
  const trackingScript = tracking.match(/<script\b[^>]*>([\s\S]*?)<\/script>/i)?.[1] || '';
  assert.ok(trackingScript.length > 0, 'public_tracking.html must include inline script');
  assert.doesNotMatch(trackingScript, /\.innerHTML\s*=/);
  assert.doesNotMatch(trackingScript, /\bcontent\.whatsapp\b/);
  assert.match(tracking, /role="alert"/);

  const ajuda = readFileSync(resolve(__dirname, '../../app/templates/pages/ajuda.html'), 'utf8');
  assert.doesNotMatch(ajuda, /b-yellow/);
  assert.match(ajuda, /block breadcrumb/);

  for (const stepFile of ['step_1.html', 'step_2.html']) {
    const html = readFileSync(resolve(__dirname, `../../app/templates/pages/onboarding/${stepFile}`), 'utf8');
    const openFieldsets = (html.match(/<fieldset\b/gi) || []).length;
    const closeFieldsets = (html.match(/<\/fieldset>/gi) || []).length;
    const openLegends = (html.match(/<legend\b/gi) || []).length;
    const closeLegends = (html.match(/<\/legend>/gi) || []).length;
    assert.equal(openFieldsets, closeFieldsets, `Unbalanced fieldset in ${stepFile}`);
    assert.equal(openLegends, closeLegends, `Unbalanced legend in ${stepFile}`);
  }

  assert.match(buttonsCss, /\.btn-secondary\s*\{/);
  assert.match(css('components/empty.css'), /\.empty-state\s*\{/);
  assert.match(css('zokyo-extensions.css'), /\.zokyo-onboarding-container\s*\{/);
  assert.match(css('zokyo-extensions.css'), /\.pipeline-item\s*\{/);
  assert.match(css('components/forms.css'), /\.form-grid\s*\{/);
  assert.match(css('components/forms.css'), /\.check-row\s*\{/);
  assert.match(css('components/stats.css'), /\.stat-money\s*\{/);
  assert.ok(declarations(themeCss, '[data-theme="dark"]').get('--border-strong'), 'dark theme must define --border-strong');
  assert.ok(declarations(themeCss, '[data-theme="light"]').get('--border-strong'), 'light theme must define --border-strong');

  const publicSite = readFileSync(resolve(__dirname, '../../app/templates/pages/public_site.html'), 'utf8');
  assert.doesNotMatch(publicSite, /\bstyle\s*=/i, 'public_site.html should avoid inline style attributes for strict CSP');
  assert.match(publicSite, /\.skip-link:focus\s*\{/);

  const baseTemplate = readFileSync(resolve(__dirname, '../../app/templates/base.html'), 'utf8');
  assert.match(baseTemplate, /if\s*\(\s*drawerWasOpen\s*\)\s*closeSidebar\(\)/);
  assert.match(css('base/reset.css'), /@media\s*\(\s*prefers-reduced-motion:\s*reduce\s*\)/);

  const cfgTemplate = readFileSync(resolve(__dirname, '../../app/templates/pages/configuracoes.html'), 'utf8');
  assert.doesNotMatch(cfgTemplate, /querySelector\(`\.tab-btn\[data-tab="\$\{initialTab\}"\]`\)/);
  assert.match(cfgTemplate, /document\.hidden/);

  const checklistsTemplate = readFileSync(resolve(__dirname, '../../app/templates/pages/checklists.html'), 'utf8');
  assert.match(checklistsTemplate, /addEventListener\('submit'/);

  const vendasTemplate = readFileSync(resolve(__dirname, '../../app/templates/pages/vendas_form.html'), 'utf8');
  assert.match(vendasTemplate, /addEventListener\('change',\s*refresh\)/);
  assert.match(txForm, /addEventListener\('change',\s*refresh\)/);

  const sidebarTemplate = readFileSync(resolve(__dirname, '../../app/templates/partials/_sidebar.html'), 'utf8');
  assert.match(sidebarTemplate, /class="nav-home-group"/);
  for (const mod of ['atendimento', 'agenda', 'oficina', 'financeiro', 'documentos', 'administracao']) {
    assert.match(sidebarTemplate, new RegExp(`data-nav-module="${mod}"`), `Missing sidebar group ${mod}`);
  }
  assert.match(sidebarTemplate, /id="nav-atendimento"/);
  assert.match(sidebarTemplate, /class="nav-sublabel">Ordens de serviço</);
  assert.match(sidebarTemplate, /class="nav-sublabel">Cadastros</);
  assert.match(sidebarTemplate, /class="nav-sublabel">Peças e suprimentos</);
  assert.match(sidebarTemplate, /Tour guiado/);
  assert.match(css('zokyo-extensions.css'), /\.tour-highlights\s*\{/);
  assert.match(css('zokyo-extensions.css'), /\.tour-progress-bar\s*\{/);
  assert.match(css('zokyo-extensions.css'), /\.tour-spotlight\s*\{/);
  assert.match(css('zokyo-extensions.css'), /\.tour-submodules\s*\{/);
  assert.match(css('zokyo-extensions.css'), /\.tour-screen-pill\s*\{/);
  assert.match(css('zokyo-extensions.css'), /\.tour-screen-heading\s*\{/);
  assert.match(css('zokyo-extensions.css'), /\.tour-howto li::before\s*\{/);
  const tourTemplate = readFileSync(resolve(__dirname, '../../app/templates/partials/_product_tour.html'), 'utf8');
  assert.match(tourTemplate, /id="tour-submodules"/);
  assert.match(tourTemplate, /<h3[^>]*id="tour-screen-title"/);
  assert.match(tourTemplate, /id="tour-spotlight-hole"/);
  assert.ok(declarations(themeCss, '[data-theme="dark"]').get('--tour-bg'), 'dark theme must define --tour-bg');
  assert.ok(declarations(themeCss, '[data-theme="light"]').get('--tour-bg'), 'light theme must define --tour-bg');
  assert.ok(declarations(themeCss, '[data-theme="dark"]').get('--tour-spotlight-dim'), 'dark theme must define --tour-spotlight-dim');
  assert.ok(declarations(themeCss, '[data-theme="light"]').get('--tour-spotlight-dim'), 'light theme must define --tour-spotlight-dim');
});
