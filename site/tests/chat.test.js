const test = require('node:test'); const assert = require('node:assert');
const { setup } = require('./helpers');
setup();
const { upperBound, windowAt, renderRow } = require('../js/chat.js');
const rows = [[1, 'A', '#f00', ['a']], [5, 'B', '', ['b']], [9, 'C', '', ['c']]];

test('upperBound counts rows at or before the time', () => {
  assert.strictEqual(upperBound(rows, 0), 0); assert.strictEqual(upperBound(rows, 5), 2); assert.strictEqual(upperBound(rows, 99), 3);
});
test('windowAt returns only the latest rows up to the limit', () => {
  assert.deepStrictEqual(windowAt(rows, 9, 2).map(r => r[1]), ['B', 'C']);
  assert.deepStrictEqual(windowAt(rows, 0, 5), []);
});
test('html in a message renders as text', () => {
  const n = renderRow([1, '<b>x</b>', '', ['<img src=x onerror=alert(1)>']]);
  assert.strictEqual(n.querySelector('img'), null); assert.strictEqual(n.querySelector('b'), null);
  assert.match(n.textContent, /<img src=x onerror=alert\(1\)>/);
});
test('emote segment becomes an image whose alt is the emote name', () => {
  const n = renderRow([1, 'A', '', ['hi ', ['25', 'Kappa']]]);
  const img = n.querySelector('img.emote'); assert.ok(img); assert.strictEqual(img.alt, 'Kappa');
  assert.match(img.src, /emoticons\/v2\/25\//);
});
test('a malformed emote id never becomes a url', () => {
  const n = renderRow([1, 'A', '', [['../../x', 'Bad']]]);
  assert.strictEqual(n.querySelector('img'), null); assert.match(n.textContent, /Bad/);
});
