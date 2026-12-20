(function (root) {
  const D = typeof module !== 'undefined' ? require('./dom.js') : root.Dom;
  const { el, renderEmpty } = D;

  function formatDuration(s) {
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
    return h ? `${h}h ${m}m` : `${m}m`;
  }
  const fmtDate = (iso) => new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
  const fmtViews = (n) => n >= 1000 ? (n / 1000).toFixed(n >= 10000 ? 0 : 1).replace(/\.0$/, '') + 'K views' : `${n} view${n === 1 ? '' : 's'}`;

  function filterVods(vods, { query = '', game = '' } = {}) {
    const q = query.trim().toLowerCase();
    return vods.filter(v => (!q || v.title.toLowerCase().includes(q)) && (!game || v.game === game));
  }

  function sortVods(vods, mode) {
    const by = mode === 'popular' ? (a, b) => (b.views || 0) - (a.views || 0) : (a, b) => b.date.localeCompare(a.date);
    return [...vods].sort(by);
  }

  // numbers count up from the oldest stream
  const plateOf = (all, v) => String(all.length - all.findIndex(x => x.id === v.id)).padStart(3, '0');

  function card(v, all, qs, i) {
    const thumb = el('div', { class: 'thumb' },
      el('span', { class: 'thumb-num', text: plateOf(all, v), 'aria-hidden': 'true' }));
    if (v.thumb_url) {
      const img = document.createElement('img'); img.src = v.thumb_url; img.alt = ''; img.loading = 'lazy';
      img.addEventListener('error', () => img.remove(), { once: true });
      thumb.prepend(img);
    }
    thumb.append(el('span', { class: 'num-tag num', text: '#' + plateOf(all, v) }),
      el('span', { class: 'dur num', text: formatDuration(v.duration_s) }));
    const meta = el('p', { class: 'card-meta' },
      el('span', { class: 'pill num', text: fmtDate(v.date) }),
      typeof v.views === 'number' ? el('span', { class: 'pill num', text: fmtViews(v.views) }) : null,
      v.game ? el('span', { class: 'pill', text: v.game }) : null);
    return el('a', { class: 'card c' + (i % 4), href: `vod.html?id=${encodeURIComponent(v.id)}${qs}` },
      thumb, el('div', { class: 'card-body' }, el('h3', { text: v.title }), meta));
  }

  function renderLibrary(container, vods, { all = vods, qs = '' } = {}) {
    if (!vods.length) {
      renderEmpty(container, all.length ? 'No streams match that search.' : 'No streams archived yet. The first one appears here when a stream ends.');
      return;
    }
    container.replaceChildren(...vods.map((v, i) => card(v, all, qs, i)));
  }

  const api = { sortVods, filterVods, renderLibrary, formatDuration, fmtDate, fmtViews, plateOf };
  if (typeof module !== 'undefined') module.exports = api; else root.VodLib = api;
})(typeof window !== 'undefined' ? window : globalThis);
