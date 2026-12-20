import json
import os
import tempfile


def load_index(path: str) -> list[dict]:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return []


def merge_vod(index: list[dict], vod: dict) -> list[dict]:
    merged = [v for v in index if v["id"] != vod["id"]] + [vod]
    return sorted(merged, key=lambda v: v["date"], reverse=True)


def save_index(path: str, index: list[dict]) -> None:
    d = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(index, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)
