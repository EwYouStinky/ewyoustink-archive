(function (root) {
  function el(tag, props, ...kids) {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(props || {})) {
      if (k === 'class') n.className = v;
      else if (k === 'text') n.textContent = v;
      else n.setAttribute(k, v);
    }
    for (const k of kids) if (k) n.append(k);
    return n;
  }
  function renderEmpty(container, message) {
    container.replaceChildren(el('p', { class: 'empty', text: message }));
  }
  const api = { el, renderEmpty };
  if (typeof module !== 'undefined') module.exports = api;
  else root.Dom = api;
})(typeof window !== 'undefined' ? window : globalThis);
