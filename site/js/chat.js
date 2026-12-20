// Chat replay: shows the chat that was sent at each point of the video.
(function (root) {
  const { el } = typeof module !== 'undefined' ? require('./dom.js') : root.Dom;
  const LIMIT = 150;
  const EMOTE_ID = /^[A-Za-z0-9_]+$/, COLOR = /^#[0-9a-f]{3,8}$/i;

  // number of rows whose offset is at or before t (rows are sorted by offset)
  function upperBound(rows, t) {
    let lo = 0, hi = rows.length;
    while (lo < hi) { const m = (lo + hi) >> 1; if (rows[m][0] <= t) lo = m + 1; else hi = m; }
    return lo;
  }

  function windowAt(rows, t, limit) {
    const end = upperBound(rows, t);
    return rows.slice(Math.max(0, end - limit), end);
  }

  function renderRow(row) {
    const [, name, color, segs] = row;
    const nameEl = el('strong', { class: 'chat-name', text: name });
    if (COLOR.test(color)) nameEl.style.color = `color-mix(in srgb, ${color} 65%, #000)`;
    const body = el('span', { class: 'chat-text' });
    for (const seg of segs) {
      if (Array.isArray(seg) && EMOTE_ID.test(String(seg[0]))) {
        const img = document.createElement('img');
        img.className = 'emote'; img.alt = seg[1]; img.loading = 'lazy';
        img.src = `https://static-cdn.jtvnw.net/emoticons/v2/${seg[0]}/default/dark/1.0`;
        body.append(img);
      } else body.append(document.createTextNode(Array.isArray(seg) ? seg[1] : seg));
    }
    return el('p', { class: 'chat-row' }, nameEl, document.createTextNode(' '), body);
  }

  function attach(video, list, rows) {
    let last = 0, stick = true;
    list.addEventListener('scroll', () => { stick = list.scrollHeight - list.scrollTop - list.clientHeight < 40; });
    function sync() {
      const idx = upperBound(rows, video.currentTime);
      if (idx > last && idx - last <= 100 && list.childElementCount) {
        for (let i = last; i < idx; i++) list.append(renderRow(rows[i]));
      } else if (idx !== last || !list.childElementCount) {
        list.replaceChildren(...windowAt(rows, video.currentTime, LIMIT).map(renderRow));
      }
      last = idx;
      while (list.childElementCount > LIMIT) list.firstChild.remove();
      if (stick) list.scrollTop = list.scrollHeight;
    }
    for (const ev of ['timeupdate', 'seeked', 'loadedmetadata']) video.addEventListener(ev, sync);
    sync();
  }

  const api = { upperBound, windowAt, renderRow, attach };
  if (typeof module !== 'undefined') module.exports = api; else root.Chat = api;
})(typeof window !== 'undefined' ? window : globalThis);
