const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const vm = require('node:vm');

function load(overrides = {}) {
  const document = {
    readyState: 'loading',
    addEventListener() {},
    createElement() { return { classList: { add() {}, remove() {} } }; },
    querySelector() { return null; },
    querySelectorAll() { return []; },
    ...overrides,
  };
  const context = vm.createContext({ window: {}, document });
  for (const file of ['validators.js', 'password-policy.js']) {
    const filename = resolve(__dirname, '../../app/static/js', file);
    vm.runInContext(readFileSync(filename, 'utf8'), context, { filename });
  }
  return { ...context.window, document };
}

function field(value, classes = [], dataset = {}, required = false) {
  const tokens = new Set(classes);
  const children = [];
  return {
    value, dataset, name: 'Teste',
    classList: {
      contains: (token) => tokens.has(token),
      add: (token) => tokens.add(token),
      remove: (token) => tokens.delete(token),
    },
    hasAttribute: (name) => name === 'required' && required,
    closest: () => null,
    parentElement: {
      querySelector: (selector) => selector === '.field-error' ? children[0] : null,
      appendChild: (child) => children.push(child),
    },
    focus() { this.focused = true; },
  };
}

for (const [kind, valid, invalid] of [
  ['email', 'teste@example.com', 'teste@'],
  ['cpf', '529.982.247-25', '529.982.247-26'],
  ['cnpj', '04.252.011/0001-10', '04.252.011/0001-11'],
  ['phone', '(11) 99999-1234', '(20) 99999-1234'],
  ['cep', '12345-678', '00000-000'],
  ['cpf-cnpj', '529.982.247-25', '123'],
]) {
  test(`${kind}: aceita formato válido e rejeita entrada inválida`, () => {
    const { DJValidators } = load();
    assert.equal(DJValidators.validateField(field(valid, [`validate-${kind}`])), true);
    const input = field(invalid, [`validate-${kind}`]);
    assert.equal(DJValidators.validateField(input), false);
    assert.equal(input.classList.contains('input-error'), true);
    input.value = valid;
    assert.equal(DJValidators.validateField(input), true);
    assert.equal(input.classList.contains('input-error'), false);
  });
}

test('senha: indicador e validação concordam sobre os requisitos', () => {
  const { DJValidators, ZokyoPasswordPolicy } = load();
  for (const password of ['Forte#902', 'Curta1!', 'semmaiuscula1!', 'SEMMINUSCULA1!',
    'SemNumero!', 'SemEspecial1', 'password', 'PASSWORD', '  Forte#902  ']) {
    const rules = ZokyoPasswordPolicy.passwordRules(password);
    assert.equal(DJValidators.passwordErrors(password).length === 0,
      Object.values(rules).every(Boolean), password);
  }
  assert.equal(DJValidators.passwordErrors('  Forte#902  ').length, 0);
  assert.equal(ZokyoPasswordPolicy.passwordRules('').common, false);
});

test('limites de comprimento e confirmação usam o valor correto', () => {
  const { DJValidators, document } = load();
  assert.equal(DJValidators.validateField(field('ab', [], { min: '3' })), false);
  assert.equal(DJValidators.validateField(field('abcd', [], { max: '3' })), false);
  assert.equal(DJValidators.validateField(field(' abc ', [], { min: '3', max: '3' })), true);
  document.querySelector = () => ({ value: 'Forte#902 ' });
  assert.equal(DJValidators.validateField(field('Forte#902', [], { match: '#senha' })), false);
  assert.equal(DJValidators.validateField(field('Forte#902 ', [], { match: '#senha' })), true);
});

test('formulário inclui required nativo, valida todos e foca o primeiro erro', () => {
  const { DJValidators } = load();
  const required = field('   ', [], {}, true);
  const email = field('invalido', ['validate-email']);
  const form = {
    querySelectorAll(selector) {
      return [required, email].filter((input) =>
        input === email || selector.split(',').some((part) => part.trim() === '[required]'));
    },
    querySelector() { return [required, email].find((input) => input.classList.contains('input-error')); },
  };
  assert.equal(DJValidators.validate(form), false);
  assert.equal(required.classList.contains('input-error'), true);
  assert.equal(email.classList.contains('input-error'), true);
  assert.equal(required.focused, true);
  required.value = 'preenchido';
  email.value = 'teste@example.com';
  assert.equal(DJValidators.validate(form), true);
});

test('documentos e telefones rejeitam comprimentos e dígitos verificadores inválidos', () => {
  const { DJValidators } = load();
  for (const [kind, values] of [
    ['cpf', ['1', '11111111111', '52998224825']],
    ['cnpj', ['1', '11111111111111', '04252011000120']],
    ['cpf-cnpj', ['11111111111', '11111111111111', '04.252.011/0001-10']],
    ['phone', ['1', '1199999999999', '11899991234', '1191234567', '1133334444']],
  ]) {
    for (const value of values) {
      const valid = (kind === 'cpf-cnpj' && value === '04.252.011/0001-10') || value === '1133334444';
      assert.equal(DJValidators.validateField(field(value, [`validate-${kind}`])), valid, `${kind}: ${value}`);
    }
  }
});

test('campos vazios opcionais, mensagens com label e indicador de senha', () => {
  const { DJValidators } = load();
  assert.equal(DJValidators.validateField(field('')), true);
  assert.equal(DJValidators.validateField(field(' ', ['validate-required'])), false);
  const input = field('', [], { label: 'Nome' }, true);
  assert.equal(DJValidators.validateField(input), false);
  assert.equal(input.parentElement.querySelector('.field-error').textContent, 'Nome é obrigatório.');
  input.dataset = {};
  input.closest = () => ({ querySelector: () => ({ textContent: 'Nome *' }) });
  assert.equal(DJValidators.validateField(input), false);
  assert.equal(input.parentElement.querySelector('.field-error').textContent, 'Nome é obrigatório.');
  input.closest = () => ({ querySelector: () => null });
  input.name = '';
  assert.equal(DJValidators.validateField(input), false);
  assert.equal(input.parentElement.querySelector('.field-error').textContent, 'Campo é obrigatório.');
  const password = field('fraca', ['validate-password']);
  const indicator = {};
  const originalQuery = password.parentElement.querySelector;
  password.parentElement.querySelector = (selector) => selector === '.password-strength' ? indicator : originalQuery(selector);
  assert.equal(DJValidators.validateField(password), false);
  assert.equal(indicator.textContent, 'Muito fraca');
  password.value = 'Forte#902';
  assert.equal(DJValidators.validateField(password), true);
  assert.equal(indicator.textContent, 'Forte');
  const withoutIndicator = field('fraca', ['validate-password']);
  assert.equal(DJValidators.validateField(withoutIndicator), false);
  withoutIndicator.value = 'Forte#902';
  assert.equal(DJValidators.validateField(withoutIndicator), true);
});

test('eventos de blur, input e submit preservam feedback e impedem envio inválido', () => {
  const listeners = {};
  const submissions = {};
  const ready = [];
  const required = field(' ', [], {}, true);
  required.matches = (selector) => selector.includes('[required]');
  const password = field('', ['validate-password']);
  const indicator = {};
  password.matches = () => true;
  password.parentElement.querySelector = () => indicator;
  const form = {
    querySelectorAll: () => [required],
    querySelector: () => required,
    addEventListener: (name, callback) => { submissions[name] = callback; },
  };
  load({
    addEventListener: (name, callback) => {
      if (name === 'DOMContentLoaded') ready.push(callback);
      else listeners[name] = callback;
    },
    querySelectorAll: (selector) => selector === 'form[data-validate]' ? [form] : [],
  });
  ready.forEach((callback) => callback());
  listeners.blur({ target: required });
  assert.equal(required.classList.contains('input-error'), true);
  listeners.blur({ target: { matches: () => false } });
  listeners.blur({ target: {} });
  listeners.input({ target: password });
  assert.equal(indicator.textContent, '');
  assert.equal(indicator.className, 'password-strength');
  password.value = 'Forte#902';
  listeners.input({ target: password });
  assert.equal(indicator.textContent, 'Forte');
  listeners.input({ target: required });
  listeners.input({ target: {} });
  let prevented = 0;
  const event = { preventDefault() { prevented++; }, stopPropagation() { prevented++; } };
  submissions.submit(event);
  assert.equal(prevented, 2);
  assert.equal(required.focused, true);
  required.value = 'Nome';
  submissions.submit(event);
  assert.equal(prevented, 2);
});

test('política visual atualiza pontuação e requisitos durante a digitação', () => {
  for (const readyState of ['loading', 'complete']) {
    const listeners = {};
    const input = { value: '', addEventListener: (name, callback) => { listeners[name] = callback; } };
    const rules = ['length', 'uppercase', 'lowercase', 'number', 'special', 'common'].map((name) => {
      const classes = new Set();
      return { dataset: { passwordRule: name }, classes,
        classList: { toggle(token, enabled) { if (enabled) classes.add(token); else classes.delete(token); } } };
    });
    const score = {};
    const policy = {
      dataset: {}, closest: () => ({ querySelector: () => input }),
      querySelectorAll: () => rules, querySelector: () => score,
    };
    const orphans = [{ closest: () => null }, { closest: () => ({ querySelector: () => null }) }];
    load({ readyState,
      addEventListener: (name, callback) => { listeners[name] = callback; },
      querySelectorAll: () => [policy, ...orphans],
    });
    if (readyState === 'loading') listeners.DOMContentLoaded();
    assert.equal(policy.dataset.strength, '0');
    assert.equal(score.textContent, 'Digite uma senha para conferir');
    assert.equal(rules.some((rule) => rule.classes.has('is-invalid')), false);
    input.value = 'fraca';
    listeners.input();
    assert.equal(policy.dataset.strength, '2');
    assert.equal(rules[0].classes.has('is-invalid'), true);
    input.value = 'Forte#902';
    listeners.input();
    assert.equal(score.textContent, '6 de 6 requisitos atendidos');
    assert.equal(rules.every((rule) => rule.classes.has('is-valid')), true);
    policy.querySelector = () => null;
    listeners.input();
  }
});
