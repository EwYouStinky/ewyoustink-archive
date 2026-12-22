from archiver.archive import (normalize_clip, keep_clip, fetch_new_clips, process_clip,
                              refresh_clip_views)

HELIX = {"id": "AbC-d_1", "url": "https://clips.twitch.tv/AbC-d_1", "creator_id": "7", "creator_name": "Viewer",
         "video_id": "555", "vod_offset": 1234, "title": "wow", "view_count": 9,
         "created_at": "2026-12-01T10:00:00Z", "duration": 29.7,
         "thumbnail_url": "https://cdn/x-preview-480x272.jpg"}

def clip(i="c1", views=0, by_me=False):
    return {"id": i, "title": "t", "date": "2026-12-01T00:00:00Z", "duration_s": 30, "views": views,
            "source_url": f"https://clips.twitch.tv/{i}", "thumb_url": "th", "creator": "V",
            "by_me": by_me, "vod_id": "", "vod_offset_s": None}

class FakeClient:
    def __init__(self, clips): self.clips = clips
    def list_clips(self): return self.clips

def test_normalize_clip_maps_helix_fields():
    c = normalize_clip(HELIX, broadcaster_id="1")
    assert c["id"] == "AbC-d_1" and c["views"] == 9 and c["duration_s"] == 30
    assert c["creator"] == "Viewer" and c["by_me"] is False
    assert c["vod_id"] == "555" and c["vod_offset_s"] == 1234
    assert c["source_url"] == "https://clips.twitch.tv/AbC-d_1" and c["date"] == "2026-12-01T10:00:00Z"

def test_normalize_clip_marks_own_clips_and_missing_vod():
    c = normalize_clip({**HELIX, "creator_id": "1", "video_id": "", "vod_offset": None}, broadcaster_id="1")
    assert c["by_me"] is True and c["vod_id"] == "" and c["vod_offset_s"] is None

def test_keep_clip_own_always_viewer_needs_views():
    assert keep_clip(clip(views=0, by_me=True), min_views=3)
    assert keep_clip(clip(views=3), min_views=3)
    assert not keep_clip(clip(views=2), min_views=3)

def test_fetch_new_clips_skips_known_and_unpopular():
    got = fetch_new_clips(FakeClient([clip("a", 5), clip("b", 5), clip("c", 1), clip("d", 0, by_me=True)]),
                          known_ids={"a"}, min_views=3)
    assert [c["id"] for c in got] == ["b", "d"]

def test_process_clip_builds_entry_with_mirrored_thumb():
    keys = []
    def up(path, key): keys.append(key); return "https://cdn/" + key
    e = process_clip(clip("x", 4), lambda u: "/tmp/c.mp4", up, thumb_fetcher=lambda u: "/tmp/t.jpg")
    assert keys == ["clips/x.mp4", "clips/x.jpg"]
    assert e["video_url"] == "https://cdn/clips/x.mp4" and e["thumb_url"] == "https://cdn/clips/x.jpg"
    assert "source_url" not in e and "by_me" not in e

def test_process_clip_thumb_failure_keeps_original_thumb():
    def boom(u): raise RuntimeError("t")
    e = process_clip(clip("x", 4), lambda u: "/tmp/c.mp4", lambda p, k: "https://cdn/" + k, thumb_fetcher=boom)
    assert e["thumb_url"] == "th" and e["video_url"] == "https://cdn/clips/x.mp4"

def test_process_clip_download_failure_returns_none():
    def boom(u): raise RuntimeError("dl")
    assert process_clip(clip(), boom, lambda p, k: "x") is None

def test_refresh_clip_views_updates_known_only():
    index = [{"id": "a", "views": 1}, {"id": "b", "views": 5}]
    out = refresh_clip_views(index, [clip("a", 9), clip("z", 7)])
    assert out == [{"id": "a", "views": 9}, {"id": "b", "views": 5}]

def test_archive_clips_end_to_end(tmp_path, monkeypatch):
    import json
    import archiver.archive as a
    path = tmp_path / "clips.json"
    path.write_text(json.dumps([{"id": "old", "views": 1, "date": "2026-11-01T00:00:00Z"}]))
    monkeypatch.setattr(a, "CLIPS_PATH", str(path))
    monkeypatch.setattr(a, "download_clip", lambda u: "/tmp/c.mp4")
    monkeypatch.setattr(a, "download_thumb", lambda u: "/tmp/t.jpg")
    monkeypatch.setenv("MAX_CLIPS_PER_RUN", "1")
    monkeypatch.setenv("CLIP_MIN_VIEWS", "3")
    c_new, c_newer, c_low = clip("n1", 5), clip("n2", 5), clip("lo", 1)
    c_new["date"], c_newer["date"] = "2026-12-01T00:00:00Z", "2026-12-05T00:00:00Z"
    a.archive_clips(FakeClient([clip("old", 8), c_new, c_newer, c_low]), lambda p, k: "https://cdn/" + k)
    got = {c["id"]: c for c in json.loads(path.read_text())}
    assert set(got) == {"old", "n2"}            # limit 1: the newest wins; low-view clip skipped
    assert got["old"]["views"] == 8             # known clip refreshed
    assert got["n2"]["video_url"] == "https://cdn/clips/n2.mp4"
