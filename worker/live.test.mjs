import test from 'node:test';
import assert from 'node:assert/strict';
import worker from './live.js';
const { _shape: shape, _reset: resetTokenForTests } = worker;   // test hooks ride on the default export; a module Worker exports nothing else

const env = { TWITCH_CLIENT_ID: 'id', TWITCH_CLIENT_SECRET: 'sec', CHANNEL: 'ewyoustink', ALLOWED_ORIGINS: 'https://ewyoustink.com' };
const STREAM = { user_login: 'ewyoustink', title: 'Late night', game_name: 'Chess', viewer_count: 12,
  started_at: '2026-12-21T18:00:00Z', thumbnail_url: 'https://cdn/live_user_x-{width}x{height}.jpg' };

function fakeFetch(streams) {
  const calls = [];
  const f = async (url, opts) => {
    calls.push(String(url));
    if (String(url).startsWith('https://id.twitch.tv/oauth2/token')) return Response.json({ access_token: 'tok', expires_in: 3600 });
    return Response.json({ data: streams });
  };
  f.calls = calls; return f;
}
const req = (origin = 'https://ewyoustink.com') => new Request('https://w.example/', { headers: origin ? { Origin: origin } : {} });

test('shape maps a Helix stream and sizes the thumbnail', () => {
  const s = shape(STREAM);
  assert.deepEqual([s.live, s.title, s.game, s.viewers, s.started_at], [true, 'Late night', 'Chess', 12, '2026-12-21T18:00:00Z']);
  assert.match(s.thumb, /live_user_x-640x360\.jpg$/);
});

test('shape of nothing is offline', () => { assert.deepEqual(shape(undefined), { live: false }); });

test('offline channel answers live:false with CORS for an allowed origin', async () => {
  resetTokenForTests(); globalThis.fetch = fakeFetch([]);
  const r = await worker.fetch(req(), env);
  assert.equal(r.status, 200);
  assert.equal(r.headers.get('access-control-allow-origin'), 'https://ewyoustink.com');
  assert.deepEqual(await r.json(), { live: false });
});

test('live channel returns the stream details', async () => {
  resetTokenForTests(); globalThis.fetch = fakeFetch([STREAM]);
  const j = await (await worker.fetch(req(), env)).json();
  assert.equal(j.live, true); assert.equal(j.viewers, 12); assert.equal(j.game, 'Chess');
});

test('an origin that is not allowed gets no CORS header', async () => {
  resetTokenForTests(); globalThis.fetch = fakeFetch([]);
  const r = await worker.fetch(req('https://evil.example'), env);
  assert.equal(r.headers.get('access-control-allow-origin'), null);
});

test('the token is fetched once and reused', async () => {
  resetTokenForTests(); const f = fakeFetch([]); globalThis.fetch = f;
  await worker.fetch(req(), env); await worker.fetch(req(), env);
  assert.equal(f.calls.filter((u) => u.includes('oauth2/token')).length, 1);
});

test('a Twitch failure answers live:false, never an error page', async () => {
  resetTokenForTests(); globalThis.fetch = async () => { throw new Error('down'); };
  const r = await worker.fetch(req(), env);
  assert.equal(r.status, 200); assert.deepEqual(await r.json(), { live: false, error: true });
});

test('OPTIONS preflight is answered', async () => {
  const r = await worker.fetch(new Request('https://w.example/', { method: 'OPTIONS', headers: { Origin: 'https://ewyoustink.com' } }), env);
  assert.equal(r.status, 204);
});
