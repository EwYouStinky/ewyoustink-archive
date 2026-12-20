(function () {
  const { renderEmpty, el } = Dom;
  const demo = new URLSearchParams(location.search).has('demo');
  const qs = demo ? '?demo' : '';
  const getJson = (u) => fetch(u).then(r => r.json()).catch(() => null);

  async function isLive(channel) {
    try {
      const r = await fetch(`https://decapi.me/twitch/uptime/${encodeURIComponent(channel)}`);
      const t = (await r.text()).trim();
      return r.ok && t !== '' && !/offline|not found|error/i.test(t);
    } catch (e) { return false; }
  }

  async function main() {
    const cfg = (await getJson('data/config.json')) || {};
    const user = cfg.github_user && cfg.github_user !== 'CHANGE_ME' ? cfg.github_user : null;
    const vods = (await getJson(demo ? 'data/vods.sample.json' : 'data/vods.json')) || [];
    const channel = cfg.channel || 'ewyoustink';
    for (const id of ['twitch-link', 'f-twitch', 'live-link']) document.getElementById(id).href = 'https://twitch.tv/' + channel;
    if (user) document.getElementById('f-github').href = 'https://github.com/' + user;

    const stats = document.getElementById('stats');
    stats.replaceChildren(vods.length
      ? el('span', { class: 'pill num', text: `${vods.length} stream${vods.length === 1 ? '' : 's'} archived` })
      : el('span', { class: 'pill', text: 'The archive starts with the next stream' }),
      vods.length ? el('span', { class: 'pill num', text: 'Last archived ' + VodLib.fmtDate(vods[0].date) }) : null);

    const grid = document.getElementById('grid'), q = document.getElementById('q'), game = document.getElementById('game');
    const games = [...new Set(vods.map(v => v.game).filter(Boolean))].sort();
    if (games.length) { game.hidden = false; games.forEach(g => game.append(el('option', { value: g, text: g }))); }
    let sort = 'recent';
    const draw = () => VodLib.renderLibrary(grid, VodLib.sortVods(VodLib.filterVods(vods, { query: q.value, game: game.value }), sort), { all: vods, qs });
    q.addEventListener('input', draw); game.addEventListener('change', draw);
    document.querySelectorAll('.tabs button').forEach(b => b.addEventListener('click', () => {
      sort = b.dataset.sort;
      document.querySelectorAll('.tabs button').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
      draw();
    }));
    draw();

    const repoBox = document.getElementById('repo-list');
    if (!user) renderEmpty(repoBox, 'Add the GitHub username in data/config.json to list repositories here.');
    else Repos.renderRepos(repoBox, await Repos.loadRepos(user), user);

    if (cfg.live_check !== false && await isLive(channel)) document.getElementById('live').hidden = false;
  }
  main();
})();
