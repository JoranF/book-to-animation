from b2a import abtest, config, learn, render


def short(i, style, views=None, **extra):
    m = {"id": f"s{i:02d}", "art_style": style, "analytics": {"views": views}}
    m["analytics"].update(extra)
    return m


def test_alternates_and_ignores_old_shorts(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    assert abtest.mode() == "auto"
    assert abtest.choose([]) == "remaster"
    old = {"id": "old", "analytics": {"views": 10}}            # made before the test
    assert abtest.choose([short(1, "remaster"), old]) == "classic"
    assert abtest.choose([short(2, "classic"), short(1, "remaster")]) == "remaster"
    assert abtest.choose([short(3, "remaster"), short(2, "remaster"), short(1, "classic")]) == "classic"


def test_fixed_mode_and_bad_mode(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    abtest.set_mode("classic")
    assert abtest.choose([short(1, "classic")]) == "classic"
    try:
        abtest.set_mode("shiny")
        assert False
    except ValueError:
        pass


def test_auto_favours_the_winner_but_keeps_testing(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    n = abtest.MIN_POSTS
    shorts = ([short(i, "remaster", 1000, avg_view_percentage=70, hold_3s=80) for i in range(n)]
              + [short(n + i, "classic", 400, avg_view_percentage=0) for i in range(n)])
    res = abtest.results(shorts)
    assert res["enough"] and res["leader"] == "remaster" and "2.50x" in res["verdict"]
    remaster, classic = res["styles"]
    assert remaster["median_views"] == 1000 and remaster["watched"] == 70 and remaster["hold_3s"] == 80
    assert "watched" not in classic          # 0 % = no YouTube data yet
    assert abtest.choose(shorts) == "remaster"
    # once classic drops under 1 in 4 of the test it is due again
    more = shorts + [short(100 + i, "remaster") for i in range(3 * n)]
    assert abtest.choose(more) == "classic"
    abtest.set_mode("ab")
    assert abtest.choose(shorts) == "classic"   # even counts: the other one than the newest
    perf = learn.performance(shorts)
    assert {g["name"] for g in perf["art_style"]} == {"remaster", "classic"}


def test_crt_per_style():
    assert render.crt_filter("classic") != render.crt_filter("remaster")
    assert f"scale={render.W // 3}" in render.crt_filter("classic")
    assert f"scale={render.W // 2}" in render.crt_filter("remaster")
