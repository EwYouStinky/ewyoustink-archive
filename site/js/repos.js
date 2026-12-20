(function (root) {
  const { el } = typeof module !== 'undefined' ? require('./dom.js') : root.Dom;
  const KEY = 'repos:';

  async function loadRepos(user, fetchImpl) {
    const f = fetchImpl || root.fetch.bind(root);
    try { const hit = root.sessionStorage && root.sessionStorage.getItem(KEY + user); if (hit) return JSON.parse(hit); } catch (e) {}
    try {
      const res = await f(`https://api.github.com/users/${encodeURIComponent(user)}/repos?sort=pushed&per_page=12`);
      if (!res.ok) return null;
      const repos = (await res.json()).filter(r => !r.fork);
      try { root.sessionStorage && root.sessionStorage.setItem(KEY + user, JSON.stringify(repos)); } catch (e) {}
      return repos;
    } catch (e) { return null; }
  }

  function renderRepos(container, repos, user) {
    if (!repos || !repos.length) {
      container.replaceChildren(el('p', { class: 'empty' },
        document.createTextNode(repos ? 'No public repositories yet. ' : 'Repositories could not be loaded right now. '),
        el('a', { href: `https://github.com/${user}`, text: 'Open the GitHub profile.' })));
      return;
    }
    container.replaceChildren(...repos.map((r, i) => el('a', { class: 'repo c' + (i % 4), href: r.html_url },
      el('h3', { text: r.name }),
      el('p', { class: 'repo-desc', text: r.description || 'No description.' }),
      el('p', { class: 'card-meta' },
        el('span', { class: 'pill', text: r.language || 'Mixed' }),
        el('span', { class: 'pill num', text: `${r.stargazers_count} stars` }),
        el('span', { class: 'pill num', text: 'Pushed ' + new Date(r.pushed_at).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) })))));
  }

  const api = { loadRepos, renderRepos };
  if (typeof module !== 'undefined') module.exports = api; else root.Repos = api;
})(typeof window !== 'undefined' ? window : globalThis);
