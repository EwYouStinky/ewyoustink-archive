const test = require('node:test'); const assert = require('node:assert');
const { setup, vod } = require('./helpers');
setup();
const { filterVods, renderLibrary, formatDuration } = require('../js/vods.js');

test('empty list shows the empty state', () => {
  const c = document.getElementById('c');
  renderLibrary(c, []);
  assert.match(c.textContent, /No streams archived yet/);
});
test('query matches title case-insensitively', () => {
  const r = filterVods([vod('1', { title: 'Speedrun Night' }), vod('2')], { query: 'speedRUN' });
  assert.deepStrictEqual(r.map(v => v.id), ['1']);
});
test('game filter narrows results', () => {
  const r = filterVods([vod('1', { game: 'Go' }), vod('2')], { game: 'Go' });
  assert.deepStrictEqual(r.map(v => v.id), ['1']);
});
test('html in a title renders as text', () => {
  const c = document.getElementById('c');
  renderLibrary(c, [vod('1', { title: '<img src=x onerror=alert(1)>' })]);
  assert.strictEqual(c.querySelector('img[src="x"]'), null);
  assert.match(c.textContent, /<img src=x onerror=alert\(1\)>/);
});
test('duration formats as h m', () => { assert.strictEqual(formatDuration(3725), '1h 2m'); assert.strictEqual(formatDuration(90), '1m'); });

const { sortVods } = require('../js/vods.js');
test('recent sorts newest first', () => {
  const r = sortVods([vod('1', { date: '2026-01-01T00:00:00Z' }), vod('2', { date: '2026-06-01T00:00:00Z' })], 'recent');
  assert.deepStrictEqual(r.map(v => v.id), ['2', '1']);
});
test('popular sorts by views and tolerates missing views', () => {
  const r = sortVods([vod('1', { views: 5 }), vod('2'), vod('3', { views: 50 })], 'popular');
  assert.deepStrictEqual(r.map(v => v.id), ['3', '1', '2']);
});
test('sorting never mutates the input', () => {
  const a = [vod('1', { views: 1 }), vod('2', { views: 9 })]; sortVods(a, 'popular');
  assert.strictEqual(a[0].id, '1');
});
