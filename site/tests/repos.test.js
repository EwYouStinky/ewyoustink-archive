const test = require('node:test'); const assert = require('node:assert');
const { setup } = require('./helpers');
setup();
const { loadRepos, renderRepos } = require('../js/repos.js');

const repo = (name, o = {}) => ({ name, description: 'd', language: 'JS', stargazers_count: 1,
  pushed_at: '2026-12-01T00:00:00Z', html_url: 'https://github.com/u/' + name, fork: false, ...o });
const okFetch = (data) => async () => ({ ok: true, json: async () => data });

test('forks are filtered out', async () => {
  const r = await loadRepos('u', okFetch([repo('a'), repo('b', { fork: true })]));
  assert.deepStrictEqual(r.map(x => x.name), ['a']);
});
test('failed fetch renders the fallback with a profile link', async () => {
  const c = document.getElementById('c');
  const r = await loadRepos('u', async () => { throw new Error('offline'); });
  renderRepos(c, r, 'u');
  assert.strictEqual(r, null);
  assert.strictEqual(c.querySelector('a').href, 'https://github.com/u');
});
test('rate-limited response is treated as a failure', async () => {
  assert.strictEqual(await loadRepos('u', async () => ({ ok: false, status: 403 })), null);
});
test('description with html renders as text', () => {
  const c = document.getElementById('c');
  renderRepos(c, [repo('a', { description: '<b onclick=x>hi</b>' })], 'u');
  assert.strictEqual(c.querySelector('b'), null);
  assert.match(c.textContent, /<b onclick=x>hi<\/b>/);
});
