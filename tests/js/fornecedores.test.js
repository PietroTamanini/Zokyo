const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const vm = require('node:vm');

function loadFornecedores(suppliers = []) {
  const calls = [];
  const context = vm.createContext({
    FORNECEDORES_DATA: suppliers,
    formatarCNPJ: (v) => v,
    formatarTelefone: (v) => v,
    formatarCEP: (v) => v,
    document: {
      querySelector: () => ({ content: 'csrf-"<x>' }),
      addEventListener() {},
    },
    window: { location: { search: '' } },
    openModal: (title, html) => calls.push({ title, html }),
  });
  const file = resolve(__dirname, '../../app/static/js/pages/fornecedores.js');
  vm.runInContext(readFileSync(file, 'utf8'), context, { filename: file });
  return { context, calls };
}

test('edição de fornecedor escapa atributos HTML contra XSS e ignora ID inexistente', () => {
  const { context, calls } = loadFornecedores([{
    id: 7,
    nome: 'Fornecedor " ><img src=x onerror=alert(1)>',
    cnpj: '12345678000199',
    telefone: '47999990000',
    email: 'a"b@c.com',
    cep: '89010000',
    endereco: "Rua 'A' & <B>",
    cidade: 'Joinville" onclick="x()',
  }]);

  context.abrirModalEditarFornecedor(999);
  assert.equal(calls.length, 0);

  context.abrirModalEditarFornecedor(7);
  assert.equal(calls.length, 1);
  const html = calls[0].html;
  assert.doesNotMatch(html, /<img src=x/);
  assert.match(html, /&quot; &gt;&lt;img src=x/);
  assert.match(html, /Rua &#039;A&#039; &amp; &lt;B&gt;/);
  assert.match(html, /Joinville&quot; onclick=&quot;x\(\)/);
  assert.match(html, /value="csrf-&quot;&lt;x&gt;"/);
});
