const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const vm = require('node:vm');

function load(parts = []) {
  const calls = [];
  const context = vm.createContext({
    PECAS_DATA: parts,
    document: { querySelector: () => null, addEventListener() {} },
    openModal: (title, html) => calls.push({ title, html }),
  });
  const file = resolve(__dirname, '../../app/static/js/pages/estoque.js');
  vm.runInContext(readFileSync(file, 'utf8'), context, { filename: file });
  return { context, calls };
}

test('cadastro de peça apresenta endereço estruturado opcional com limites', () => {
  const { context, calls } = load();
  context.abrirModalNovaPeca();
  assert.equal(calls.length, 1);
  for (const field of ['corredor', 'prateleira', 'posicao']) {
    assert.match(calls[0].html, new RegExp(`name="${field}" maxlength="50" value=""`));
  }
  assert.match(calls[0].html, /name="localizacao"/);
});

test('edição escapa endereços e conserva localização livre', () => {
  const { context, calls } = load([{ id: 1, nome: 'Peça', corredor: '<img src=x>',
    prateleira: '" autofocus onfocus="alert(1)', posicao: "A'&B", localizacao: 'Livre' }]);
  context.abrirModalEditarPeca(1);
  const html = calls[0].html;
  assert.match(html, /&lt;img src=x&gt;/);
  assert.match(html, /&quot; autofocus onfocus=&quot;alert\(1\)/);
  assert.match(html, /A&#039;&amp;B/);
  assert.match(html, /name="localizacao" value="Livre"/);
  assert.doesNotMatch(html, /<img src=x>/);
});

test('peças legadas abrem endereço vazio e ID inexistente não abre modal', () => {
  const { context, calls } = load([{ id: 1, nome: 'Legada' }]);
  context.abrirModalEditarPeca(99);
  assert.equal(calls.length, 0);
  context.abrirModalEditarPeca(1);
  for (const field of ['corredor', 'prateleira', 'posicao']) {
    assert.match(calls[0].html, new RegExp(`name="${field}" maxlength="50" value=""`));
  }
});
