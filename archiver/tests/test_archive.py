from archiver.archive import fetch_new_vods, process_vod

def raw(i, live=False):
    return {"id": i, "title": "t", "game": "g", "date": "2026-12-01T00:00:00Z",
            "duration_s": 90, "source_url": f"https://twitch.tv/videos/{i}",
            "thumb_url": "th", "live": live}

class FakeClient:
    def __init__(self, vods): self.vods = vods
    def list_videos(self): return self.vods

def test_skips_known_ids():
    got = fetch_new_vods(FakeClient([raw("1"), raw("2")]), {"1"})
    assert [v["id"] for v in got] == ["2"]

def test_skips_live_stream():
    assert fetch_new_vods(FakeClient([raw("1", live=True)]), set()) == []

def test_process_success_builds_entry():
    entry = process_vod(raw("5"), lambda url: "/tmp/f.mp4", lambda path, key: f"https://cdn/{key}")
    assert entry["id"] == "5" and entry["video_url"] == "https://cdn/vods/5.mp4"
    assert "source_url" not in entry and "live" not in entry

def test_download_failure_returns_none():
    def boom(url): raise RuntimeError("dl")
    assert process_vod(raw("1"), boom, lambda p, k: "x") is None

def test_upload_failure_returns_none():
    def boom(p, k): raise RuntimeError("up")
    assert process_vod(raw("1"), lambda u: "/tmp/f.mp4", boom) is None

from archiver.archive import normalize_video

def test_normalize_video_maps_helix_fields():
    v = normalize_video({"id": "9", "title": "T", "created_at": "2026-12-01T00:00:00Z",
        "duration": "1h2m3s", "url": "https://twitch.tv/videos/9", "view_count": 42,
        "thumbnail_url": "https://x/%{width}x%{height}.jpg"}, live=False)
    assert v["duration_s"] == 3723 and v["views"] == 42
    assert v["thumb_url"] == "https://x/640x360.jpg" and v["live"] is False
    assert v["source_url"] == "https://twitch.tv/videos/9"

from archiver.archive import compact_chat, content_type_for

RAW_CHAT = {"comments": [
    {"content_offset_seconds": 12.34, "commenter": {"display_name": "Ann"},
     "message": {"user_color": "#FF0000", "fragments": [
         {"text": "hi ", "emoticon": None},
         {"text": "Kappa", "emoticon": {"emoticon_id": "25"}}]}},
    {"content_offset_seconds": 3.0, "commenter": {"display_name": "Bo"},
     "message": {"user_color": None, "fragments": [{"text": "first", "emoticon": None}]}},
]}

def test_compact_chat_sorts_and_shapes_rows():
    rows = compact_chat(RAW_CHAT)
    assert rows[0] == [3.0, "Bo", "", ["first"]]
    assert rows[1] == [12.3, "Ann", "#FF0000", ["hi ", ["25", "Kappa"]]]

def test_compact_chat_empty():
    assert compact_chat({"comments": []}) == []

def test_content_type_for_json_and_mp4():
    assert content_type_for("vods/1.chat.json") == "application/json"
    assert content_type_for("vods/1.mp4") == "video/mp4"

def test_chat_failure_does_not_block_the_vod():
    def boom(i): raise RuntimeError("no chat")
    e = process_vod(raw("1"), lambda u: "/tmp/f.mp4", lambda p, k: "https://cdn/" + k, chat_fetcher=boom)
    assert e is not None and "chat_url" not in e

def test_chat_success_adds_chat_url():
    e = process_vod(raw("1"), lambda u: "/tmp/f.mp4", lambda p, k: "https://cdn/" + k, chat_fetcher=lambda i: "/tmp/c.json")
    assert e["chat_url"] == "https://cdn/vods/1.chat.json"

from archiver.archive import paginate, pick_batch

def test_paginate_follows_cursors_until_none():
    pages = {None: ([1, 2], "a"), "a": ([3], "b"), "b": ([4, 5], None)}
    assert paginate(lambda c: pages[c]) == [1, 2, 3, 4, 5]

def test_paginate_single_page():
    assert paginate(lambda c: ([1], None)) == [1]

def test_paginate_stops_at_page_cap():
    assert len(paginate(lambda c: ([0], "again"), max_pages=3)) == 3

def test_pick_batch_takes_oldest_first_up_to_limit():
    vods = [dict(raw(str(i)), date=f"2026-0{i}-01T00:00:00Z") for i in (5, 1, 3)]
    assert [v["id"] for v in pick_batch(vods, 2)] == ["1", "3"]

def test_pick_batch_zero_limit_means_all():
    assert len(pick_batch([raw("1"), raw("2")], 0)) == 2
