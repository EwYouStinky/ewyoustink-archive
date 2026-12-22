# Live status worker (optional)

A tiny Cloudflare Worker that tells the site whether the channel is live, with the stream title, game and viewer count. Without it the site falls back to decapi.me, which gives less detail and depends on a third party.

## Set up (about five minutes, no command line)
1. Cloudflare dashboard, Workers & Pages, Create, Create Worker. Name it `eys-live`, deploy the starter, then Edit code.
2. Delete the starter code and paste in the whole of `worker/live.js`. Deploy.
3. On the Worker, Settings, Variables and Secrets, add:
   - Secret `TWITCH_CLIENT_ID` (same Client ID as in your GitHub secrets)
   - Secret `TWITCH_CLIENT_SECRET`
   - Text `CHANNEL` = `ewyoustink`
   - Text `ALLOWED_ORIGINS` = `https://ewyoustink.com,https://ewyoustink-archive.abregochris09.workers.dev`
   Type these into Cloudflare yourself; never paste them into a chat.
4. Copy the Worker's address (`https://eys-live.<your-subdomain>.workers.dev`).
5. In `site/data/config.json` add `"live_api": "<that address>"`, commit and push.

Open the Worker's address in a browser: it answers `{"live":false}` when you are offline.

`node --test worker/live.test.mjs` runs its tests.
