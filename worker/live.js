// Cloudflare Worker: is the channel live right now? Answers JSON the site reads.
// Secrets (set in Cloudflare, never in the repo): TWITCH_CLIENT_ID, TWITCH_CLIENT_SECRET.
// Variables: CHANNEL (default ewyoustink), ALLOWED_ORIGINS (comma list; default your site).
let token = null;      // { value, exp }
let cached = null;     // { body, exp }
const TTL_MS = 20000;  // many visitors share one Twitch lookup per 20 seconds

function resetTokenForTests() { token = null; cached = null; }

function shape(s) {
  if (!s) return { live: false };
  return {
    live: true, title: s.title || '', game: s.game_name || '', viewers: Number(s.viewer_count) || 0,
    started_at: s.started_at || '', thumb: String(s.thumbnail_url || '').replace('{width}', '640').replace('{height}', '360'),
  };
}

async function appToken(env) {
  if (token && token.exp > Date.now() + 60000) return token.value;
  const r = await fetch('https://id.twitch.tv/oauth2/token?' + new URLSearchParams({
    client_id: env.TWITCH_CLIENT_ID, client_secret: env.TWITCH_CLIENT_SECRET, grant_type: 'client_credentials' }), { method: 'POST' });
  if (!r.ok) throw new Error('token ' + r.status);
  const j = await r.json();
  token = { value: j.access_token, exp: Date.now() + (Number(j.expires_in) || 3600) * 1000 };
  return token.value;
}

async function lookup(env) {
  const channel = (env.CHANNEL || 'ewyoustink').toLowerCase();
  const r = await fetch('https://api.twitch.tv/helix/streams?user_login=' + encodeURIComponent(channel),
    { headers: { 'Client-Id': env.TWITCH_CLIENT_ID, Authorization: 'Bearer ' + await appToken(env) } });
  if (r.status === 401) token = null;
  if (!r.ok) throw new Error('streams ' + r.status);
  const j = await r.json();
  return shape((j.data || []).find((s) => String(s.user_login).toLowerCase() === channel && s.type !== 'rerun'));
}

function cors(req, env) {
  const allowed = (env.ALLOWED_ORIGINS || 'https://ewyoustink.com').split(',').map((x) => x.trim());
  const origin = req.headers.get('Origin');
  const h = { 'Content-Type': 'application/json', 'Cache-Control': 'public, max-age=15', Vary: 'Origin' };
  if (origin && allowed.includes(origin)) { h['Access-Control-Allow-Origin'] = origin; h['Access-Control-Allow-Methods'] = 'GET'; }
  return h;
}

export default {
  _shape: shape, _reset: resetTokenForTests,   // used by the tests only
  async fetch(req, env) {
    const headers = cors(req, env);
    if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers });
    if (cached && cached.exp > Date.now()) return new Response(cached.body, { headers });
    let body;
    try { body = JSON.stringify(await lookup(env)); cached = { body, exp: Date.now() + TTL_MS }; }
    catch (e) { return new Response(JSON.stringify({ live: false, error: true }), { headers }); }
    return new Response(body, { headers });
  },
};
