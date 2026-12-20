const test = require('node:test'); const assert = require('node:assert');
const { setup, vod } = require('./helpers');
setup();
const { findNeighbors, renderPlayer } = require('../js/player.js');
const list = [vod('3'), vod('2'), vod('1')]; // newest first

test('prev is the older stream and next is the newer one', () => {
  const n = findNeighbors(list, '2');
  assert.strictEqual(n.older.id, '1'); assert.strictEqual(n.newer.id, '3');
});
test('unknown id returns null', () => { assert.strictEqual(findNeighbors(list, 'zzz'), null); });
test('unknown id shows not found with a link back', () => {
  const c = document.getElementById('c'); renderPlayer(c, list, 'zzz', '');
  assert.match(c.textContent, /not found/i); assert.ok(c.querySelector('a[href^="index.html"]'));
});
test('known id renders a video element with controls', () => {
  const c = document.getElementById('c'); renderPlayer(c, list, '2', '');
  const v = c.querySelector('video'); assert.ok(v && v.controls);
});
