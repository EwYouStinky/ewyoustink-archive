from archiver.destiny import split_name, aggregate, pgcr_summary

DEFS = {
    "1": {"name": "Vault of Glass: Standard", "image": "/img/vog.jpg"},
    "2": {"name": "Vault of Glass: Master", "image": "/img/vogm.jpg"},
    "3": {"name": "Pit of Heresy", "image": "/img/pit.jpg"},
}

def run(iid, h, kind="raid", secs=3600, when="2025-01-01T00:00:00Z"):
    return {"iid": iid, "hash": h, "kind": kind, "secs": secs, "when": when}

def info(begin=True, n=6, flawless=False):
    return {"b": begin, "n": n, "f": flawless}

def test_split_name_strips_difficulty():
    assert split_name("Vault of Glass: Master") == ("Vault of Glass", "master")
    assert split_name("Vault of Glass: Standard") == ("Vault of Glass", "standard")

def test_split_name_without_suffix():
    assert split_name("Pit of Heresy") == ("Pit of Heresy", "")

def test_variants_merge_and_master_counts():
    out = aggregate([run("a", "1"), run("b", "2")], {"a": info(), "b": info()}, DEFS)
    row = out["raids"][0]
    assert (row["name"], row["clears"], row["master"]) == ("Vault of Glass", 2, 1)

def test_full_clear_needs_start_from_beginning():
    out = aggregate([run("a", "1"), run("b", "1")], {"a": info(begin=False), "b": info()}, DEFS)
    assert out["raids"][0]["clears"] == 2 and out["raids"][0]["full"] == 1

def test_fastest_uses_full_clears_only():
    runs = [run("a", "1", secs=900), run("b", "1", secs=2400), run("c", "1", secs=3000)]
    inf = {"a": info(begin=False), "b": info(), "c": info()}
    assert aggregate(runs, inf, DEFS)["raids"][0]["fastest"] == 2400

def test_fastest_none_without_full_clear():
    assert aggregate([run("a", "1")], {"a": info(begin=False)}, DEFS)["raids"][0]["fastest"] is None

def test_flawless_and_lowman_counts():
    runs = [run("a", "1"), run("b", "1"), run("c", "1"), run("d", "1")]
    inf = {"a": info(n=1, flawless=True), "b": info(n=2), "c": info(n=3), "d": info(n=6)}
    row = aggregate(runs, inf, DEFS)["raids"][0]
    assert (row["flawless"], row["solo"], row["duo"], row["trio"]) == (1, 1, 1, 1)

def test_lowman_ignores_checkpoint_runs():
    row = aggregate([run("a", "1")], {"a": info(begin=False, n=1)}, DEFS)["raids"][0]
    assert row["solo"] == 0

def test_dungeons_split_from_raids_and_totals():
    runs = [run("a", "1"), run("b", "3", kind="dungeon")]
    out = aggregate(runs, {"a": info(flawless=True), "b": info()}, DEFS)
    assert [r["name"] for r in out["dungeons"]] == ["Pit of Heresy"]
    assert out["totals"] == {"raid": 1, "dungeon": 1, "full": 2, "flawless": 1}

def test_duplicate_instance_counted_once():
    out = aggregate([run("a", "1"), run("a", "1")], {"a": info()}, DEFS)
    assert out["raids"][0]["clears"] == 1

def test_missing_pgcr_counts_clear_but_not_full():
    row = aggregate([run("a", "1")], {}, DEFS)["raids"][0]
    assert row["clears"] == 1 and row["full"] == 0

def test_unknown_hash_is_skipped():
    assert aggregate([run("a", "999")], {"a": info()}, DEFS)["raids"] == []

def entry(mid, deaths, completed=1):
    return {"player": {"destinyUserInfo": {"membershipId": mid}},
            "values": {"deaths": {"basic": {"value": deaths}}, "completed": {"basic": {"value": completed}}}}

def test_pgcr_summary_flawless_and_players():
    pg = {"activityWasStartedFromBeginning": True, "entries": [entry("1", 0), entry("2", 0)]}
    assert pgcr_summary(pg) == {"b": True, "n": 2, "f": True}

def test_pgcr_summary_death_breaks_flawless():
    pg = {"activityWasStartedFromBeginning": False, "entries": [entry("1", 0), entry("2", 1)]}
    assert pgcr_summary(pg) == {"b": False, "n": 2, "f": False}

def test_pgcr_summary_ignores_players_who_left():
    pg = {"activityWasStartedFromBeginning": True, "entries": [entry("1", 0), entry("2", 5, completed=0)]}
    assert pgcr_summary(pg) == {"b": True, "n": 1, "f": True}


def test_main_end_to_end_with_fake_api(tmp_path, monkeypatch):
    import json
    from archiver import destiny
    monkeypatch.chdir(tmp_path)
    (tmp_path / "site/data").mkdir(parents=True)
    monkeypatch.setenv("BUNGIE_API_KEY", "k")
    monkeypatch.setenv("BUNGIE_NAME", "Stinky#1885")
    act = lambda iid, h, done=1, secs=1800: {"period": "2025-03-01T10:00:00Z", "values": {
        "completed": {"basic": {"value": done}}, "activityDurationSeconds": {"basic": {"value": secs}}},
        "activityDetails": {"instanceId": iid, "referenceId": h, "directorActivityHash": h}}
    def fake(url, key, body=None, tries=5):
        if "SearchDestinyPlayerByBungieName" in url:
            assert body == {"displayName": "Stinky", "displayNameCode": 1885}
            return [{"membershipType": 3, "membershipId": "77", "crossSaveOverride": 0}]
        if "/Profile/" in url:
            return {"profile": {"data": {"characterIds": ["c1"]}}}
        if "Stats/Activities" in url:
            if "mode=4" in url:
                return {"activities": [act("10", 1), act("11", 1, done=0)]}
            return {"activities": [act("20", 3)]}
        if "PostGameCarnageReport/10" in url:
            return {"activityWasStartedFromBeginning": True, "entries": [entry("77", 0)]}
        if "PostGameCarnageReport/20" in url:
            return {"activityWasStartedFromBeginning": False, "entries": [entry("77", 2), entry("78", 0)]}
        raise AssertionError(url)
    monkeypatch.setattr(destiny, "call", fake)
    monkeypatch.setattr(destiny, "fetch_defs", lambda key, hashes: {str(h): DEFS[str(h)] for h in hashes})
    destiny.main()
    out = json.loads((tmp_path / "site/data/destiny.json").read_text())
    assert out["player"] == {"name": "Stinky", "code": "1885"}
    assert out["totals"] == {"raid": 1, "dungeon": 1, "full": 1, "flawless": 1}
    assert out["raids"][0]["solo"] == 1 and out["dungeons"][0]["full"] == 0
    first = out["updated"]
    destiny.main()  # nothing new: file untouched, nothing refetched
    assert json.loads((tmp_path / "site/data/destiny.json").read_text())["updated"] == first


def test_timeline_counts_clears_per_month_by_kind():
    runs = [run("a", "1", when="2025-01-05T10:00:00Z"), run("b", "1", when="2025-01-20T10:00:00Z"),
            run("c", "3", kind="dungeon", when="2025-03-02T10:00:00Z"), run("d", "99", when="2025-02-01T10:00:00Z")]
    out = aggregate(runs, {}, DEFS)
    assert out["timeline"] == [{"m": "2025-01", "raid": 2, "dungeon": 0}, {"m": "2025-03", "raid": 0, "dungeon": 1}]


def test_recent_runs_flag_full_flawless_and_players():
    runs = [run("a", "1", secs=2000, when="2025-01-05T10:00:00Z"), run("b", "1", secs=1500, when="2025-01-06T10:00:00Z"),
            run("c", "1", secs=900, when="2025-01-07T10:00:00Z")]
    out = aggregate(runs, {"a": info(begin=False), "b": info(n=3, flawless=True), "c": info(n=6)}, DEFS)
    rec = out["raids"][0]["recent"]
    assert [x["w"] for x in rec] == ["2025-01-05", "2025-01-06", "2025-01-07"]
    assert [(x["b"], x["f"], x["n"]) for x in rec] == [(False, False, 6), (True, True, 3), (True, False, 6)]


def test_recent_keeps_only_the_latest_24():
    runs = [run(str(i), "1", when="2025-01-%02dT10:00:00Z" % (i + 1)) for i in range(30)]
    assert len(aggregate(runs, {}, DEFS)["raids"][0]["recent"]) == 24


def test_average_is_over_full_clears_only():
    runs = [run("a", "1", secs=1000), run("b", "1", secs=2000), run("c", "1", secs=9999)]
    out = aggregate(runs, {"a": info(), "b": info(), "c": info(begin=False)}, DEFS)
    assert out["raids"][0]["avg"] == 1500
    assert aggregate([run("a", "1")], {}, DEFS)["raids"][0]["avg"] is None


def test_difficulty_breakdown_lists_normal_first_with_fastest_full():
    runs = [run("a", "2", secs=3000), run("b", "1", secs=2500), run("c", "1", secs=2400), run("d", "2", secs=2000)]
    out = aggregate(runs, {"a": info(), "b": info(), "c": info(begin=False), "d": info(begin=False)}, DEFS)
    assert out["raids"][0]["diffs"] == [{"name": "Normal", "clears": 2, "fastest": 2500}, {"name": "Master", "clears": 2, "fastest": 3000}]


REL = {"vaultofglass": {"at": "2025-01-03T17:00:00Z", "contest_h": 48}}


def tags(runs, infos):
    return aggregate(runs, infos, DEFS, REL)["raids"][0]["tags"]


def test_day_one_needs_a_full_clear_within_24h_of_release():
    r = run("a", "1", secs=3600, when="2025-01-03T18:00:00Z")      # finishes 19:00 the same day
    assert tags([r], {"a": info()}) == {"dayone": True, "weekone": True, "contest": True, "challenge": False}
    late = run("b", "1", secs=3600, when="2025-01-04T17:30:00Z")   # finishes 18:30 next day
    assert tags([late], {"b": info()}) == {"dayone": False, "weekone": True, "contest": True, "challenge": False}


def test_week_one_ends_at_the_first_tuesday_reset():
    ok = run("a", "1", secs=60, when="2025-01-07T16:00:00Z")
    assert tags([ok], {"a": info()})["weekone"] is True
    after = run("b", "1", secs=60, when="2025-01-07T17:30:00Z")
    assert tags([after], {"b": info()}) == {"dayone": False, "weekone": False, "contest": False, "challenge": False}


def test_contest_window_uses_the_raids_contest_hours():
    r = run("a", "1", secs=60, when="2025-01-05T16:00:00Z")        # 47h after release
    assert tags([r], {"a": info()})["contest"] is True
    r2 = run("b", "1", secs=60, when="2025-01-05T18:00:00Z")       # 49h after release
    assert tags([r2], {"b": info()})["contest"] is False


def test_checkpoint_and_unknown_activities_get_no_tags():
    r = run("a", "1", secs=60, when="2025-01-03T18:00:00Z")
    assert tags([r], {"a": info(begin=False)}) == {"dayone": False, "weekone": False, "contest": False, "challenge": False}
    other = aggregate([run("p", "3", kind="dungeon", when="2025-01-03T18:00:00Z")], {"p": info()}, DEFS, REL)
    assert other["dungeons"][0]["tags"] == {"dayone": False, "weekone": False, "contest": False, "challenge": False}


def test_master_clears_do_not_count_for_launch_tags():
    r = run("a", "2", secs=60, when="2025-01-03T18:00:00Z")
    assert tags([r], {"a": info()}) == {"dayone": False, "weekone": False, "contest": False, "challenge": False}


def test_every_release_key_matches_a_normalised_activity_name():
    from archiver.destiny import RELEASES, norm
    for name in ["The Desert Perpetual", "Salvation's Edge", "King's Fall", "Vesper's Host", "Warlord's Ruin",
                 "The Shattered Throne", "Crota's End", "Vow of the Disciple", "Garden of Salvation"]:
        assert norm(name) in RELEASES, name


def test_challenge_tag_uses_challenge_hours_and_contest_stays_separate():
    rel = {"vaultofglass": {"at": "2025-01-03T17:00:00Z", "contest_h": 0, "challenge_h": 24}}
    r = run("a", "1", secs=60, when="2025-01-04T10:00:00Z")
    t = aggregate([r], {"a": info()}, DEFS, rel)["raids"][0]["tags"]
    assert t["challenge"] is True and t["contest"] is False
    late = run("b", "1", secs=60, when="2025-01-04T18:00:00Z")
    assert aggregate([late], {"b": info()}, DEFS, rel)["raids"][0]["tags"]["challenge"] is False


def test_real_release_table_splits_challenge_and_contest_raids():
    from archiver.destiny import RELEASES
    assert RELEASES["kingsfall"]["challenge_h"] == 24 and RELEASES["kingsfall"]["contest_h"] == 0
    assert RELEASES["crotasend"]["challenge_h"] == 96
    assert RELEASES["vowofthedisciple"]["contest_h"] == 24


def test_root_of_nightmares_contest_covers_march_11_evening_eastern():
    from archiver.destiny import RELEASES, launch_tags, _ts
    assert launch_tags(RELEASES["rootofnightmares"], _ts("2023-03-12T01:51:31Z"))["contest"] is True


def test_legacy_raids_tag_any_completed_clear_because_old_runs_lack_start_info():
    rel = {"vaultofglass": {"at": "2025-01-03T17:00:00Z", "contest_h": 0, "legacy": True}}
    r = run("a", "1", secs=60, when="2025-01-05T10:00:00Z")
    t = aggregate([r], {"a": info(begin=False)}, DEFS, rel)["raids"][0]["tags"]
    assert t["weekone"] is True


def test_leviathan_family_is_in_the_release_table():
    from archiver.destiny import RELEASES, norm
    for n in ["Leviathan", "Leviathan, Eater of Worlds", "Leviathan, Spire of Stars", "Scourge of the Past", "Crown of Sorrow"]:
        assert RELEASES[norm(n)].get("legacy") is True, n


def test_sundered_doctrine_launch_clear_is_contest_and_day_one():
    from archiver.destiny import RELEASES, launch_tags, _ts
    t = launch_tags(RELEASES["sundereddoctrine"], _ts("2025-02-07T19:30:00Z"))
    assert t["contest"] and t["dayone"]


def test_vespers_host_contest_covers_the_first_weekend():
    from archiver.destiny import RELEASES, launch_tags, _ts
    assert launch_tags(RELEASES["vespershost"], _ts("2024-10-13T04:16:01Z"))["contest"] is True
