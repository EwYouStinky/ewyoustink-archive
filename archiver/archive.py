"""Archive new Twitch VODs: download, upload to R2, record in site/data/vods.json."""
import json
import mimetypes
import os
import re
import subprocess
import sys
import tempfile

import requests

from archiver.index_store import load_index, merge_vod, save_index

INDEX_PATH = os.path.join(os.path.dirname(__file__), "..", "site", "data", "vods.json")


def paginate(fetch_page, max_pages: int = 50) -> list:
    """Collect every item from a cursor-paged API. fetch_page(cursor) -> (items, next_cursor)."""
    items, cursor = [], None
    for _ in range(max_pages):
        page, cursor = fetch_page(cursor)
        items.extend(page)
        if not cursor:
            break
    return items


def pick_batch(vods: list[dict], limit: int) -> list[dict]:
    """Oldest first, so the VODs closest to Twitch's expiry are saved first. limit 0 = all."""
    ordered = sorted(vods, key=lambda v: v["date"])
    return ordered[:limit] if limit else ordered


def fetch_new_vods(client, known_ids: set[str]) -> list[dict]:
    return [v for v in client.list_videos() if v["id"] not in known_ids and not v["live"]]


def process_vod(vod: dict, downloader, uploader, chat_fetcher=None) -> dict | None:
    try:
        path = downloader(vod["source_url"])
        url = uploader(path, f"vods/{vod['id']}.mp4")
    except Exception as exc:  # any failure: write nothing, retry next run
        print(f"skip {vod['id']}: {exc}", file=sys.stderr)
        return None
    entry = {k: v for k, v in vod.items() if k not in ("source_url", "live")}
    entry["video_url"] = url
    if chat_fetcher:
        try:  # chat is optional: a failure here never blocks the VOD
            entry["chat_url"] = uploader(chat_fetcher(vod["id"]), f"vods/{vod['id']}.chat.json")
        except Exception as exc:
            print(f"no chat for {vod['id']}: {exc}", file=sys.stderr)
    return entry


def content_type_for(key: str) -> str:
    return "application/json" if key.endswith(".json") else (mimetypes.guess_type(key)[0] or "application/octet-stream")


def compact_chat(raw: dict) -> list[list]:
    """TwitchDownloaderCLI json -> rows of [offset_s, name, colour, segments], sorted by time.
    A segment is plain text, or [emote_id, emote_name]."""
    rows = []
    for c in raw.get("comments", []):
        msg = c.get("message") or {}
        segs = []
        for f in msg.get("fragments") or []:
            emo = f.get("emoticon")
            segs.append([str(emo["emoticon_id"]), f["text"]] if emo and emo.get("emoticon_id") else f["text"])
        rows.append([round(float(c["content_offset_seconds"]), 1),
                     (c.get("commenter") or {}).get("display_name", ""),
                     msg.get("user_color") or "", segs])
    return sorted(rows, key=lambda r: r[0])


def download_chat(vod_id: str) -> str:
    """Fetch a VOD's chat with TwitchDownloaderCLI and write the compact json."""
    d = tempfile.mkdtemp()
    raw_path = os.path.join(d, "raw.json")
    subprocess.run(["TwitchDownloaderCLI", "chatdownload", "--id", vod_id, "-o", raw_path], check=True)
    with open(raw_path, encoding="utf-8") as f:
        rows = compact_chat(json.load(f))
    out = os.path.join(d, "chat.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, separators=(",", ":"))
    return out


def _duration_s(text: str) -> int:
    m = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?", text)
    h, mi, s = (int(x or 0) for x in m.groups()) if m else (0, 0, 0)
    return h * 3600 + mi * 60 + s


def normalize_video(v: dict, live: bool) -> dict:
    """Map one Helix video object to the shape the archiver works with."""
    return {
        "id": v["id"], "title": v["title"], "game": "",
        "date": v["created_at"], "duration_s": _duration_s(v["duration"]),
        "views": int(v.get("view_count", 0)),
        "source_url": v["url"],
        "thumb_url": v["thumbnail_url"].replace("%{width}", "640").replace("%{height}", "360"),
        "live": live,
    }


class TwitchClient:
    def __init__(self, channel: str):
        cid, secret = os.environ["TWITCH_CLIENT_ID"], os.environ["TWITCH_CLIENT_SECRET"]
        tok = requests.post("https://id.twitch.tv/oauth2/token", params={
            "client_id": cid, "client_secret": secret, "grant_type": "client_credentials"}, timeout=30)
        tok.raise_for_status()
        self.h = {"Client-Id": cid, "Authorization": f"Bearer {tok.json()['access_token']}"}
        self.channel = channel

    def _page(self, path, **params):
        r = requests.get(f"https://api.twitch.tv/helix/{path}", headers=self.h, params=params, timeout=30)
        r.raise_for_status()
        body = r.json()
        return body["data"], (body.get("pagination") or {}).get("cursor")

    def _get(self, path, **params):
        return self._page(path, **params)[0]

    def list_videos(self) -> list[dict]:
        uid = self._get("users", login=self.channel)[0]["id"]
        live = bool(self._get("streams", user_id=uid))
        vids = paginate(lambda c: self._page("videos", user_id=uid, type="archive", first=100,
                                             **({"after": c} if c else {})))
        return [normalize_video(v, live=live and i == 0) for i, v in enumerate(vids)]


def download(url: str) -> str:
    out = os.path.join(tempfile.mkdtemp(), "vod.mp4")
    subprocess.run(["yt-dlp", "-f", "best[height<=720]/best", "-o", out, url], check=True)
    return out


def make_uploader():
    import boto3
    s3 = boto3.client("s3", endpoint_url=os.environ["R2_ENDPOINT"],
                      aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
                      aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"])
    bucket, public = os.environ["R2_BUCKET"], os.environ["R2_PUBLIC_URL"].rstrip("/")

    def upload(path: str, key: str) -> str:
        s3.upload_file(path, bucket, key, ExtraArgs={"ContentType": content_type_for(key)})
        return f"{public}/{key}"
    return upload


def main() -> int:
    channel = os.environ.get("TWITCH_CHANNEL", "ewyoustink")
    index = load_index(INDEX_PATH)
    upload = make_uploader()
    limit = int(os.environ.get("MAX_PER_RUN", "3"))
    todo = pick_batch(fetch_new_vods(TwitchClient(channel), {v["id"] for v in index}), limit)
    for vod in todo:
        entry = process_vod(vod, download, upload, download_chat)
        if entry:
            index = merge_vod(index, entry)
            save_index(INDEX_PATH, index)
    return 0


if __name__ == "__main__":
    sys.exit(main())
