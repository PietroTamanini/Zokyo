const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');

const css = file => readFileSync(resolve(__dirname, `../../app/static/css/${file}`), 'utf8');
const themeCss = css('settings/theme.css');
const buttonsCss = css('components/buttons.css');
const cardsCss = css('components/cards.css');
const badgesCss = css('components/badges.css');
const formsCss = css('components/forms.css');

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
      ['.b-red', '--red-text', '--red-g'],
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
}

test('primary buttons and gradient headers use shared theme tokens', () => {
  assert.match(buttonsCss, /\.btn-primary\s*\{[^}]*background:\s*var\(--blue-dk\)/s);
  assert.match(buttonsCss, /\.btn-primary\s*\{[^}]*color:\s*var\(--text-on-primary\)/s);
  assert.match(cardsCss, /\.card-header-gradient\s*\{[^}]*background:\s*var\(--blue-dk\)/s);
  assert.match(cardsCss, /\.card-header-gradient \.card-title\s*\{[^}]*color:\s*var\(--text-on-primary\)/s);
});
