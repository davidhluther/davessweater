#!/usr/bin/env python3
"""Shadow scoring: live scores beside a pre-registered shadow arm, read-only.

Nothing here changes a live or stored score. The script reads
data/comparisons/*.json and the saved captures, rescores every stored
source-day twice (live rules, then shadow rules) and writes a dated CSV and
JSON to an output folder the site never reads (default:
planning/shadow-scoring/, which .gitignore keeps out of the public repo and
out of the daily `git add data/`).

Shadow arm S1 (11/30/2026 scoring analysis, pre-registration in
planning/plans/2026-11-30-shadow-test-preregistration.md):

  (i)   rolled Ray captures: a capture taken after Ray's page rolled to
        "Tonight" is rescored from the prior day's capture of that date (the
        day-ahead precedent compare._fix_bucket_low already uses for Met.no and
        OpenWeatherMap lows), or left unscored when no prior row exists.
  (ii)  "tonight" lows: sources that publish tonight's low (Ray's Weather,
        NWS) are graded against the 6 PM to 9 AM overnight minimum from the
        Open-Meteo hourly archive instead of the calendar-day minimum.
  (iii) D1: scoring.score_prediction(..., trace_form_coherence=True).

Each arm can also run alone (--variants), for attribution.

Before any shadow number is trusted the live side must reproduce every stored
score exactly; the run stops (exit 2) on any mismatch. An omission check then
confirms no source scores higher with its precip amount deleted, under the
live rules and under every shadow variant.

Usage:
  python3 scripts/shadow_scoring.py --hourly PATH [--since YYYY-MM-DD]
                                    [--until YYYY-MM-DD] [--out DIR]
  python3 scripts/shadow_scoring.py --fetch-hourly   # download the archive

--hourly takes an Open-Meteo archive response with hourly.time and
hourly.temperature_2m in America/New_York (the provider and grid of the stored
actuals). --fetch-hourly downloads that series for the scored date range and
caches it in the output folder once the run's checks have passed.
"""
import argparse
import collections
import copy
import csv
import json
import shutil
import statistics as st
import sys
import tempfile
import urllib.request
from datetime import date as _date, datetime, timedelta
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import compare  # noqa: E402
from capture_rays import is_rolled_capture  # noqa: E402
from scoring import score_prediction  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DEFAULT_OUT = ROOT / "planning" / "shadow-scoring"

RAY = "raysweather"
# Sources whose published low is "tonight's" (evening into next morning),
# not a calendar-day minimum.
NIGHT_LOW_SOURCES = {"raysweather", "nws"}
OVERNIGHT_START_H = 18   # 6 PM on the scored date
OVERNIGHT_END_H = 9      # through 9 AM the next morning
OVERNIGHT_MIN_HOURS = 10
WRONG_BELOW = 60         # scoring._score_grade: under 60 is a "wrong" verdict
PRECIP_FORMS = {"rain", "snow", "mixed"}

ARMS = ("rolled_dayahead", "overnight_low", "d1")
VARIANTS = {
    "live": (),
    "i_rolled_dayahead": ("rolled_dayahead",),
    "ii_overnight_low": ("overnight_low",),
    "iii_d1": ("d1",),
    "S1": ARMS,
}


# ── inputs ───────────────────────────────────────────────────────────────────
# The only fields a stored source entry may hold when it has neither a
# prediction nor a score (Ray's 2026-03-04 "extraction pending" placeholder).
NOTE_ONLY_KEYS = {"note", "screenshot"}
_BAD_VALUE = (TypeError, ValueError, AttributeError, KeyError)


class StoredDataError(Exception):
    """A stored comparison is malformed. The live-reproduction gate stops on
    it rather than skipping the row, so a pass means every stored source-day
    was checked."""


def load_rows(data_dir=DATA_DIR, since=None, until=None, unscored=None):
    """Every stored, scored source-day: the raw prediction, its contract, the
    normalized actuals and the stored score.

    Malformed data raises StoredDataError naming the file and row: an
    unreadable file, a missing date or actuals, a source entry that is not an
    object, or a prediction without a score (or the reverse). The only stored
    source-day that legitimately has neither is a note-only placeholder (Ray's
    "Screenshot captured but structured data extraction pending", 2026-03-04);
    those are appended to `unscored`, when given, so the run can report them."""
    rows = []
    for p in sorted((data_dir / "comparisons").glob("*.json")):
        try:
            with open(p) as f:
                comp = json.load(f)
        except (json.JSONDecodeError, OSError, UnicodeDecodeError) as e:
            raise StoredDataError(f"{p.name}: unreadable ({e})")
        if not isinstance(comp, dict):
            raise StoredDataError(f"{p.name}: not a JSON object")
        d, act = comp.get("date"), comp.get("actuals")
        if not d:
            raise StoredDataError(f"{p.name}: no date")
        if (since and d < since) or (until and d > until):
            continue
        if not act:
            raise StoredDataError(f"{p.name} ({d}): no actuals")
        sources = comp.get("sources")
        if not isinstance(sources, dict):
            raise StoredDataError(f"{p.name} ({d}): no sources object")
        if not isinstance(act, dict):
            raise StoredDataError(f"{p.name} ({d}): actuals is {type(act).__name__}, not an object")
        try:
            norm = compare._normalize_actual(act)
        except _BAD_VALUE as e:
            raise StoredDataError(f"{p.name} ({d}): actuals cannot be normalized ({type(e).__name__}: {e})")
        for src, sd in sources.items():
            where = f"{p.name} ({d}), source {src}"
            if not isinstance(sd, dict):
                raise StoredDataError(f"{where}: entry is {type(sd).__name__}, not an object")
            if src == RAY and sd.get("capture_status") == "rolled" and "score" not in sd:
                # Flagged rolled capture (capture_rays.py, 11/30/2026 on): live
                # left the day unscored. Only arm (i) can score it.
                if sd.get("prediction") is not None:
                    raise StoredDataError(f"{where}: rolled capture carries a prediction but no score")
                cap = _rays_capture(data_dir, d) or {}
                rows.append({"date": d, "src": src, "raw": cap.get("forecast") or {},
                             "pred": None, "act": norm, "stored": None})
                continue
            has_pred = sd.get("prediction") is not None
            has_score = "score" in sd
            if not has_pred and not has_score and sd.get("note"):
                extra = sorted(set(sd) - NOTE_ONLY_KEYS)
                if extra:
                    raise StoredDataError(f"{where}: note-only entry carries other fields ({', '.join(extra)})")
                if unscored is not None:
                    unscored.append({"date": d, "src": src, "note": sd["note"]})
                continue
            if not has_pred:
                raise StoredDataError(f"{where}: score without a prediction")
            score = sd.get("score")
            if not isinstance(score, dict):
                raise StoredDataError(f"{where}: prediction without a score")
            if not isinstance(score.get("score"), (int, float)):
                raise StoredDataError(f"{where}: score object has no numeric score")
            pred = sd["prediction"]
            if not isinstance(pred, dict):
                raise StoredDataError(f"{where}: prediction is {type(pred).__name__}, not an object")
            try:
                contract = compare._to_contract(pred)
            except _BAD_VALUE as e:
                raise StoredDataError(f"{where}: prediction cannot be read ({type(e).__name__}: {e})")
            rows.append({"date": d, "src": src, "raw": pred, "pred": contract, "act": norm,
                         "stored": score["score"]})
    return rows


def _rays_capture(data_dir, d):
    pred_dir = data_dir / "predictions" / d
    for name in ("rays_boone.rebuilt.json", "rays_boone.json"):
        p = pred_dir / name
        if p.exists():
            try:
                return json.load(open(p))
            except (json.JSONDecodeError, OSError):
                return None
    return None


def rolled_ray_dates(data_dir, dates):
    """Dates whose Ray capture was taken after the page rolled to tonight."""
    out = set()
    for d in dates:
        cap = _rays_capture(data_dir, d)
        if cap and is_rolled_capture(cap):
            out.add(d)
    return out


def ray_dayahead(data_dir, d, same_day_raw):
    """Ray's forecast for `d` from the prior day's capture, as a contract, or
    None when no prior capture has a row with a high for `d`. The day-ahead row
    carries the daytime high and description; when its low is blank the
    same-day strip low is kept (tonight's low is still right on a rolled page)."""
    prev = (_date.fromisoformat(d) - timedelta(days=1)).isoformat()
    cap = _rays_capture(data_dir, prev)
    if not cap:
        return None
    m = next((x for x in (cap.get("daily") or []) if x.get("date") == d), None)
    if not m or m.get("high_f") is None:
        return None
    low = m.get("low_f")
    if low is None:
        low = compare._get_low(same_day_raw or {})
    pred = {"today_high_f": m["high_f"], "tonight_low_f": low}
    for k in ("category", "daytime_desc", "wind_mph", "wind_lo", "wind_hi", "precip_type"):
        if m.get(k) is not None:
            pred[k] = m[k]
    return compare._to_contract(pred)


def load_hourly(path):
    h = json.load(open(path))
    return dict(zip(h["hourly"]["time"], h["hourly"]["temperature_2m"]))


def overnight_min(temps, d, start_h=OVERNIGHT_START_H, end_h=OVERNIGHT_END_H):
    """Minimum hourly temperature from start_h on `d` to end_h on `d`+1 (local
    time), or None with fewer than OVERNIGHT_MIN_HOURS readings."""
    d0 = datetime.fromisoformat(d + "T00:00")
    t, end = d0 + timedelta(hours=start_h), d0 + timedelta(days=1, hours=end_h)
    vals = []
    while t <= end:
        v = temps.get(t.strftime("%Y-%m-%dT%H:%M"))
        if v is not None:
            vals.append(v)
        t += timedelta(hours=1)
    return min(vals) if len(vals) >= OVERNIGHT_MIN_HOURS else None


def fetch_hourly(start, end, dest):  # pragma: no cover - network
    from capture_openmeteo import LAT, LON
    url = ("https://archive-api.open-meteo.com/v1/archive?"
           f"latitude={LAT}&longitude={LON}&start_date={start}&end_date={end}"
           "&hourly=temperature_2m&temperature_unit=fahrenheit&timezone=America/New_York")
    with urllib.request.urlopen(url, timeout=60) as r:
        body = r.read()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(body)
    return dest


# ── scoring ──────────────────────────────────────────────────────────────────
def strip_amount(pred):
    p = copy.deepcopy(pred)
    p["fields_provided"] = [f for f in p.get("fields_provided", [])
                            if f not in ("rain_amount", "snow_amount")]
    p["rain_in"] = p["snow_in"] = None
    return p


def prepare(row, arms, rolled, temps, data_dir):
    """(pred, act) for a row under the given arms, or None when the arm leaves
    the day unscored (a rolled Ray day with no prior-day row)."""
    pred, act = row["pred"], row["act"]
    if pred is None and "rolled_dayahead" not in arms:
        return None  # unscored live (flagged rolled capture); only arm (i) scores it
    if "rolled_dayahead" in arms and row["src"] == RAY and (row["date"] in rolled or pred is None):
        pred = ray_dayahead(data_dir, row["date"], row["raw"])
        if pred is None:
            return None
    if "overnight_low" in arms and row["src"] in NIGHT_LOW_SOURCES and temps is not None:
        ov = overnight_min(temps, row["date"])
        if ov is not None:
            act = dict(act, low_f=ov)
    return pred, act


def score_variant(rows, arms, rolled, temps, data_dir):
    d1 = "d1" in arms
    out, gate_elig, gate_breach = [], 0, []
    for r in rows:
        prep = prepare(r, arms, rolled, temps, data_dir)
        if prep is None:
            continue
        pred, act = prep
        s = score_prediction(pred, act, trace_form_coherence=d1)["score"]
        out.append({"date": r["date"], "src": r["src"], "score": s})
        if pred.get("precip_type") in PRECIP_FORMS and any(
                f in pred.get("fields_provided", []) for f in ("rain_amount", "snow_amount")):
            gate_elig += 1
            stripped = score_prediction(strip_amount(pred), act, trace_form_coherence=d1)["score"]
            if stripped > s:
                gate_breach.append({"date": r["date"], "src": r["src"],
                                    "with_amount": s, "without_amount": stripped})
    return out, {"eligible": gate_elig, "breaches": gate_breach}


def summarize(scored):
    by = collections.defaultdict(dict)
    for x in scored:
        by[x["src"]][x["date"]] = x["score"]
    ray = by.get(RAY, {})
    per = {}
    for src, dd in by.items():
        vals = list(dd.values())
        paired = [dd[d] - ray[d] for d in dd if d in ray]
        per[src] = {"n": len(vals), "mean": round(st.mean(vals), 2),
                    "wrong_days": sum(v < WRONG_BELOW for v in vals),
                    "gap_to_ray": (round(st.mean(paired), 2) if paired and src != RAY else None)}
    for i, src in enumerate(sorted(per, key=lambda k: -per[k]["mean"])):
        per[src]["rank"] = i + 1
    return per


def reproduce_live(rows):
    """Live rescore of every stored source-day; returns the mismatches."""
    bad = []
    for r in rows:
        if r["pred"] is None:
            continue  # live left it unscored; nothing stored to reproduce
        try:
            s = score_prediction(r["pred"], r["act"])["score"]
        except _BAD_VALUE as e:
            raise StoredDataError(f"{r['date']}, source {r['src']}: stored values cannot be scored "
                                  f"({type(e).__name__}: {e})")
        if s != r["stored"]:
            bad.append({"date": r["date"], "src": r["src"], "stored": r["stored"], "rescored": s})
    return bad


def run(rows, rolled, temps, data_dir=DATA_DIR, variants=VARIANTS):
    res = {}
    for name, arms in variants.items():
        scored, gate = score_variant(rows, arms, rolled, temps, data_dir)
        res[name] = {"arms": list(arms), "per_source": summarize(scored), "omission": gate,
                     "scored": scored}
    return res


def safety(res, top_n=3):
    """Pre-registered safety endpoints, evaluated for the S1 arm."""
    live, s1 = res["live"]["per_source"], res["S1"]["per_source"]
    top_live = sorted((k for k in live if k != RAY), key=lambda k: live[k]["rank"])[:top_n]
    top_rank_changes = [k for k in top_live if live[k]["rank"] != s1.get(k, {}).get("rank")]
    ray_mean = s1.get(RAY, {}).get("mean")
    ahead_of_ray = [k for k in s1 if k != RAY and ray_mean is not None and s1[k]["mean"] <= ray_mean]
    return {
        "top_sources": top_live,
        "top_rank_changes": top_rank_changes,
        "ray_behind_every_free_source": not ahead_of_ray,
        "free_sources_not_ahead_of_ray": ahead_of_ray,
        "omission_breaches": {n: len(v["omission"]["breaches"]) for n, v in res.items()},
    }


# ── CLI ──────────────────────────────────────────────────────────────────────
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--hourly", type=Path, help="Open-Meteo archive JSON with hourly temperature_2m")
    ap.add_argument("--fetch-hourly", action="store_true", help="download the hourly archive first")
    ap.add_argument("--since")
    ap.add_argument("--until")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--data-dir", type=Path, default=DATA_DIR)
    a = ap.parse_args(argv)

    unscored = []
    try:
        rows = load_rows(a.data_dir, a.since, a.until, unscored=unscored)
    except StoredDataError as e:
        print(f"Stopping: malformed stored data, so the live side cannot be checked in full: {e}")
        return 2
    if unscored:
        print(f"Stored source-days with no prediction and no score (note only, reported, not scored): "
              f"{len(unscored)}")
        for u in unscored:
            print(f"  {u['date']} {u['src']}: {u['note']}")
    if not rows:
        print("No scored source-days in range.")
        return 1
    dates = sorted({r["date"] for r in rows})
    try:
        bad = reproduce_live(rows)
    except StoredDataError as e:
        print(f"Stopping: malformed stored data, so the live side cannot be checked in full: {e}")
        return 2
    n_stored = sum(r["pred"] is not None for r in rows)
    print(f"Live reproduction: {n_stored - len(bad)}/{n_stored} stored source-day scores reproduced exactly "
          f"({dates[0]} to {dates[-1]})")
    if bad:
        for b in bad[:20]:
            print(f"  MISMATCH {b}")
        print("Stopping: the live side must reproduce stored scores before the shadow side is trusted.")
        return 2

    # A fetched archive waits in a temporary folder and moves under --out only
    # after the omission check passes, so a failed run leaves --out untouched.
    hourly_path, fetched_tmp = a.hourly, None
    if a.fetch_hourly:
        end = (_date.fromisoformat(dates[-1]) + timedelta(days=1)).isoformat()
        fetched_tmp = Path(tempfile.mkdtemp(prefix="shadow-hourly-"))
        hourly_path = fetch_hourly(dates[0], end, fetched_tmp / f"hourly_{dates[0]}_{end}.json")
    if hourly_path is None:
        print("No --hourly file: arm (ii) cannot run. Pass --hourly PATH or --fetch-hourly.")
        return 1
    temps = load_hourly(hourly_path)
    rolled = rolled_ray_dates(a.data_dir, dates)
    ray_rows = [r for r in rows if r["src"] == RAY]
    ray_rolled = [r for r in ray_rows if r["date"] in rolled or r["pred"] is None]
    recovered = [r for r in ray_rolled if ray_dayahead(a.data_dir, r["date"], r["raw"]) is not None]
    night_cov = sum(1 for r in rows if r["src"] in NIGHT_LOW_SOURCES and overnight_min(temps, r["date"]) is not None)
    night_all = sum(1 for r in rows if r["src"] in NIGHT_LOW_SOURCES)
    print(f"Rolled Ray captures among Ray days (scored live or flagged): {len(ray_rolled)}/{len(ray_rows)} "
          f"(recoverable from the prior day's capture: {len(recovered)})")
    print(f"Overnight minimum available for {night_cov}/{night_all} Ray/NWS source-days "
          f"(others keep the calendar low)")

    res = run(rows, rolled, temps, a.data_dir)
    live, s1 = res["live"]["per_source"], res["S1"]["per_source"]
    print("\nsource          |    n | live mean | S1 mean | live gap | S1 gap | live rank | S1 rank")
    for src in sorted(live, key=lambda k: live[k]["rank"]):
        L, S = live[src], s1.get(src, {})
        g = lambda v: f"{v:6.2f}" if v is not None else "   n/a"  # noqa: E731
        print(f"{src:15s} | {L['n']:4d} | {L['mean']:9.2f} | {S.get('mean', float('nan')):7.2f} | "
              f"{g(L['gap_to_ray'])}   | {g(S.get('gap_to_ray'))} | {L['rank']:9d} | {S.get('rank', 0):7d}")
    print("\nPer-arm means (attribution):")
    names = list(res)
    print("source          | " + " | ".join(f"{n:>17s}" for n in names))
    for src in sorted(live, key=lambda k: live[k]["rank"]):
        print(f"{src:15s} | " + " | ".join(
            f"{res[n]['per_source'].get(src, {}).get('mean', float('nan')):9.2f} r{res[n]['per_source'].get(src, {}).get('rank', 0):<2d}    "
            for n in names))
    rc = [s for s in live if live[s]["rank"] != s1.get(s, {}).get("rank")]
    changes = ", ".join("%s %s->%s" % (s, live[s]["rank"], s1[s]["rank"]) for s in rc) or "none"
    print("\nRank changes, live to S1: " + changes)
    for n in names:
        rp = res[n]["per_source"].get(RAY, {})
        print(f"Ray days graded Wrong (<{WRONG_BELOW}), {n}: {rp.get('wrong_days')} of {rp.get('n')}")
    for n in names:
        g = res[n]["omission"]
        print(f"Omission check, {n}: {len(g['breaches'])} of {g['eligible']} amount-days score higher "
              f"with the amount deleted")
    sf = safety(res)
    print(f"\nSafety: top sources {sf['top_sources']} rank changes {sf['top_rank_changes'] or 'none'}; "
          f"Ray behind every free source: {sf['ray_behind_every_free_source']}; "
          f"omission breaches {sf['omission_breaches']}")

    breached = [n for n in names if res[n]["omission"]["breaches"]]
    if breached:
        # Safety endpoint: a variant that pays a source for leaving a
        # forecast field blank fails the run, and no outputs are written.
        print(f"\nStopping: omission breaches in {', '.join(breached)}; no outputs written.")
        if fetched_tmp:
            shutil.rmtree(fetched_tmp, ignore_errors=True)
        return 3

    stamp = datetime.now().strftime("%Y-%m-%d")
    a.out.mkdir(parents=True, exist_ok=True)
    if fetched_tmp:
        kept = a.out / "cache" / hourly_path.name
        kept.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(hourly_path), str(kept))
        shutil.rmtree(fetched_tmp, ignore_errors=True)
        hourly_path = kept
    meta = {"generated": datetime.now().isoformat(timespec="seconds"), "date_range": [dates[0], dates[-1]],
            "rows": len(rows), "live_reproduced": n_stored - len(bad), "note_only_unscored": unscored,
            "rolled_unscored_live": sorted(r["date"] for r in rows if r["pred"] is None), "rolled_ray_dates": sorted(rolled),
            "recovered_rolled_dates": sorted(r["date"] for r in recovered),
            "overnight_window": [OVERNIGHT_START_H, OVERNIGHT_END_H], "hourly_file": str(hourly_path),
            "safety": sf}
    jpath = a.out / f"{stamp}-shadow.json"
    json.dump({"meta": meta, "variants": {n: {k: v for k, v in r.items() if k != "scored"} for n, r in res.items()}},
              open(jpath, "w"), indent=1)
    cpath = a.out / f"{stamp}-shadow.csv"
    live_by = {(x["date"], x["src"]): x["score"] for x in res["live"]["scored"]}
    s1_by = {(x["date"], x["src"]): x["score"] for x in res["S1"]["scored"]}
    with open(cpath, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "source", "stored", "live", "S1", "delta", "ray_rolled"])
        for r in rows:
            k = (r["date"], r["src"])
            s = s1_by.get(k)
            w.writerow([r["date"], r["src"], r["stored"], live_by.get(k), s,
                        (round(s - live_by[k], 1) if s is not None and k in live_by else None),
                        r["src"] == RAY and (r["date"] in rolled or r["pred"] is None)])
    print(f"\nWrote {jpath}\nWrote {cpath}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
