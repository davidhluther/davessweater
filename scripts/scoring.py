"""Pure scoring engine for Dave's Sweater — the coupled, snow-aware model.
No I/O. Inputs are normalized prediction/actual dicts (see plan contract)."""

# Temperature (recalibrated 2026-07-26): the full-credit window tightened from
# 2°F to 1°F so temperature stops saturating the scale (a day-ahead high within
# 2°F used to earn the full 30 ~60% of the time, freezing 60% of the 100 points).
# Slope stays at -3 pts/°F beyond the window — the owner chose the gentler
# register over -4. 1°F is the "essentially perfect" threshold.
TEMP_TOL, TEMP_SLOPE = 1.0, 3.0
WIND_TOL, WIND_SLOPE = 3.0, 2.0
WIND_WIDTH_K = 0.25  # vagueness tax: a quarter of the forecast-range width is added to the error (lowered from 0.5, owner decision 12/01/2026)
RAIN_TOL, RAIN_SLOPE = 0.1, 20.0
SNOW_MIN_TOL, SNOW_PCT, SNOW_SLOPE = 1.0, 0.20, 2.0
TYPE_TRACE_CREDIT = 6.0  # none-vs-precip disagreement inside the amount tolerances

# Merged 20-pt precip field (recalibrated 2026-07-26). Precip type + amount are
# fused into one field so the same wet/dry fact is not graded twice. Sub-maxes on
# a precip day: 10-pt identification + 10-pt amount. On a dry day the whole 20 is
# a single amount-band-vs-zero (type and amount encode the same fact there).
PRECIP_MAX = 20.0
WRONG_FORM_AMOUNT_CAP = 5.0  # cap amount credit when a real precip form is misnamed


def precip_type(rain_in, snow_in):
    r = (rain_in or 0) > 0.005
    s = (snow_in or 0) > 0.05
    if r and s:
        return "mixed"
    if s:
        return "snow"
    if r:
        return "rain"
    return "none"


def _band(pred, actual, maxpts, tol, slope):
    if pred is None or actual is None:
        return 0.0
    err = abs(pred - actual)
    return round(max(0.0, maxpts - max(0.0, err - tol) * slope), 1)


def _wind_interval(pred):
    lo, hi = pred.get("wind_lo"), pred.get("wind_hi")
    if lo is not None and hi is not None:
        return (min(lo, hi), max(lo, hi))
    w = pred.get("wind_mph")
    return (w, w) if w is not None else None


def _wind_points(pred, actual):
    if "wind" not in pred.get("fields_provided", []):
        return None
    iv = _wind_interval(pred); aw = actual.get("wind_mph")
    if iv is None or aw is None:
        return None
    lo, hi = iv
    eff = abs((lo + hi) / 2.0 - aw) + WIND_WIDTH_K * (hi - lo)
    return round(max(0.0, 20 - max(0.0, eff - WIND_TOL) * WIND_SLOPE), 1)


def _snow_tol(actual_snow):
    return max(SNOW_MIN_TOL, (actual_snow or 0) * SNOW_PCT)


_PRECIP_TYPES = {"rain", "snow", "mixed"}


def _is_trace(rain_in, snow_in):
    """Amounts the amount score already treats as indistinguishable from zero."""
    return (rain_in or 0) <= RAIN_TOL and (snow_in or 0) <= SNOW_MIN_TOL


def _type_points(pred, actual, pred_type, actual_type):
    if pred_type == actual_type:
        return 10.0
    if pred_type in _PRECIP_TYPES and actual_type in _PRECIP_TYPES:
        return 4.0
    # Trace band: the type boundary (0.005" rain / 0.05" snow) sits far below the
    # amount tolerances (0.1" / 1"), so without this rule a "none" forecast on a
    # trace day scores 0/10 on type beside a 10/10 on amount — the same claim
    # graded fully wrong and fully right at once. When the precip side of a
    # none-vs-precip disagreement is inside the amount tolerances, the miss is
    # partial, not total. A source that names precip but omits the total cannot
    # claim the band (no gain by omission).
    if pred_type == "none" and actual_type in _PRECIP_TYPES:
        if _is_trace(actual.get("rain_in"), actual.get("snow_in")):
            return TYPE_TRACE_CREDIT
    elif actual_type == "none" and pred_type in _PRECIP_TYPES:
        fp = pred.get("fields_provided", [])
        needs_rain = pred_type in ("rain", "mixed")
        needs_snow = pred_type in ("snow", "mixed")
        if ((not needs_rain or ("rain_amount" in fp and pred.get("rain_in") is not None))
                and (not needs_snow or ("snow_amount" in fp and pred.get("snow_in") is not None))
                and _is_trace(pred.get("rain_in"), pred.get("snow_in"))):
            return TYPE_TRACE_CREDIT
    return 0.0


def _amount_points(pred, actual, actual_type, maxpts=10.0):
    """Amount accuracy over `maxpts` (default the 10-pt precip-day sub-max; the
    merged field's dry-day path calls it with maxpts=PRECIP_MAX to score the
    amount band against zero over the full 20)."""
    fp = pred.get("fields_provided", [])
    if actual_type == "none":
        parts = []
        if "rain_amount" in fp:
            parts.append(_band(pred.get("rain_in"), 0.0, maxpts, RAIN_TOL, RAIN_SLOPE))
        if "snow_amount" in fp:
            parts.append(_band(pred.get("snow_in"), 0.0, maxpts, _snow_tol(0), SNOW_SLOPE))
        return round(sum(parts) / len(parts), 1) if parts else None
    if actual_type == "rain":
        if "rain_amount" not in fp:
            return None
        return _band(pred.get("rain_in"), actual.get("rain_in"), maxpts, RAIN_TOL, RAIN_SLOPE)
    if actual_type == "snow":
        if "snow_amount" not in fp:
            return None
        return _band(pred.get("snow_in"), actual.get("snow_in"), maxpts, _snow_tol(actual.get("snow_in")), SNOW_SLOPE)
    half = maxpts / 2.0
    parts = []
    if "rain_amount" in fp:
        parts.append(_band(pred.get("rain_in"), actual.get("rain_in"), half, RAIN_TOL, RAIN_SLOPE))
    if "snow_amount" in fp:
        parts.append(_band(pred.get("snow_in"), actual.get("snow_in"), half, _snow_tol(actual.get("snow_in")), SNOW_SLOPE))
    return round(sum(parts), 1) if parts else None


def _precip_20(pred, actual, pred_type, actual_type, trace_form_coherence=False):
    """The merged 20-pt precip field. Returns (points, amount_answered).

    Folds the old precip_type (10) + precip_amount (10) into one field so a
    single wet/dry fact is never graded twice.

    - Dry day: score the predicted amount against zero over the full 20 — on a
      dry day the type and the amount encode the same fact, so there is no
      separate type sub-score to double-count it. A source that named precip but
      gave no numeric amount can't be scored on the band, so it falls back to the
      type judgement (trace credit included) scaled ×2 to the 20-pt field; a
      "none" forecast always carries an implied-zero amount (compare._to_contract)
      and so earns the full band on a dry day.
    - Precip day: 10-pt identification (the old _type_points, incl. the trace-band
      credit) + a 10-pt amount. The amount is capped at 5 when a real precip form
      is misnamed (you shouldn't bank amount accuracy while calling snow "rain"),
      and forfeited to 0 when the source named precip but omitted the total (no
      gain by omission — identification points are still kept).

    `amount_answered` is True iff the amount sub-component was scored; it drives
    the merged field's coverage and matches the old precip_amount coverage
    exactly (so the "Ray never publishes a precip amount" disclosure is intact).
    A none-vs-trace disagreement is NOT treated as a misnamed form: the trace-band
    credit already handles the partial type call, and the amount-vs-observed stays
    honest (predicting 0" when a trace fell is an accurate amount).

    `trace_form_coherence` (SHADOW ONLY, default False; the live pipeline never
    sets it) is option D1 from the 11/30/2026 scoring analysis: on a trace day
    (observed amounts inside the amount tolerances) a wrong-form precip call
    gets the same 6-pt identification credit a dry call gets and the wrong-form
    amount cap does not apply, so one small miss is not charged twice. Omission
    is still never rewarded: a precip call with no total keeps forfeiting the
    amount. See scripts/shadow_scoring.py."""
    fp = pred.get("fields_provided", [])
    if "precip_type" not in fp:
        return None, False  # source published no precip forecast at all
    if actual_type == "none":
        amt = _amount_points(pred, actual, actual_type, PRECIP_MAX)
        if amt is not None:
            return amt, True
        return round(_type_points(pred, actual, pred_type, actual_type) * 2, 1), False
    ident = _type_points(pred, actual, pred_type, actual_type)  # 0..10
    trace_d1 = (trace_form_coherence
                and _is_trace(actual.get("rain_in"), actual.get("snow_in")))
    if trace_d1 and pred_type in _PRECIP_TYPES and pred_type != actual_type:
        ident = max(ident, TYPE_TRACE_CREDIT)
    amt = _amount_points(pred, actual, actual_type)             # 0..10 or None (forfeit)
    if amt is None:
        return round(ident, 1), False
    if pred_type != actual_type and pred_type in _PRECIP_TYPES and not trace_d1:
        amt = min(amt, WRONG_FORM_AMOUNT_CAP)
    return round(ident + amt, 1), True


def _score_grade(score):
    if score >= 90:
        return {"verdict": "right", "ray_count": 5}
    if score >= 75:
        return {"verdict": "right", "ray_count": 4}
    if score >= 60:
        return {"verdict": "meh", "ray_count": 3}
    if score >= 40:
        return {"verdict": "wrong", "ray_count": 2}
    return {"verdict": "wrong", "ray_count": 1}


def _delta(p, a):
    return round(abs(p - a), 3) if (p is not None and a is not None) else None


def _bd(points, maxpts, predicted, actual):
    """Breakdown entry carrying the predicted/actual differential."""
    return {"points": points, "max": maxpts, "scored": points is not None,
            "predicted": predicted, "actual": actual, "error": _delta(predicted, actual)}


def _amount_bd(pred, actual, actual_type, points):
    """Precip-amount breakdown — predicted vs actual in the unit that fell."""
    fp = pred.get("fields_provided", [])
    if actual_type == "snow":
        predicted = pred.get("snow_in") if "snow_amount" in fp else None
        observed, unit = round(actual.get("snow_in") or 0, 3), "in_snow_depth"
    elif actual_type in ("rain", "mixed"):
        predicted = pred.get("rain_in") if "rain_amount" in fp else None
        observed, unit = round(actual.get("rain_in") or 0, 3), "in_liquid"
    else:  # none fell
        predicted = pred.get("rain_in") if "rain_amount" in fp else None
        observed, unit = 0.0, "in_liquid"
    return {"points": points, "max": 10, "scored": points is not None,
            "predicted": predicted, "actual": observed, "error": _delta(predicted, observed), "unit": unit}


def _precip_bd(pred, actual, actual_type, points):
    """Merged precip breakdown row (max 20). Predicted/actual mirror the amount
    comparison — the informative axis — with the type call folded into `points`."""
    bd = _amount_bd(pred, actual, actual_type, points)
    bd["max"] = 20
    return bd


def score_prediction(pred, actual, *, trace_form_coherence=False):
    """Score one forecast against one day's actuals (100-pt scale).

    `trace_form_coherence` is a shadow-test switch (default OFF). The live
    pipeline (compare.py, rescore_history.py, leadtime.py) never passes it, so
    live and stored scores are unchanged. See _precip_20."""
    fp = pred.get("fields_provided", [])
    actual_type = precip_type(actual.get("rain_in"), actual.get("snow_in"))

    high = _band(pred.get("high_f"), actual.get("high_f"), 30, TEMP_TOL, TEMP_SLOPE) if "high" in fp else None
    low = _band(pred.get("low_f"), actual.get("low_f"), 30, TEMP_TOL, TEMP_SLOPE) if "low" in fp else None
    wind = _wind_points(pred, actual)
    precip, precip_amount_answered = _precip_20(pred, actual, pred.get("precip_type"), actual_type,
                                                trace_form_coherence=trace_form_coherence)

    iv = _wind_interval(pred) if "wind" in fp else None
    if iv is None:
        wind_predicted, wind_mid = None, None
    else:
        lo, hi = iv
        wind_mid = (lo + hi) / 2.0
        wind_predicted = f"{lo}-{hi}" if lo != hi else wind_mid

    total = round(sum((p or 0) for p in (high, low, wind, precip)), 1)
    breakdown = {
        "high_temp": _bd(high, 30, pred.get("high_f") if "high" in fp else None, actual.get("high_f")),
        "low_temp": _bd(low, 30, pred.get("low_f") if "low" in fp else None, actual.get("low_f")),
        "wind": {"points": wind, "max": 20, "scored": wind is not None,
                 "predicted": wind_predicted, "actual": actual.get("wind_mph"),
                 "error": _delta(wind_mid, actual.get("wind_mph"))},
        "precip": _precip_bd(pred, actual, actual_type, precip),
    }
    # Coverage is "points is not None" for every field except precip, whose
    # coverage tracks whether the AMOUNT sub-component was answered (the axis with
    # real variation — a source can earn identification points while forfeiting
    # the amount, so the merged field stays "scored" but its coverage is False).
    coverage = {k: v["points"] is not None for k, v in breakdown.items()}
    coverage["precip"] = precip_amount_answered
    return {
        "score": total,
        "grade": _score_grade(total),
        "coverage": coverage,
        "breakdown": breakdown,
    }
