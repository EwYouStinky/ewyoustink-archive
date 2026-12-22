# ewyoustink stream archive

A static site (`site/`) plus an archiver (`archiver/`) that saves each finished Twitch stream and lists it on the site, alongside your GitHub repositories.

## Pages

`site/index.html` is the gallery front page: a full-screen curved gallery with a glass-lens edge, scroll-driven. It reads `site/data/` (VOD list, chat replay, config, live check) and GitHub repos. Add `?demo` for sample data; `#v<id>` links straight to a stream.

`site/classic.html` is the earlier sticker-book design and `site/gallery/` is a leftover copy of the gallery with the old paths, safe to delete. Serve the `site` folder with a real server (for example `npx http-server site`), not by double-clicking the file: the pages load their data with fetch.

## Preview
`cd site && python3 -m http.server 8000`, then open `http://localhost:8000/?demo` for sample data (the real archive starts empty).

## Set up the archiver
1. **Twitch app:** create one at dev.twitch.tv/console (category: Other). Note the Client ID and generate a Client Secret.
2. **Cloudflare R2:** create a bucket, enable a public URL (or attach a custom domain), and create an API token with read/write on that bucket.
3. **GitHub repository secrets** (Settings, Secrets and variables, Actions): `TWITCH_CLIENT_ID`, `TWITCH_CLIENT_SECRET`, `R2_ENDPOINT` (`https://<account>.r2.cloudflarestorage.com`), `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET`, `R2_PUBLIC_URL`.
4. Push this repo. `.github/workflows/archive.yml` runs every 30 minutes (or run it by hand from the Actions tab), saves new streams and commits `site/data/vods.json`.
5. Set `github_user` in `site/data/config.json` to your GitHub username.

## Your existing VODs (backfill)
The first runs automatically pick up every past broadcast Twitch still has for your channel (it keeps them 7 to 60 days depending on your account, and anything already expired cannot be recovered). To stay inside GitHub's 6-hour job limit, each run saves at most `MAX_PER_RUN` streams (3 by default, set in `.github/workflows/archive.yml`), oldest first so the ones closest to expiring are saved first. The schedule runs every 30 minutes, so the backlog clears over a few hours; to speed it up, start the workflow by hand from the Actions tab. Highlights and uploads are not archived, since Twitch does not expire them.

## Deploy
Cloudflare Pages: connect the repo, build command empty, output directory `site`. Each archive commit redeploys the site.

## Things to know
- **Live banner:** while the channel is on air, a light strip shows across the top (title, game, how long, viewers, a Watch live button) and a LIVE card goes to the front of the stack. By default the site asks decapi.me (a free third-party Twitch helper) and shows what it returns. For fuller details and no third party, deploy `worker/live.js` as a Cloudflare Worker (steps in `worker/README.md`) and put its address in `site/data/config.json` as `"live_api"`. Set `"live_check": false` to turn the check off.
- **Clips:** the archiver also saves your channel's clips (video and thumbnail go to R2 under `clips/`, the list to `site/data/clips.json`). Clips you made are always saved; a viewer's clip is saved once it has `CLIP_MIN_VIEWS` views (3 by default, set in `.github/workflows/archive.yml`), up to `MAX_CLIPS_PER_RUN` new ones per run. The CLIPS tab shows them in the same stack, with a Top clips sort. A stream's player links to its clips, and a clip links back to the exact moment in the stream when that stream is archived. View counts on saved clips refresh on every run.
- **Popular tab:** view counts are read when a stream is archived, so they are a snapshot, not live numbers.
- **Games:** Twitch's API does not return a game for a VOD, so the game filter stays hidden until entries carry a `game` value.
- **Chat replay:** the archiver also saves each stream's chat (via TwitchDownloaderCLI, installed by the workflow) as `vods/<id>.chat.json` in R2, and the player page replays it beside the video, in step with the playhead and when you scrub. If the chat download fails the stream is still archived, just without replay. Emotes load from Twitch's image CDN.
- **R2 CORS (needed for chat replay):** in the bucket's settings add a CORS rule allowing `GET` from your site's address, for example `[{"AllowedOrigins":["https://your-site.pages.dev"],"AllowedMethods":["GET"],"AllowedHeaders":["*"]}]`. Without it the chat file is blocked by the browser.
- **Demo files:** `site/data/sample.mp4` and `chat.sample.json` only power the `?demo` preview and can be deleted.
- Twitch has no official VOD download. The archiver uses `yt-dlp`, which Twitch's terms may not permit; use it at your own risk and on your own channel only.
- Parts of a VOD muted by Twitch for copyrighted music stay muted in the copy.
- A GitHub Actions job is limited to 6 hours and the runner has limited disk; for very long streams run the archiver on a home machine instead (`python -m archiver.archive` with the same environment variables).
- R2 has no download fees; storage is billed per GB per month.

## Tests
`npm install && npm test` (site logic) and `python3 -m pytest` (archiver).
