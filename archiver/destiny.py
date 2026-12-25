"""Builds site/data/destiny.json: a raid and dungeon report from the public Bungie.net API.

Needs one secret, BUNGIE_API_KEY (a free key from bungie.net/en/Application). The player is
read from BUNGIE_NAME ("Name#1234") or "bungie_name" in site/data/config.json. Finished runs are
looked up once in the post game carnage report and remembered in archiver/data/destiny_cache.json,
so later runs only fetch new ones.
"""
import concurrent.futures as cf
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

API = "https://www.bungie.net/Platform"
STATS = "https://stats.bungie.net/Platform"
ROOT = "https://www.bungie.net"
MODES = {"raid": 4, "dungeon": 82}
HARD = {"master", "legend", "contest", "prestige", "grandmaster"}
# Launch times (UTC) and contest-mode hours, keyed by norm(name). Contest hours are the
# windows Bungie confirmed; where a longer window is possible the shorter one is used, so
# a Contest tag is never given for a clear that missed the window.
RELEASES = {
    "leviathan": {"at": "2017-09-13T17:00:00Z", "contest_h": 0, "legacy": True},
    "leviathaneaterofworlds": {"at": "2017-12-08T18:00:00Z", "contest_h": 0, "legacy": True},
    "leviathanspireofstars": {"at": "2018-04-10T17:00:00Z", "contest_h": 0, "legacy": True},
    "scourgeofthepast": {"at": "2018-12-07T18:00:00Z", "contest_h": 0, "legacy": True},
    "crownofsorrow": {"at": "2019-06-04T17:00:00Z", "contest_h": 0, "legacy": True},
    "lastwish": {"at": "2018-09-14T17:00:00Z", "contest_h": 0},
    "gardenofsalvation": {"at": "2019-10-05T17:00:00Z", "contest_h": 0},
    "deepstonecrypt": {"at": "2020-11-21T18:00:00Z", "contest_h": 0},
    "vaultofglass": {"at": "2021-05-22T17:00:00Z", "contest_h": 0},
    "vowofthedisciple": {"at": "2022-03-05T18:00:00Z", "contest_h": 24},
    "kingsfall": {"at": "2022-08-26T17:00:00Z", "contest_h": 0, "challenge_h": 24},
    "rootofnightmares": {"at": "2023-03-10T18:00:00Z", "contest_h": 48},
    "crotasend": {"at": "2023-09-01T17:00:00Z", "contest_h": 0, "challenge_h": 96},
    "salvationsedge": {"at": "2024-06-07T17:00:00Z", "contest_h": 48},
    "desertperpetual": {"at": "2025-07-19T17:00:00Z", "contest_h": 24},
    "shatteredthrone": {"at": "2018-09-25T17:00:00Z", "contest_h": 0},
    "pitofheresy": {"at": "2019-10-29T17:00:00Z", "contest_h": 0},
    "prophecy": {"at": "2020-06-09T17:00:00Z", "contest_h": 0},
    "graspofavarice": {"at": "2021-12-07T17:00:00Z", "contest_h": 0},
    "duality": {"at": "2022-05-27T17:00:00Z", "contest_h": 0},
    "spireofthewatcher": {"at": "2022-12-09T17:00:00Z", "contest_h": 0},
    "ghostsofthedeep": {"at": "2023-05-26T17:00:00Z", "contest_h": 0},
    "warlordsruin": {"at": "2023-12-01T17:00:00Z", "contest_h": 0},
    "vespershost": {"at": "2024-10-11T17:00:00Z", "contest_h": 48},
    "sundereddoctrine": {"at": "2025-02-07T17:00:00Z", "contest_h": 24},
}
OUT = Path("site/data/destiny.json")
CACHE = Path("archiver/data/destiny_cache.json")
CONFIG = Path("site/data/config.json")


class BungieError(Exception):
    def __init__(self, code, status, message=""):
        super().__init__(f"Bungie error {code} {status}: {message}")
        self.code, self.status = code, status


# ---------- pure logic (unit tested) ----------

def norm(name):
    """'The Desert Perpetual' -> 'desertperpetual'; apostrophes and spaces are dropped."""
    n = "".join(c for c in name.lower() if c.isalnum() or c == " ").strip()
    return "".join(n[4:].split()) if n.startswith("the ") else "".join(n.split())


def _ts(iso):
    return datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _week_end(at):
    """The first Tuesday 17:00 UTC weekly reset strictly after the release."""
    d = at.replace(hour=17, minute=0, second=0, microsecond=0)
    d += timedelta(days=(1 - d.weekday()) % 7)
    return d if d > at else d + timedelta(days=7)


def launch_tags(rel, done):
    at = _ts(rel["at"])
    return {"dayone": at <= done < at + timedelta(hours=24), "weekone": at <= done < _week_end(at),
            "contest": at <= done < at + timedelta(hours=rel.get("contest_h", 0)),
            "challenge": at <= done < at + timedelta(hours=rel.get("challenge_h", 0))}


def split_name(name):
    """'Vault of Glass: Master' -> ('Vault of Glass', 'master'); no suffix -> (name, '')."""
    if ": " in name:
        base, suffix = name.rsplit(": ", 1)
        if base.strip():
            return base.strip(), suffix.strip().lower()
    return name.strip(), ""


def pgcr_summary(pg):
    """Reduce a post game carnage report to what the report needs."""
    done = [e for e in pg.get("entries", []) if _val(e, "completed") == 1]
    ids = {e.get("player", {}).get("destinyUserInfo", {}).get("membershipId") for e in done}
    return {
        "b": bool(pg.get("activityWasStartedFromBeginning")),
        "n": len(ids),
        "f": bool(done) and all(_val(e, "deaths") == 0 for e in done),
    }


def _val(entry, key):
    return (entry.get("values", {}).get(key, {}).get("basic", {}) or {}).get("value")


def aggregate(runs, infos, defs, releases=None):
    """runs: finished runs; infos: instance id -> pgcr_summary; defs: hash -> {name, image}."""
    releases = RELEASES if releases is None else releases
    rows, seen, months = {}, set(), {}
    for r in sorted(runs, key=lambda r: r["when"]):
        d = defs.get(str(r["hash"]))
        if not d or r["iid"] in seen:
            continue
        seen.add(r["iid"])
        base, diff = split_name(d["name"])
        row = rows.setdefault((r["kind"], base), {
            "name": base, "image": d.get("image", ""), "clears": 0, "full": 0, "fastest": None,
            "flawless": 0, "solo": 0, "duo": 0, "trio": 0, "master": 0, "first": r["when"], "last": r["when"],
            "recent": [], "diffs": {}, "_fs": [],
            "tags": {"dayone": False, "weekone": False, "contest": False, "challenge": False}})
        if diff not in HARD and d.get("image"):
            row["image"] = d["image"]
        row["clears"] += 1
        mo = months.setdefault(r["when"][:7], {"raid": 0, "dungeon": 0})
        mo[r["kind"]] += 1
        row["last"] = r["when"]
        if diff in HARD:
            row["master"] += 1
        i = infos.get(r["iid"])
        dn = "Normal" if diff in ("", "standard", "normal") else diff.capitalize()
        dd = row["diffs"].setdefault(dn, {"name": dn, "clears": 0, "fastest": None})
        dd["clears"] += 1
        row["recent"].append({"w": r["when"][:10], "s": r["secs"], "b": bool(i and i["b"]), "f": bool(i and i["b"] and i["f"]), "n": i["n"] if i else 0})
        rel = releases.get(norm(base))
        if rel and (i and i["b"] or rel.get("legacy")) and (diff not in HARD or diff == "contest"):
            t = launch_tags(rel, _ts(r["when"]) + timedelta(seconds=r["secs"] or 0))
            if diff == "contest":
                t["contest"] = True
            for k, v in t.items():
                row["tags"][k] = row["tags"][k] or v
        if i and i["b"]:
            row["full"] += 1
            row["_fs"].append(r["secs"])
            if r["secs"] and (dd["fastest"] is None or r["secs"] < dd["fastest"]):
                dd["fastest"] = r["secs"]
            if r["secs"] and (row["fastest"] is None or r["secs"] < row["fastest"]):
                row["fastest"] = r["secs"]
            if i["f"]:
                row["flawless"] += 1
            if i["n"] in (1, 2, 3):
                row[("solo", "duo", "trio")[i["n"] - 1]] += 1
    for row in rows.values():
        fs = [x for x in row.pop("_fs") if x]
        row["avg"] = round(sum(fs) / len(fs)) if fs else None
        row["recent"] = row["recent"][-24:]
        row["diffs"] = sorted(row["diffs"].values(), key=lambda d: (d["name"] != "Normal", d["name"]))
    out = {"raids": [], "dungeons": []}
    for (kind, _), row in rows.items():
        out["raids" if kind == "raid" else "dungeons"].append(row)
    for k in out:
        out[k].sort(key=lambda x: (-x["clears"], x["name"]))
    rows_all = out["raids"] + out["dungeons"]
    out["totals"] = {
        "raid": sum(x["clears"] for x in out["raids"]),
        "dungeon": sum(x["clears"] for x in out["dungeons"]),
        "full": sum(x["full"] for x in rows_all),
        "flawless": sum(x["flawless"] for x in rows_all),
    }
    out["timeline"] = [{"m": m, **months[m]} for m in sorted(months)]
    return out


# ---------- Bungie API ----------

def call(url, key, body=None, tries=5):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"X-API-Key": key, "Content-Type": "application/json"})
    for n in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                payload = json.load(resp)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and n < tries - 1:
                time.sleep(min(30, 2 ** n))
                continue
            raise BungieError(e.code, "HTTP", e.reason)
        except (urllib.error.URLError, TimeoutError):
            if n < tries - 1:
                time.sleep(2 ** n)
                continue
            raise
        code = payload.get("ErrorCode", 1)
        if code == 1:
            return payload.get("Response")
        if code in (31, 35, 36) and n < tries - 1:  # throttled or briefly unavailable
            time.sleep(min(30, payload.get("ThrottleSeconds") or 2 ** n))
            continue
        raise BungieError(code, payload.get("ErrorStatus"), payload.get("Message", ""))


def find_player(key, name, code):
    found = call(f"{API}/Destiny2/SearchDestinyPlayerByBungieName/-1/", key,
                 {"displayName": name, "displayNameCode": int(code)})
    if not found:
        raise SystemExit(f"No Destiny 2 account found for {name}#{code}")
    primary = next((p for p in found if p.get("crossSaveOverride") and p["membershipType"] == p["crossSaveOverride"]), found[0])
    return primary["membershipType"], primary["membershipId"]


def character_ids(key, mtype, mid):
    prof = call(f"{API}/Destiny2/{mtype}/Profile/{mid}/?components=100", key)
    return (prof.get("profile", {}).get("data", {}) or {}).get("characterIds", [])


def finished_runs(key, mtype, mid, cid, kind):
    page = 0
    while True:
        url = f"{API}/Destiny2/{mtype}/Account/{mid}/Character/{cid}/Stats/Activities/?mode={MODES[kind]}&count=250&page={page}"
        acts = (call(url, key) or {}).get("activities") or []
        for a in acts:
            if _val(a, "completed") != 1:
                continue
            det = a["activityDetails"]
            yield {"iid": str(det["instanceId"]), "hash": det.get("directorActivityHash") or det["referenceId"],
                   "kind": kind, "secs": _val(a, "activityDurationSeconds") or 0, "when": a["period"]}
        if len(acts) < 250:
            return
        page += 1


def fetch_defs(key, hashes):
    manifest = call(f"{API}/Destiny2/Manifest/", key)
    path = manifest["jsonWorldComponentContentPaths"]["en"]["DestinyActivityDefinition"]
    with urllib.request.urlopen(urllib.request.Request(ROOT + path, headers={"X-API-Key": key}), timeout=180) as r:
        all_defs = json.load(r)
    out = {}
    for h in hashes:
        d = all_defs.get(str(h))
        if d and d.get("displayProperties", {}).get("name"):
            out[str(h)] = {"name": d["displayProperties"]["name"], "image": d.get("pgcrImage", "")}
    return out


# ---------- main ----------

def _load(path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def main():
    key = os.environ.get("BUNGIE_API_KEY", "").strip()
    if not key:
        raise SystemExit("BUNGIE_API_KEY is not set")
    who = os.environ.get("BUNGIE_NAME") or _load(CONFIG, {}).get("bungie_name", "")
    if "#" not in who:
        raise SystemExit('Set bungie_name in site/data/config.json, like "Name#1234"')
    name, code = who.rsplit("#", 1)
    try:
        mtype, mid = find_player(key, name, code)
        runs = {}
        for cid in character_ids(key, mtype, mid):
            for kind in MODES:
                for r in finished_runs(key, mtype, mid, cid, kind):
                    runs[r["iid"]] = r
    except BungieError as e:
        if e.code in (5, 1618, 2101, 2102):  # Bungie is down for maintenance: keep the old data
            print("Bungie API unavailable, keeping existing data:", e)
            return
        if e.code == 1665:
            raise SystemExit("Your Bungie privacy settings hide activity history. Make it public at bungie.net/en/Profile/Settings")
        raise
    cache = _load(CACHE, {"pgcr": {}, "defs": {}})
    todo = [i for i in runs if i not in cache["pgcr"]]
    print(f"{len(runs)} finished runs, {len(todo)} new")

    def one(iid):
        pg = call(f"{STATS}/Destiny2/Stats/PostGameCarnageReport/{iid}/", key)
        return iid, pgcr_summary(pg)

    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        for fut in cf.as_completed([ex.submit(one, i) for i in todo]):
            try:
                iid, info = fut.result()
                cache["pgcr"][iid] = info
            except Exception as e:  # leave it for the next run
                print("pgcr failed:", e)
    need = {str(r["hash"]) for r in runs.values()} - set(cache["defs"])
    if need:
        cache["defs"].update(fetch_defs(key, need))
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(cache, separators=(",", ":")))
    report = aggregate(list(runs.values()), cache["pgcr"], cache["defs"])
    report["player"] = {"name": name, "code": code}
    old = _load(OUT, {})
    if {k: v for k, v in old.items() if k != "updated"} != report:
        report["updated"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        OUT.write_text(json.dumps(report, indent=1, ensure_ascii=False))
        print("wrote", OUT)
    else:
        print("no changes")


if __name__ == "__main__":
    sys.exit(main())
