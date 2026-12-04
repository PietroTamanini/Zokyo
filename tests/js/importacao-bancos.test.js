const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const vm = require('node:vm');

function loadImportacao({ apiImpl, fetchImpl } = {}) {
  const listeners = {};
  const typeListeners = [];
  const fileListeners = [];
  const networkFields = [{ hidden: true }];
  const fileFields = [{ hidden: true }];
  const els = {
    'external-db-type': { value: 'firebird', addEventListener: (_t, fn) => typeListeners.push(fn) },
    'external-db-file': { files: [], addEventListener: (_t, fn) => fileListeners.push(fn) },
    'external-db-path': { value: '', placeholder: '' },
    'external-db-user': { value: '' },
    'external-db-password': { value: '' },
    'external-db-charset': { value: '' },
    'external-db-host': { value: '' },
    'external-db-port': { value: '' },
    'external-db-name': { value: '' },
    'external-profile': { value: 'auto' },
    'external-delimiter': { value: ',' },
    'external-sheet': { value: '' },
    'external-import-context': { dataset: { organizationId: '3' } },
    'external-path-label': { textContent: '' },
    'external-user-label': { textContent: '' },
    'external-status': { textContent: '', className: '' },
    'external-output': { textContent: '' },
    'external-commit-btn': { disabled: true },
  };
  const context = vm.createContext({
    document: {
      getElementById: (id) => els[id] || null,
      querySelector: (sel) => (sel === 'meta[name="csrf-token"]' ? { content: 'csrf-imp' } : null),
      querySelectorAll: (sel) => (
        sel === '.external-connection-fields' ? networkFields
          : sel === '.external-file-fields' ? fileFields : []
      ),
      addEventListener: (t, fn) => { (listeners[t] = listeners[t] || []).push(fn); },
    },
    FormData: class { append() {} },
    confirm: () => true,
    apiCall: apiImpl || (async () => ({ ok: true, data: { success: true } })),
    fetch: fetchImpl || (async () => ({ ok: true, json: async () => ({ success: true, database_path: '/instance/import_uploads/a.csv', filename: 'a.csv' }) })),
  });
  const file = resolve(__dirname, '../../app/static/js/pages/importacao_bancos.js');
  vm.runInContext(readFileSync(file, 'utf8'), context, { filename: file });
  listeners.DOMContentLoaded.forEach((fn) => fn());
  return { context, els, networkFields, fileFields, typeListeners, fileListeners };
}

test('importacao_bancos.js alterna campos por origem e limpa upload anterior ao trocar de arquivo', async () => {
  let uploadCount = 0;
  const env = loadImportacao({
    fetchImpl: async () => {
      uploadCount += 1;
      return {
        ok: true,
        json: async () => ({
          success: true,
          database_path: `/instance/import_uploads/file-${uploadCount}.csv`,
          filename: `file-${uploadCount}.csv`,
        }),
      };
    },
  });

  env.els['external-db-type'].value = 'mysql';
  env.typeListeners.forEach((fn) => fn());
  assert.equal(env.networkFields[0].hidden, false);
  assert.equal(env.fileFields[0].hidden, true);

  env.els['external-db-type'].value = 'csv';
  env.typeListeners.forEach((fn) => fn());
  assert.equal(env.networkFields[0].hidden, true);
  assert.equal(env.fileFields[0].hidden, false);

  env.els['external-db-file'].files = [{ name: 'primeiro.csv' }];
  await env.context.externalPreview();
  assert.equal(uploadCount, 1);
  assert.equal(env.els['external-db-path'].value, '/instance/import_uploads/file-1.csv');
  assert.equal(env.els['external-commit-btn'].disabled, false);

  // Trocar de arquivo deve invalidar o upload antigo e desabilitar commit até nova prévia
  env.els['external-db-file'].files = [{ name: 'segundo.csv' }];
  env.fileListeners.forEach((fn) => fn());
  assert.equal(env.els['external-db-path'].value, '');
  assert.equal(env.els['external-commit-btn'].disabled, true);

  await env.context.externalPreview();
  assert.equal(uploadCount, 2);
  assert.equal(env.els['external-db-path'].value, '/instance/import_uploads/file-2.csv');
});
