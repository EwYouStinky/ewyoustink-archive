import json
from archiver.index_store import load_index, merge_vod, save_index

def vod(i, date="2026-12-01T00:00:00Z", title="t"):
    return {"id": i, "title": title, "game": "g", "date": date, "duration_s": 60,
            "video_url": "u", "thumb_url": "th"}

def test_merge_adds_new():
    assert [v["id"] for v in merge_vod([], vod("1"))] == ["1"]

def test_merge_dedupes_by_id_keeps_newer_fields():
    idx = merge_vod([vod("1", title="old")], vod("1", title="new"))
    assert len(idx) == 1 and idx[0]["title"] == "new"

def test_index_sorted_newest_first():
    idx = merge_vod([vod("1", "2026-01-01T00:00:00Z")], vod("2", "2026-06-01T00:00:00Z"))
    assert [v["id"] for v in idx] == ["2", "1"]

def test_load_missing_file_returns_empty(tmp_path):
    assert load_index(str(tmp_path / "nope.json")) == []

def test_save_roundtrip(tmp_path):
    p = str(tmp_path / "v.json")
    save_index(p, [vod("1")])
    assert load_index(p) == [vod("1")]
