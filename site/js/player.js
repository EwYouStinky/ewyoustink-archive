(function (root) {
  const { el } = typeof module !== 'undefined' ? require('./dom.js') : root.Dom;
  const V = typeof module !== 'undefined' ? require('./vods.js') : root.VodLib;

  function findNeighbors(vods, id) {
    const i = vods.findIndex(v => v.id === id);
    if (i < 0) return null;
    return { vod: vods[i], newer: vods[i - 1] || null, older: vods[i + 1] || null };
  }

  function renderPlayer(container, vods, id, qs) {
    const n = findNeighbors(vods, id);
    if (!n) {
      container.replaceChildren(el('h1', { text: 'Not found' }),
        el('p', { class: 'lead', text: 'That stream is not in the archive.' }),
        el('a', { class: 'btn btn--yellow', href: 'index.html' + qs + '#vods', text: 'Back to the archive' }));
      return;
    }
    const v = n.vod;
    const video = el('video', { class: 'player', controls: '', preload: 'metadata' });
    video.controls = true;
    if (v.video_url) video.src = v.video_url;
    if (v.thumb_url) video.poster = v.thumb_url;
    const link = (x, label) => x ? el('a', { class: 'btn btn--white', href: `vod.html?id=${encodeURIComponent(x.id)}${qs.replace('?', '&')}`, text: label }) : null;
    let chatPanel = null, chatList = null;
    if (v.chat_url) {
      chatList = el('div', { class: 'chat-list', role: 'log', 'aria-label': 'Chat replay' });
      chatPanel = el('aside', { class: 'chat' }, el('h2', { class: 'chat-title', text: 'Chat replay' }), chatList);
    }
    container.replaceChildren(
      el('div', { class: chatPanel ? 'watch watch--chat' : 'watch' }, video, chatPanel),
      el('div', { class: 'player-head' },
        el('h1', { text: v.title }),
        el('p', { class: 'card-meta' },
          el('span', { class: 'pill num', text: '#' + V.plateOf(vods, v) }),
          el('span', { class: 'pill num', text: V.fmtDate(v.date) }),
          el('span', { class: 'pill num', text: V.formatDuration(v.duration_s) }),
          typeof v.views === 'number' ? el('span', { class: 'pill num', text: V.fmtViews(v.views) }) : null,
          v.game ? el('span', { class: 'pill', text: v.game }) : null)),
      el('nav', { class: 'player-nav', 'aria-label': 'Neighbouring streams' },
        link(n.older, 'Older stream'), link(n.newer, 'Newer stream'),
        el('a', { class: 'btn btn--yellow', href: 'index.html' + qs + '#vods', text: 'All streams' })));
    if (chatList) loadChat(v.chat_url, video, chatList);
  }

  function loadChat(url, video, list) {
    fetch(url).then(r => r.json()).then(rows => {
      if (!Array.isArray(rows) || !rows.length) { list.append(el('p', { class: 'chat-empty', text: 'No chat was recorded for this stream.' })); return; }
      (typeof module !== 'undefined' ? require('./chat.js') : root.Chat).attach(video, list, rows);
    }).catch(() => list.append(el('p', { class: 'chat-empty', text: 'Chat replay could not be loaded.' })));
  }

  const api = { findNeighbors, renderPlayer };
  if (typeof module !== 'undefined') module.exports = api; else root.Player = api;
})(typeof window !== 'undefined' ? window : globalThis);
