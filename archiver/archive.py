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
CLIPS_PATH = os.path.join(os.path.dirname(__file__), "..", "site", "data", "clips.json")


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


def normalize_clip(c: dict, broadcaster_id: str) -> dict:
    """Map one Helix clip object to the shape the archiver works with."""
    return {
        "id": c["id"], "title": c.get("title") or "Untitled clip", "date": c["created_at"],
        "duration_s": int(round(float(c.get("duration") or 0))), "views": int(c.get("view_count", 0)),
        "source_url": c["url"], "thumb_url": c.get("thumbnail_url", ""),
        "creator": c.get("creator_name", ""), "by_me": str(c.get("creator_id", "")) == str(broadcaster_id),
        "vod_id": str(c.get("video_id") or ""), "vod_offset_s": c.get("vod_offset"),
    }


def keep_clip(clip: dict, min_views: int) -> bool:
    """Clips the streamer made are always kept; a viewer's clip needs min_views."""
    return bool(clip["by_me"]) or clip["views"] >= min_views


def fetch_new_clips(client, known_ids: set[str], min_views: int) -> list[dict]:
    return [c for c in client.list_clips() if c["id"] not in known_ids and keep_clip(c, min_views)]


def process_clip(clip: dict, downloader, uploader, thumb_fetcher=None) -> dict | None:
    try:
        url = uploader(downloader(clip["source_url"]), f"clips/{clip['id']}.mp4")
    except Exception as exc:  # any failure: write nothing, retry next run
        print(f"skip clip {clip['id']}: {exc}", file=sys.stderr)
        return None
    entry = {k: v for k, v in clip.items() if k not in ("source_url", "by_me")}
    entry["video_url"] = url
    if thumb_fetcher and clip.get("thumb_url"):
        try:  # a mirrored thumbnail survives Twitch deleting the clip and loads without CORS trouble
            entry["thumb_url"] = uploader(thumb_fetcher(clip["thumb_url"]), f"clips/{clip['id']}.jpg")
        except Exception as exc:
            print(f"no thumb for clip {clip['id']}: {exc}", file=sys.stderr)
    return entry


def refresh_clip_views(index: list[dict], latest: list[dict]) -> list[dict]:
    """View counts keep changing: copy the newest count onto clips we already hold."""
    views = {c["id"]: c["views"] for c in latest}
    return [{**c, "views": views.get(c["id"], c["views"])} for c in index]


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
        self._uid = None

    def _user_id(self) -> str:
        if not self._uid:
            self._uid = self._get("users", login=self.channel)[0]["id"]
        return self._uid

    def _page(self, path, **params):
        r = requests.get(f"https://api.twitch.tv/helix/{path}", headers=self.h, params=params, timeout=30)
        r.raise_for_status()
        body = r.json()
        return body["data"], (body.get("pagination") or {}).get("cursor")

    def _get(self, path, **params):
        return self._page(path, **params)[0]

    def list_videos(self) -> list[dict]:
        uid = self._user_id()
        live = bool(self._get("streams", user_id=uid))
        vids = paginate(lambda c: self._page("videos", user_id=uid, type="archive", first=100,
                                             **({"after": c} if c else {})))
        return [normalize_video(v, live=live and i == 0) for i, v in enumerate(vids)]


    def list_clips(self) -> list[dict]:
        uid = self._user_id()
        clips = paginate(lambda c: self._page("clips", broadcaster_id=uid, first=100, **({"after": c} if c else {})))
        return [normalize_clip(c, uid) for c in clips]


def download_clip(url: str) -> str:
    out = os.path.join(tempfile.mkdtemp(), "clip.mp4")
    subprocess.run(["yt-dlp", "-f", "best[height<=720]/best", "-o", out, url], check=True)
    return out


def download_thumb(url: str) -> str:
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    out = os.path.join(tempfile.mkdtemp(), "thumb.jpg")
    with open(out, "wb") as f:
        f.write(r.content)
    return out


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
    client = TwitchClient(channel)
    todo = pick_batch(fetch_new_vods(client, {v["id"] for v in index}), limit)
    for vod in todo:
        entry = process_vod(vod, download, upload, download_chat)
        if entry:
            index = merge_vod(index, entry)
            save_index(INDEX_PATH, index)
    try:  # clips are a bonus: a failure here never fails the run that saved the streams
        archive_clips(client, upload)
    except Exception as exc:
        print(f"clips skipped: {exc}", file=sys.stderr)
    return 0


def archive_clips(client, upload) -> None:
    min_views = int(os.environ.get("CLIP_MIN_VIEWS", "3"))
    limit = int(os.environ.get("MAX_CLIPS_PER_RUN", "20"))
    index = load_index(CLIPS_PATH)
    latest = client.list_clips()
    index = refresh_clip_views(index, latest)
    known = {c["id"] for c in index}
    todo = sorted(fetch_new_clips(_Fixed(latest), known, min_views), key=lambda c: c["date"], reverse=True)[:limit]
    for clip in todo:
        entry = process_clip(clip, download_clip, upload, download_thumb)
        if entry:
            index = merge_vod(index, entry)
    save_index(CLIPS_PATH, index)


class _Fixed:
    """Lets fetch_new_clips reuse a list already fetched this run."""
    def __init__(self, clips): self.clips = clips
    def list_clips(self): return self.clips


if __name__ == "__main__":
    sys.exit(main())
