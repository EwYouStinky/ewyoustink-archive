const { JSDOM } = require('jsdom');
function setup() {
  const dom = new JSDOM('<!doctype html><body><div id="c"></div></body>');
  global.window = dom.window; global.document = dom.window.document;
  delete require.cache[require.resolve('../js/dom.js')];
  return dom;
}
const vod = (id, o = {}) => ({ id, title: 'Title ' + id, game: 'Chess', date: '2026-12-01T00:00:00Z',
  duration_s: 3725, video_url: 'v.mp4', thumb_url: '', ...o });
module.exports = { setup, vod };
