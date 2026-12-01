"""Shadow scoring (11/30/2026 pre-registered test): the D1 switch defaults off,
the live side reproduces stored scores, and each shadow arm does exactly what
the pre-registration says, without ever rewarding an omitted precip amount."""
import json

import compare
import scoring
import shadow_scoring as ss
from scoring import score_prediction

# A rain-and-snow trace day: 0.03" rain, 0.2" snow (inside the 0.1" / 1" tolerances).
TRACE_MIX = {"high_f": 40.0, "low_f": 30.0, "wind_mph": 5.0, "rain_in": 0.03, "snow_in": 0.2}
RAIN_CALL = {"high_f": 40.0, "low_f": 30.0, "wind_mph": 5.0, "precip_type": "rain",
             "rain_in": 0.05, "snow_in": 0.0,
             "fields_provided": ["high", "low", "wind", "precip_type", "rain_amount", "snow_amount"]}
DRY_CALL = {**RAIN_CALL, "precip_type": "none", "rain_in": 0.0, "snow_in": 0.0,
            "fields_provided": ["high", "low", "wind", "precip_type", "rain_amount", "snow_amount"]}


def _precip(pred, act, **kw):
    return score_prediction(pred, act, **kw)["breakdown"]["precip"]["points"]


# ── D1 switch ────────────────────────────────────────────────────────────────
def test_d1_defaults_off():
    assert score_prediction(RAIN_CALL, TRACE_MIX) == score_prediction(RAIN_CALL, TRACE_MIX, trace_form_coherence=False)
    # Live: 4 identification + amount capped at 5 = 9, below a dry call's 16.
    assert _precip(RAIN_CALL, TRACE_MIX) == 9.0
    assert _precip(DRY_CALL, TRACE_MIX) == 16.0


def test_d1_removes_trace_day_double_penalty():
    assert _precip(RAIN_CALL, TRACE_MIX, trace_form_coherence=True) == 16.0
    # Dry calls are unchanged by D1.
    assert _precip(DRY_CALL, TRACE_MIX, trace_form_coherence=True) == 16.0


def test_d1_keeps_the_cap_on_measurable_days():
    wet = {**TRACE_MIX, "rain_in": 0.4, "snow_in": 2.0}
    assert _precip(RAIN_CALL, wet, trace_form_coherence=True) == _precip(RAIN_CALL, wet)


def test_d1_never_rewards_omission():
    stripped = ss.strip_amount(RAIN_CALL)
    assert _precip(stripped, TRACE_MIX, trace_form_coherence=True) < _precip(RAIN_CALL, TRACE_MIX, trace_form_coherence=True)


def test_live_callers_never_pass_the_switch():
    import pathlib
    root = pathlib.Path(scoring.__file__).parent
    for name in ("compare.py", "rescore_history.py", "leadtime.py", "compare_locations.py"):
        assert "trace_form_coherence" not in (root / name).read_text(), name


# ── overnight minimum ────────────────────────────────────────────────────────
def _hourly(d, nxt, evening, morning):
    temps = {}
    for h in range(24):
        temps[f"{d}T{h:02d}:00"] = evening if h >= 18 else 20.0  # 20F calendar-day min before 6 PM
        temps[f"{nxt}T{h:02d}:00"] = morning if h <= 9 else 50.0
    return temps


def test_overnight_min_uses_6pm_to_9am_window():
    t = _hourly("2026-11-10", "2026-11-11", evening=35.0, morning=31.0)
    assert ss.overnight_min(t, "2026-11-10") == 31.0


def test_overnight_min_needs_ten_hours():
    assert ss.overnight_min({"2026-11-10T18:00": 30.0}, "2026-11-10") is None


# ── end to end on a tiny synthetic data dir ─────────────────────────────────
def _write(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj))


def _make_data(tmp_path):
    d, prev = "2026-11-28", "2026-11-27"
    act = {"high_f": 50.0, "low_f": 20.0, "wind_mph": 5.0, "rain_in": 0.0, "snow_in": 0.0}
    norm = compare._normalize_actual(act)
    ray_raw = {"today_high_f": 60.0, "tonight_low_f": 33.0, "wind_lo": 5, "wind_hi": 15,
               "wind_mph": 10.0, "precip_type": "rain", "daytime_desc": ""}
    om_raw = {"high_f": 49.0, "low_f": 21.0, "wind_mph": 6.0, "precip_type": "none", "rain_in": 0.0,
              "snow_in": 0.0, "fields_provided": ["high", "low", "wind", "precip_type", "rain_amount", "snow_amount"]}
    comp = {"date": d, "actuals": act, "sources": {
        "raysweather": {"prediction": ray_raw, "score": score_prediction(compare._to_contract(ray_raw), norm)},
        "openmeteo": {"prediction": om_raw, "score": score_prediction(compare._to_contract(om_raw), norm)}}}
    _write(tmp_path / "comparisons" / f"{d}.json", comp)
    # Same-day capture rolled to tonight; the prior day's capture has the real day-ahead row.
    _write(tmp_path / "predictions" / d / "rays_boone.json",
           {"forecast": {"raw_strip": [["lo", 33.0], ["hi", 60.0]]},
            "daily": [{"date": d, "high_f": None, "low_f": 33.0, "daytime_desc": ""}]})
    _write(tmp_path / "predictions" / prev / "rays_boone.json",
           {"forecast": {"raw_strip": [["hi", 45.0]]},
            "daily": [{"date": prev, "high_f": 45.0, "daytime_desc": "Sun"},
                      {"date": d, "high_f": 51.0, "low_f": None, "daytime_desc": "Sunny; light wind",
                       "precip_type": "none", "wind_lo": 1, "wind_hi": 7, "wind_mph": 4.0}]})
    temps = _hourly(d, "2026-11-29", evening=34.0, morning=32.0)
    return tmp_path, temps, comp


def test_live_side_reproduces_and_arms_apply(tmp_path):
    data_dir, temps, comp = _make_data(tmp_path)
    rows = ss.load_rows(data_dir)
    assert ss.reproduce_live(rows) == []
    rolled = ss.rolled_ray_dates(data_dir, ["2026-11-28"])
    assert rolled == {"2026-11-28"}
    res = ss.run(rows, rolled, temps, data_dir)
    live = {x["src"]: x["score"] for x in res["live"]["scored"]}
    assert live["raysweather"] == comp["sources"]["raysweather"]["score"]["score"]
    # (i) day-ahead row: high 51 vs actual 50 is inside the 1F window.
    i = {x["src"]: x for x in res["i_rolled_dayahead"]["scored"]}
    assert i["raysweather"]["score"] > live["raysweather"]
    # (ii) tonight's low 33 vs overnight min 32 (not the 20F calendar min); Open-Meteo untouched.
    ii = {x["src"]: x["score"] for x in res["ii_overnight_low"]["scored"]}
    assert ii["openmeteo"] == live["openmeteo"]
    assert ii["raysweather"] > live["raysweather"]
    # Nothing is written to the data dir.
    assert sorted(p.name for p in (data_dir / "comparisons").iterdir()) == ["2026-11-28.json"]


def test_rolled_day_without_prior_capture_is_left_unscored(tmp_path):
    data_dir, temps, _ = _make_data(tmp_path)
    (data_dir / "predictions" / "2026-11-27" / "rays_boone.json").unlink()
    rows = ss.load_rows(data_dir)
    res = ss.run(rows, {"2026-11-28"}, temps, data_dir)
    assert "raysweather" not in {x["src"] for x in res["i_rolled_dayahead"]["scored"]}


def test_main_writes_only_to_the_out_dir(tmp_path):
    data_dir, temps, _ = _make_data(tmp_path / "data")
    hourly = tmp_path / "hourly.json"
    keys = sorted(temps)
    hourly.write_text(json.dumps({"hourly": {"time": keys, "temperature_2m": [temps[k] for k in keys]}}))
    out = tmp_path / "out"
    assert ss.main(["--data-dir", str(data_dir), "--hourly", str(hourly), "--out", str(out)]) == 0
    assert any(p.suffix == ".csv" for p in out.iterdir()) and any(p.suffix == ".json" for p in out.iterdir())


def test_main_stops_when_live_does_not_reproduce(tmp_path):
    data_dir, temps, comp = _make_data(tmp_path / "data")
    comp["sources"]["openmeteo"]["score"]["score"] += 1
    _write(data_dir / "comparisons" / "2026-11-28.json", comp)
    hourly = tmp_path / "hourly.json"
    hourly.write_text(json.dumps({"hourly": {"time": [], "temperature_2m": []}}))
    assert ss.main(["--data-dir", str(data_dir), "--hourly", str(hourly), "--out", str(tmp_path / "o")]) == 2


def test_flagged_rolled_day_unscored_live_is_scored_by_arm_i(tmp_path):
    # From the capture fix on, compare leaves a flagged rolled day unscored.
    # The shadow must still see it: live skips it, arm (i) scores it day-ahead.
    data_dir, temps, comp = _make_data(tmp_path)
    comp["sources"]["raysweather"] = {"note": "rolled", "capture_status": "rolled"}
    _write(data_dir / "comparisons" / "2026-11-28.json", comp)
    rows = ss.load_rows(data_dir)
    assert ss.reproduce_live(rows) == []
    res = ss.run(rows, set(), temps, data_dir)
    assert "raysweather" not in {x["src"] for x in res["live"]["scored"]}
    assert "raysweather" not in {x["src"] for x in res["ii_overnight_low"]["scored"]}
    assert "raysweather" in {x["src"] for x in res["i_rolled_dayahead"]["scored"]}
    assert "raysweather" in {x["src"] for x in res["S1"]["scored"]}
    hourly = tmp_path / "hourly.json"
    keys = sorted(temps)
    hourly.write_text(json.dumps({"hourly": {"time": keys, "temperature_2m": [temps[k] for k in keys]}}))
    assert ss.main(["--data-dir", str(data_dir), "--hourly", str(hourly), "--out", str(tmp_path / "o")]) == 0


# ── stored-data integrity (Codex must-fix, 11/30) ────────────────────────────
import pytest  # noqa: E402


def _hourly_file(tmp_path, temps):
    hourly = tmp_path / "hourly.json"
    keys = sorted(temps)
    hourly.write_text(json.dumps({"hourly": {"time": keys, "temperature_2m": [temps[k] for k in keys]}}))
    return hourly


def test_load_rows_fails_on_an_unreadable_comparison(tmp_path):
    data_dir, _, _ = _make_data(tmp_path)
    (data_dir / "comparisons" / "2026-11-29.json").write_text("{not json")
    with pytest.raises(ss.StoredDataError) as e:
        ss.load_rows(data_dir)
    assert "2026-11-29.json" in str(e.value)


@pytest.mark.parametrize("mutate, needle", [
    (lambda c: c.pop("date"), "no date"),
    (lambda c: c.pop("actuals"), "no actuals"),
    (lambda c: c["sources"].__setitem__("openmeteo", "oops"), "openmeteo"),
    (lambda c: c["sources"]["openmeteo"].pop("score"), "openmeteo"),
    (lambda c: c["sources"]["openmeteo"].pop("prediction"), "openmeteo"),
    (lambda c: c["sources"]["openmeteo"]["score"].pop("score"), "openmeteo"),
    (lambda c: c.__setitem__("actuals", "oops"), "actuals"),
    (lambda c: c["sources"]["openmeteo"].__setitem__("prediction", [1]), "openmeteo"),
])
def test_load_rows_names_the_file_and_row_for_malformed_data(tmp_path, mutate, needle):
    data_dir, _, comp = _make_data(tmp_path)
    mutate(comp)
    _write(data_dir / "comparisons" / "2026-11-28.json", comp)
    with pytest.raises(ss.StoredDataError) as e:
        ss.load_rows(data_dir)
    assert "2026-11-28.json" in str(e.value) and needle in str(e.value)


def test_note_only_placeholder_is_counted_not_failed(tmp_path):
    # 2026-03-04 is the one stored case: Ray's screenshot with "extraction
    # pending", no prediction and no score. Legitimate, so it is reported.
    data_dir, _, comp = _make_data(tmp_path)
    comp["sources"]["raysweather"] = {"note": "Screenshot captured but structured data extraction pending",
                                      "screenshot": "predictions/2026-11-28/rays_forecast.png"}
    _write(data_dir / "comparisons" / "2026-11-28.json", comp)
    unscored = []
    rows = ss.load_rows(data_dir, unscored=unscored)
    assert [r["src"] for r in rows] == ["openmeteo"]
    assert unscored == [{"date": "2026-11-28", "src": "raysweather",
                         "note": "Screenshot captured but structured data extraction pending"}]


def test_main_stops_on_malformed_stored_data(tmp_path):
    data_dir, temps, comp = _make_data(tmp_path / "data")
    comp["sources"]["openmeteo"].pop("score")
    _write(data_dir / "comparisons" / "2026-11-28.json", comp)
    out = tmp_path / "o"
    assert ss.main(["--data-dir", str(data_dir), "--hourly", str(_hourly_file(tmp_path, temps)),
                    "--out", str(out)]) == 2
    assert not out.exists()


# ── rebuilt sibling vs a rolled original (Codex should-fix, 11/30) ───────────
def test_rolled_original_wins_over_an_unflagged_rebuilt_sibling(tmp_path):
    pred_dir = tmp_path / "predictions" / "2026-11-30"
    _write(pred_dir / "rays_boone.json", {"capture_status": "rolled",
                                          "forecast": {"today_high_f": None, "first_strip_high_f": 49.0}})
    _write(pred_dir / "rays_boone.rebuilt.json", {"forecast": {"today_high_f": 49.0, "tonight_low_f": 29.0},
                                                  "daily": [{"date": "2026-11-30", "high_f": 49.0}]})
    path = compare._rays_capture_path(pred_dir)
    assert path.name == "rays_boone.json"
    assert compare._best_rays_prediction(json.load(open(path)), "2026-11-30") is None


def test_rebuilt_sibling_still_preferred_when_the_original_is_not_rolled(tmp_path):
    pred_dir = tmp_path / "predictions" / "2026-10-01"
    _write(pred_dir / "rays_boone.json", {"forecast": {"today_high_f": 60.0}})
    _write(pred_dir / "rays_boone.rebuilt.json", {"forecast": {"today_high_f": 60.0}})
    assert compare._rays_capture_path(pred_dir).name == "rays_boone.rebuilt.json"
    (pred_dir / "rays_boone.rebuilt.json").unlink()
    assert compare._rays_capture_path(pred_dir).name == "rays_boone.json"
# ── omission breaches fail the run (Codex should-fix, 11/30) ─────────────────
def test_main_fails_and_writes_nothing_on_an_omission_breach(tmp_path, monkeypatch):
    data_dir, temps, _ = _make_data(tmp_path / "data")
    real = ss.score_variant

    def with_breach(rows, arms, *a, **k):
        out, gate = real(rows, arms, *a, **k)
        if arms == ("d1",):
            gate["breaches"].append({"date": "2026-11-28", "src": "openmeteo",
                                     "with_amount": 80.0, "without_amount": 81.0})
        return out, gate

    monkeypatch.setattr(ss, "score_variant", with_breach)
    out = tmp_path / "o"
    assert ss.main(["--data-dir", str(data_dir), "--hourly", str(_hourly_file(tmp_path, temps)),
                    "--out", str(out)]) == 3
    assert not out.exists()





# ── Codex must-fix on the 11/30 fix round ────────────────────────────────────
@pytest.mark.parametrize("entry, needle", [
    # A note does not excuse a row that lost its prediction and score but kept other fields.
    ({"note": "extraction pending", "source_url": "https://example.test"}, "note-only"),
    ({"note": "extraction pending", "prediction": None}, "note-only"),
    # A flagged rolled day is unscored by design; one that carries a prediction is damaged.
    ({"capture_status": "rolled", "note": "rolled", "prediction": {"today_high_f": 60.0}}, "rolled"),
])
def test_unscored_exceptions_are_limited_to_their_known_shapes(tmp_path, entry, needle):
    data_dir, _, comp = _make_data(tmp_path)
    comp["sources"]["raysweather"] = entry
    _write(data_dir / "comparisons" / "2026-11-28.json", comp)
    with pytest.raises(ss.StoredDataError) as e:
        ss.load_rows(data_dir)
    assert "raysweather" in str(e.value) and needle in str(e.value)


def _fake_fetch(temps):
    def fetch(start, end, dest):
        dest.parent.mkdir(parents=True, exist_ok=True)
        keys = sorted(temps)
        dest.write_text(json.dumps({"hourly": {"time": keys, "temperature_2m": [temps[k] for k in keys]}}))
        return dest
    return fetch


def test_fetch_hourly_leaves_nothing_under_out_on_an_omission_breach(tmp_path, monkeypatch):
    data_dir, temps, _ = _make_data(tmp_path / "data")
    real = ss.score_variant

    def with_breach(rows, arms, *a, **k):
        out, gate = real(rows, arms, *a, **k)
        if arms == ("d1",):
            gate["breaches"].append({"date": "2026-11-28", "src": "openmeteo",
                                     "with_amount": 80.0, "without_amount": 81.0})
        return out, gate

    monkeypatch.setattr(ss, "score_variant", with_breach)
    monkeypatch.setattr(ss, "fetch_hourly", _fake_fetch(temps))
    out = tmp_path / "o"
    assert ss.main(["--data-dir", str(data_dir), "--fetch-hourly", "--out", str(out)]) == 3
    assert not out.exists()


def test_fetch_hourly_cache_lands_under_out_after_the_checks_pass(tmp_path, monkeypatch):
    data_dir, temps, _ = _make_data(tmp_path / "data")
    monkeypatch.setattr(ss, "fetch_hourly", _fake_fetch(temps))
    out = tmp_path / "o"
    assert ss.main(["--data-dir", str(data_dir), "--fetch-hourly", "--out", str(out)]) == 0
    cached = list((out / "cache").glob("hourly_*.json"))
    assert len(cached) == 1
    meta = json.load(open(next(out.glob("*-shadow.json"))))["meta"]
    assert meta["hourly_file"] == str(cached[0])


def test_main_exits_2_when_a_stored_value_has_the_wrong_type(tmp_path):
    # A field of the wrong type inside a prediction gets past the loader's
    # shape checks; the run must still stop with exit 2, not a traceback.
    data_dir, temps, comp = _make_data(tmp_path / "data")
    comp["sources"]["openmeteo"]["prediction"]["high_f"] = {"x": 1}
    _write(data_dir / "comparisons" / "2026-11-28.json", comp)
    out = tmp_path / "o"
    assert ss.main(["--data-dir", str(data_dir), "--hourly", str(_hourly_file(tmp_path, temps)),
                    "--out", str(out)]) == 2
    assert not out.exists()
