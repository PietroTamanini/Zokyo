/* Enforce execution of every V8 function/range in the two validation modules. */
const { spawnSync } = require('node:child_process');
const { mkdtempSync, readdirSync, readFileSync, rmSync } = require('node:fs');
const { tmpdir } = require('node:os');
const { join, resolve } = require('node:path');
const { pathToFileURL } = require('node:url');

const root = resolve(__dirname, '..');
const targets = new Set(['validators.js', 'password-policy.js'].map((name) =>
  pathToFileURL(join(root, 'app/static/js', name)).href));
const directory = mkdtempSync(join(tmpdir(), 'zokyo-validator-coverage-'));
let failed = false;
try {
  const result = spawnSync(process.execPath, [join(root, 'tests/js/validators.test.js')], {
    cwd: root,
    stdio: 'inherit',
    env: { ...process.env, NODE_V8_COVERAGE: directory },
  });
  if (result.error || result.status !== 0) {
    failed = true;
  } else {
    const seen = new Set();
    for (const filename of readdirSync(directory).filter((name) => name.endsWith('.json'))) {
      const coverage = JSON.parse(readFileSync(join(directory, filename), 'utf8'));
      for (const script of coverage.result.filter((item) => targets.has(item.url))) {
        seen.add(script.url);
        for (const fn of script.functions) {
          for (const range of fn.ranges) {
            if (range.count === 0) {
              console.error(`Uncovered V8 range: ${script.url} ${fn.functionName} (${range.startOffset}-${range.endOffset})`);
              failed = true;
            }
          }
        }
      }
    }
    for (const target of targets) {
      if (!seen.has(target)) {
        console.error(`Missing coverage: ${target}`);
        failed = true;
      }
    }
    if (!failed) console.log('Validator coverage OK: all V8 functions and ranges executed in both modules.');
  }
} finally {
  rmSync(directory, { recursive: true, force: true });
}
process.exitCode = failed ? 1 : 0;
