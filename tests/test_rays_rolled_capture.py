"""Late-capture rollover: a Ray capture taken after the page rolled to "Tonight".

Fixtures are real saved raw_text from data/predictions (copied verbatim):
  - 2026-03-06_morning.txt  captured 07:25 ET, strip starts with today's Hi 73
  - 2026-11-21_midday.txt   captured 12:20 ET, still today's page (Hi 56 first)
  - 2026-11-28_rolled.txt   captured 13:06 ET, rolled: strip starts "Lo: 35 /
    Saturday overnight", and the first Hi (53) is Sunday's (tomorrow's) high.
Stored history is never rewritten: compare.py only acts on the explicit
capture_status flag that new captures write.
"""
import json
from pathlib import Path

import capture_rays
import check_capture_health as h
import compare

FIX = Path(__file__).parent / "fixtures" / "rays_raw_text"


def _text(name):
    return (FIX / name).read_text()


# ── capture parsing ──────────────────────────────────────────────────────────
def test_morning_capture_is_ok_and_keeps_todays_high():
    p = capture_rays.parse_capture_text(_text("2026-03-06_morning.txt"), "2026-03-06")
    assert p["capture_status"] == "ok"
    assert p["rolled_reasons"] == []
    assert p["forecast"]["today_high_f"] == 73.0
    assert p["forecast"]["tonight_low_f"] == 53.0
    assert p["daily"][0]["date"] == "2026-03-06"
    assert p["daily"][0]["high_f"] == 73.0
    assert p["daily"][0]["daytime_desc"]


def test_midday_capture_before_rollover_is_ok():
    p = capture_rays.parse_capture_text(_text("2026-11-21_midday.txt"), "2026-11-21")
    assert p["capture_status"] == "ok"
    assert p["forecast"]["today_high_f"] == 56.0


def test_rolled_afternoon_capture_is_flagged_and_drops_tomorrows_high():
    p = capture_rays.parse_capture_text(_text("2026-11-28_rolled.txt"), "2026-11-28")
    assert p["capture_status"] == "rolled"
    assert "strip starts with tonight's low" in p["rolled_reasons"]
    assert "no daytime description for the capture day" in p["rolled_reasons"]
    assert "headline is tonight's forecast" in p["rolled_reasons"]
    # The old parse took the first Hi (tomorrow's 53) as today's high.
    assert p["forecast"]["today_high_f"] is None
    assert p["forecast"]["first_strip_high_f"] == 53.0
    # Tonight's low is still the capture day's low.
    assert p["forecast"]["tonight_low_f"] == 35.0
    assert p["daily"][0]["date"] == "2026-11-28"
    assert p["daily"][0]["high_f"] is None
    assert p["daily"][1]["date"] == "2026-11-29"
    assert p["daily"][1]["high_f"] == 53.0


def test_old_parse_of_rolled_page_scored_tomorrows_high():
    # Documents the bug: the strip parser alone reads 53 as today's high.
    f = capture_rays._parse_forecast_from_text(_text("2026-11-28_rolled.txt"))
    assert f["raw_strip"][0] == ("lo", 35.0)
    assert f["today_high_f"] == 53.0


def test_is_rolled_capture_redetects_stored_captures_without_the_flag():
    rolled = {"forecast": {"raw_strip": [["lo", 35.0], ["hi", 53.0]]},
              "daily": [{"date": "2026-11-28", "high_f": None, "daytime_desc": ""}]}
    normal = {"forecast": {"raw_strip": [["hi", 56.0], ["lo", 45.0]]},
              "daily": [{"date": "2026-11-21", "high_f": 56.0, "daytime_desc": "Thickening clouds"}]}
    assert capture_rays.is_rolled_capture(rolled)
    assert not capture_rays.is_rolled_capture(normal)
    # The explicit flag wins.
    assert capture_rays.is_rolled_capture({**normal, "capture_status": "rolled"})
    assert not capture_rays.is_rolled_capture({**rolled, "capture_status": "ok"})


# ── compare: a flagged capture is left unscored, history unchanged ──────────
def _capture(name, date):
    p = capture_rays.parse_capture_text(_text(name), date)
    return {"date": date, "forecast": p["forecast"], "daily": p["daily"],
            "capture_status": p["capture_status"]}


def test_compare_leaves_flagged_rolled_capture_unscored():
    assert compare._best_rays_prediction(_capture("2026-11-28_rolled.txt", "2026-11-28"), "2026-11-28") is None


def test_compare_scores_normal_capture():
    pred = compare._best_rays_prediction(_capture("2026-03-06_morning.txt", "2026-03-06"), "2026-03-06")
    assert pred["today_high_f"] == 73.0 and pred["tonight_low_f"] == 53.0


def test_compare_unchanged_for_stored_capture_without_flag():
    # History rule: a capture saved before the flag existed scores exactly as before.
    stored = json.load(open(Path(compare.DATA_DIR) / "predictions" / "2026-11-28" / "rays_boone.json"))
    # 12/01: the history fix flagged this day rolled; drop the flag to test an unflagged capture.
    stored.pop("capture_status", None)
    stored.pop("capture_status_note", None)
    pred = compare._best_rays_prediction(stored, "2026-11-28")
    assert pred["today_high_f"] == 53.0


# ── health check: the strip is no longer proof of a good capture ────────────
def _scored(*fields):
    all_fields = ["high_temp", "low_temp", "wind", "precip"]
    return {"score": {"coverage": {f: (f in fields) for f in all_fields}}}


OM = _scored("high_temp", "low_temp", "wind", "precip")


def test_health_flags_scored_day_built_on_a_rolled_capture():
    comp = {"sources": {"openmeteo": OM, "raysweather": _scored("high_temp", "low_temp", "wind")}}
    cap = {"captured_at": "2026-11-28T13:06:35-05:00",
           "forecast": {"raw_strip": [["lo", 35.0], ["hi", 53.0]]},
           "daily": [{"date": "2026-11-28", "daytime_desc": ""}]}
    # The old guard passed this day on the strip alone.
    assert h.evaluate(comp)[0] == []
    found = h.rolled_capture_findings("2026-11-28", comp, capture=cap)
    assert len(found) == 1 and "rolled to tonight" in found[0] and "tomorrow" in found[0]


def test_health_does_not_flag_a_normal_capture():
    comp = {"sources": {"openmeteo": OM, "raysweather": _scored("high_temp", "low_temp")}}
    cap = {"forecast": {"raw_strip": [["hi", 56.0], ["lo", 45.0]]},
           "daily": [{"date": "2026-11-21", "daytime_desc": "Thickening clouds"}]}
    assert h.rolled_capture_findings("2026-11-21", comp, capture=cap) == []


def test_health_reports_unscored_rolled_day_as_rolled_not_as_a_drop(monkeypatch):
    comp = {"sources": {"openmeteo": OM,
                        "raysweather": {"note": "rolled", "capture_status": "rolled"}}}
    problems, lines = h.evaluate(comp)
    assert problems == []  # flag, not fail, by default
    assert any("ROLLED" in ln for ln in lines)
    monkeypatch.setattr(h, "ROLLED_FATAL", True)
    problems, _ = h.evaluate(comp)
    assert problems and "rolled" in problems[0]


def test_health_check_on_real_rolled_day_flags_it():
    # 2026-11-28 in the repo: rolled capture, scored before this fix.
    if not (h.DATA_DIR / "comparisons" / "2026-11-28.json").exists():
        return
    problems, lines = h.check("2026-11-28")
    assert any(ln.strip().startswith("ROLLED") for ln in lines)
    assert problems == []  # ROLLED_FATAL defaults off
