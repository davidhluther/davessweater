#!/usr/bin/env python3
"""
capture_rays.py — scrape current conditions + forecast Hi/Lo from raysweather.com/Forecast/Boone
Saves:
  data/predictions/YYYY-MM-DD/rays_boone.json
  data/predictions/YYYY-MM-DD/rays_forecast.png   (full-page screenshot)

Run at 7:00 AM EST via GitHub Actions.
"""

import asyncio
import json
import re
import sys
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path

# Playwright is only needed for live scraping (scrape()). The text-parsing
# helpers below are pure stdlib so they can be imported in a stdlib-only runtime
# (e.g. the historical backfill that re-parses saved raw_text). Import lazily so
# a missing Playwright never blocks importing the parsers.
try:
    from playwright.async_api import async_playwright, TimeoutError as PWTimeout
    _PLAYWRIGHT_IMPORT_ERROR = None
except ImportError as _e:  # pragma: no cover - exercised only without Playwright
    async_playwright = None
    PWTimeout = Exception
    _PLAYWRIGHT_IMPORT_ERROR = _e

# ── config ─────────────────────────────────────────────────────────────────────

URL       = "https://raysweather.com/Forecast/Boone"
ROOT      = Path(__file__).resolve().parent.parent
EST       = ZoneInfo("America/New_York")
TODAY     = datetime.now(EST).strftime("%Y-%m-%d")
OUT_DIR   = ROOT / "data" / "predictions" / TODAY
OUT_JSON  = OUT_DIR / "rays_boone.json"
OUT_PNG   = OUT_DIR / "rays_forecast.png"

# Viewport that matches Ray's mobile card layout
VIEWPORT  = {"width": 390, "height": 844}

# How long to wait for the JS-rendered content to appear (ms)
TIMEOUT   = 20_000

# ── helpers ───────────────────────────────────────────────────────────────────

def parse_temp(raw: str) -> float | None:
    """Extract numeric temp from strings like '72', '72°', '72°F', 'Hi 72', 'Lo 47'."""
    if not raw:
        return None
    m = re.search(r"[-\d.]+", raw.replace("°", "").replace("F", "").strip())
    return float(m.group()) if m else None


def parse_wind(raw: str) -> dict:
    """
    Parse strings like 'S @ 3 mph' or 'NW @ 12 mph'.
    Returns {'direction': 'S', 'speed_mph': 3.0, 'raw': 'S @ 3 mph'}
    """
    out = {"direction": None, "speed_mph": None, "raw": raw.strip()}
    m = re.match(r"([A-Z]{1,3})\s*@\s*([\d.]+)\s*mph", raw.strip(), re.I)
    if m:
        out["direction"] = m.group(1).upper()
        out["speed_mph"] = float(m.group(2))
    return out


def parse_number(raw: str) -> float | None:
    """Extract first number from a string like '75 %' or '0.01 "'."""
    m = re.search(r"[-\d.]+", raw or "")
    return float(m.group()) if m else None

# ── main scrape ───────────────────────────────────────────────────────────────

async def scrape() -> dict:
    if async_playwright is None:
        raise RuntimeError(
            "playwright not installed. Run: pip install playwright && "
            f"playwright install chromium ({_PLAYWRIGHT_IMPORT_ERROR})"
        )
    captured_at = datetime.now(EST).isoformat()
    result = {
        "date":         TODAY,
        "captured_at":  captured_at,
        "url":          URL,
        "current":      {},
        "forecast":     {},
        "narrative":    "",
        "raw_text":     "",
        "daily":        [],
        "error":        None,
    }

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        ctx = await browser.new_context(
            viewport=VIEWPORT,
            user_agent=(
                "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
                "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
            ),
        )
        page = await ctx.new_page()

        try:
            await page.goto(URL, wait_until="domcontentloaded", timeout=TIMEOUT)

            # Wait for the page to render
            await page.wait_for_selector("text=Boone", timeout=TIMEOUT)
            await page.wait_for_timeout(4000)

            # ── SCREENSHOT (Forecast tab) ────────────────────────────────
            OUT_DIR.mkdir(parents=True, exist_ok=True)
            await page.evaluate("window.scrollTo(0, 0)")
            await page.screenshot(path=str(OUT_PNG), full_page=False)
            print(f"  screenshot saved → {OUT_PNG}")

            # ── GRAB FULL PAGE TEXT (Forecast tab) ────────────────────────
            forecast_text = await page.inner_text("body")
            result["raw_text"] = forecast_text
            print(f"  raw text length: {len(forecast_text)} chars")

            # Parse current temp from "Right Now" section: "XX.X°F"
            result["current"] = _parse_current_from_text(forecast_text)

            # Parse the strip, the daily entries (anchored to the capture
            # date) and the narrative; detect a page already rolled to
            # "Tonight" (late capture) so tomorrow's high is never recorded
            # as today's. The day-0 canary and the "Today's forecast ...
            # High N" fallback run inside parse_capture_text on normal pages.
            parsed = parse_capture_text(forecast_text, TODAY)
            result["forecast"] = parsed["forecast"]
            result["daily"] = parsed["daily"]
            result["narrative"] = parsed["narrative"]
            result["capture_status"] = parsed["capture_status"]
            if parsed["rolled_reasons"]:
                result["rolled_reasons"] = parsed["rolled_reasons"]
                print(f"  WARNING: page already rolled to tonight ({'; '.join(parsed['rolled_reasons'])}); "
                      f"capture recorded as '{CAPTURE_STATUS_ROLLED}', today's high left blank")

            # ── CLICK "Current" TAB for detailed conditions ───────────────
            try:
                current_tab = await page.query_selector("text=Current")
                if current_tab:
                    await current_tab.click()
                    await page.wait_for_timeout(2000)
                    current_text = await page.inner_text("body")
                    current_conditions = _parse_current_conditions(current_text)
                    # Merge into current — don't overwrite temp if we already have it
                    for k, v in current_conditions.items():
                        if v is not None and (result["current"].get(k) is None):
                            result["current"][k] = v
                    print(f"  current conditions from tab: {current_conditions}")
            except Exception as e:
                print(f"  WARNING: couldn't click Current tab: {e}")

        except PWTimeout:
            result["error"] = f"Timeout after {TIMEOUT}ms waiting for page to render"
            print(f"  ERROR: {result['error']}")
            OUT_DIR.mkdir(parents=True, exist_ok=True)
            try:
                await page.screenshot(path=str(OUT_PNG), full_page=False)
            except Exception:
                pass
        except Exception as e:
            result["error"] = str(e)
            print(f"  ERROR: {e}")
        finally:
            await browser.close()

    return result


def _parse_current_from_text(text: str) -> dict:
    """
    Parse current temp from the Forecast tab text.
    Looks for the "Right Now" section with temp like "45.4°F" or "67.9°F".
    """
    current = {
        "temp_f":       None,
        "feels_like_f": None,
        "wind":         None,
        "wind_dir":     None,
        "wind_mph":     None,
        "gust_mph":     None,
        "humidity_pct": None,
        "rainfall_in":  None,
    }

    # Current temp: look for "XX.X°F" pattern (Ray's format)
    # The temp appears near "Right Now" as a standalone line like "45.4°F"
    m = re.search(r"Right Now\s*\n\s*([\d.]+)\s*°\s*F", text, re.I)
    if m:
        current["temp_f"] = float(m.group(1))
    else:
        # Fallback: look for standalone "XX.X°F" lines
        for line in text.splitlines():
            line = line.strip()
            m = re.fullmatch(r"([\d.]+)\s*°\s*F?", line)
            if m:
                val = float(m.group(1))
                if 0 < val < 120:
                    current["temp_f"] = val
                    break

    return current


def _parse_current_conditions(text: str) -> dict:
    """
    Parse detailed current conditions from the 'Current' tab text.
    Ray's format:
      Feels Like: 46.1°
      Wind: WNW @ 0 mph
      Gust: 0 mph
      Humidity: 95 %
      Rainfall: 0 "
    """
    current = {
        "temp_f":       None,
        "feels_like_f": None,
        "wind":         None,
        "wind_dir":     None,
        "wind_mph":     None,
        "gust_mph":     None,
        "humidity_pct": None,
        "rainfall_in":  None,
    }

    lines = [l.strip() for l in text.splitlines() if l.strip()]

    for line in lines:
        ll = line.lower()
        if "feels like" in ll:
            current["feels_like_f"] = parse_temp(line.split(":")[-1])
        elif re.match(r"^wind\s*:", ll):
            raw_wind = line.split(":", 1)[-1].strip()
            w = parse_wind(raw_wind)
            current["wind"]     = w["raw"]
            current["wind_dir"] = w["direction"]
            current["wind_mph"] = w["speed_mph"]
        elif re.match(r"^gust\s*:", ll):
            current["gust_mph"] = parse_number(line.split(":", 1)[-1])
        elif re.match(r"^humidity\s*:", ll):
            current["humidity_pct"] = parse_number(line.split(":", 1)[-1])
        elif re.match(r"^rainfall\s*:", ll):
            current["rainfall_in"] = parse_number(line.split(":", 1)[-1])

    # Also try to get temp from "XX.X°F" pattern
    m = re.search(r"Right Now\s*\n\s*([\d.]+)\s*°\s*F", text, re.I)
    if m:
        current["temp_f"] = float(m.group(1))

    return current


def _parse_forecast_from_text(text: str) -> dict:
    """
    Parse forecast Hi/Lo from Ray's forecast strip.
    Ray's actual format (from raw_text):
      Thursday
      Daytime
      Hi: 72
      Overnight
      Lo: 50
    Also handles "Hi 72" without colon.
    """
    forecast = {
        "today_high_f": None,
        "tonight_low_f": None,
        "raw_strip": [],
    }

    lines = [l.strip() for l in text.splitlines() if l.strip()]

    # Collect all Hi/Lo values in order — handle both "Hi: 72" and "Hi 72"
    hi_lo_pairs = []
    for line in lines:
        m_hi = re.match(r"^Hi:?\s+([\d.]+)", line, re.I)
        m_lo = re.match(r"^Lo:?\s+([\d.]+)", line, re.I)
        if m_hi:
            hi_lo_pairs.append(("hi", float(m_hi.group(1))))
        elif m_lo:
            hi_lo_pairs.append(("lo", float(m_lo.group(1))))

    forecast["raw_strip"] = hi_lo_pairs

    if hi_lo_pairs:
        his = [v for t, v in hi_lo_pairs if t == "hi"]
        los = [v for t, v in hi_lo_pairs if t == "lo"]
        forecast["today_high_f"]  = his[0] if his else None
        forecast["tonight_low_f"] = los[0] if los else None

    # Fallback: try to extract from narrative "High XX°" or "Low XX°"
    if forecast["today_high_f"] is None:
        m = re.search(r"\bHigh\s+([\d.]+)\s*°", text)
        if m:
            forecast["today_high_f"] = float(m.group(1))
    if forecast["tonight_low_f"] is None:
        m = re.search(r"\bLow\s+([\d.]+)\s*°", text)
        if m:
            forecast["tonight_low_f"] = float(m.group(1))

    return forecast


def _parse_wind_from_desc(desc: str) -> float | None:
    """
    Extract wind speed from a forecast description string.
    Handles patterns like:
      "SSW wind 5-15 mph"  → 10.0  (midpoint)
      "West wind 5-15 mph" → 10.0
      "NW 5-15"            → 10.0
      "Light SW wind becoming NW 5-15 & breezy" → 10.0
    Returns the midpoint of the range, or the single value if no range.
    """
    # Match "wind 5-15 mph" or "wind 5-15" or direction + "5-15"
    m = re.search(r"(?:wind\s+|[NSEW]{1,3}\s+)([\d]+)\s*[-–&]\s*([\d]+)", desc, re.I)
    if m:
        lo, hi = float(m.group(1)), float(m.group(2))
        return round((lo + hi) / 2, 1)
    # Single value: "wind 10 mph"
    m = re.search(r"wind\s+([\d]+)\s*mph", desc, re.I)
    if m:
        return float(m.group(1))
    return None


# NWS qualitative-wind → speed interval (mph). Mirrors scoring's locked mapping.
_WIND_QUALITATIVE = {
    "calm":   (0, 1),
    "light":  (1, 7),
    "breezy": (12, 20),
    "windy":  (18, 30),
    "gusty":  (18, 30),
}

# Strip gust clauses so a "gusting to 40" tail never widens the sustained-wind
# interval. Matches "gust(s)/gusting to/up to/of N" and the trailing number.
_GUST_CLAUSE_RE = re.compile(
    r"gust(?:s|ing)?\s+(?:to|up\s+to|of|near|around)?\s*\d+",
    re.I,
)
# Numeric ranges like "5-10", "5–10" (en dash), or "5 - 10".
_WIND_RANGE_RE = re.compile(r"(\d+)\s*[-–]\s*(\d+)\s*mph", re.I)
# Single approximate value: "around/about/near 5 mph".
_WIND_AROUND_RE = re.compile(r"(?:around|about|near(?:ly)?)\s+(\d+)\s*mph", re.I)
# Any remaining "N mph" single value.
_WIND_SINGLE_RE = re.compile(r"(\d+)\s*mph", re.I)

# A qualitative descriptor counts as a WIND descriptor only when it sits next to
# the word "wind" (either order, within a couple of words). This keeps "light"
# from "light shower"/"light rain" out of the wind interval. The descriptor and
# "wind" must be on the same side of a clause break — we scan each clause.
_QUAL_WORDS_RE = re.compile(
    r"\b(calm|light|breezy|windy|gusty)\b", re.I
)


def _qualitative_wind_interval(text: str):
    """
    Map NWS qualitative wind descriptors to an interval, but ONLY for words that
    actually qualify the wind (adjacent to a "wind" token in the same clause).

    Returns ``(lo, hi)`` (the union of every qualifying descriptor) or ``None``.
    Used solely as the no-number fallback inside :func:`_parse_wind_interval`.
    """
    endpoints = []
    # Split on clause boundaries so "light shower; calm wind" only contributes
    # the "calm" (which is adjacent to "wind"), not the "light".
    for clause in re.split(r"[;,.]", text):
        if "wind" not in clause.lower():
            # A bare "Nearly calm" / "Breezy." with no "wind" token still reads
            # as a wind descriptor when the WHOLE clause is essentially just the
            # descriptor (no precip noun to steal it). Only allow this when the
            # clause has no precip/sky noun that the word could be modifying.
            if not _clause_is_bare_wind_descriptor(clause):
                continue
        low = clause.lower()
        for m in _QUAL_WORDS_RE.finditer(low):
            word = m.group(1)
            qlo, qhi = _WIND_QUALITATIVE[word]
            endpoints.append(qlo)
            endpoints.append(qhi)
    if not endpoints:
        return None
    return (min(endpoints), max(endpoints))


# Nouns a qualitative word might be modifying that are NOT wind (so a clause
# containing one is not a "bare wind descriptor").
_NON_WIND_NOUN_RE = re.compile(
    r"\b(shower|rain|snow|drizzle|storm|thunder|fog|cloud|sun|sky|precip|flurr|mist|frost)",
    re.I,
)


def _clause_is_bare_wind_descriptor(clause: str) -> bool:
    """
    True when a clause with no "wind" token is still unambiguously a wind
    descriptor — i.e. it contains a qualitative wind word and no competing
    non-wind noun (so "Nearly calm" / "Breezy" reads as wind, but "light shower"
    does not).
    """
    if not _QUAL_WORDS_RE.search(clause):
        return False
    return not _NON_WIND_NOUN_RE.search(clause)


def _parse_wind_interval(desc: str):
    """
    Parse a wind-speed interval ``(lo, hi)`` from a forecast description, or
    ``None`` when the text carries no wind information.

    Numbers win over words (the plan's locked rule): if the text names ANY
    sustained-wind number — a range ("5-10 mph"), an approximate single
    ("around 5 mph"), or a bare "N mph" — the interval is the min/max of those
    numbers ONLY. Qualitative descriptors are consulted *only as a fallback*,
    when no number is present at all.

    This matters because Ray routinely pairs a number with a qualitative word
    that describes a *different* part of the day or a gust, e.g.
      "SW wind 5-15 mph & gusty"          -> (5, 15)   (not (5, 30))
      "Light South wind becoming 5-15 mph" -> (5, 15)   (not (1, 15))
      "NW wind 10-20 mph, gusty at times"  -> (10, 20)
    Treating "gusty"/"windy" (NWS 18-30) or "light" (NWS 1-7) as an extra
    endpoint in those cases would blow the sustained interval out by ~25 mph and
    unfairly tax the wind score. Gusts are definitionally excluded from the
    sustained-wind interval, and a "light shower" elsewhere in the sentence must
    never be misread as "light WIND".

    Only when the text carries no number do the NWS qualitative descriptors
    apply (calm→(0,1), light→(1,7), breezy→(12,20), windy/gusty→(18,30)), and
    even then only when the descriptor co-occurs with the word "wind".

    Gust clauses ("gusting to 40") are stripped first so a peak-gust number
    never widens the sustained-wind interval.
    """
    if not desc:
        return None

    # Drop gust clauses before collecting any numbers.
    cleaned = _GUST_CLAUSE_RE.sub(" ", desc)

    endpoints = []

    # Numeric ranges first; remove them so their endpoints aren't re-counted as
    # bare singles below.
    def _take_range(m):
        endpoints.append(int(m.group(1)))
        endpoints.append(int(m.group(2)))
        return " "
    remainder = _WIND_RANGE_RE.sub(_take_range, cleaned)

    # Approximate singles ("around 5 mph"), then strip so the bare-single sweep
    # doesn't double-count them.
    def _take_around(m):
        endpoints.append(int(m.group(1)))
        return " "
    remainder = _WIND_AROUND_RE.sub(_take_around, remainder)

    # Remaining bare "N mph" singles.
    for m in _WIND_SINGLE_RE.finditer(remainder):
        endpoints.append(int(m.group(1)))

    # Numbers win: if any sustained-wind number was named, the interval is the
    # min/max of those numbers alone. Qualitative words ("gusty", "light", …)
    # are NOT unioned in — gusts are excluded by definition, and a stray "light"
    # often belongs to "light shower"/"light rain", not the wind.
    if endpoints:
        return (min(endpoints), max(endpoints))

    # No number anywhere → fall back to the NWS qualitative map, but only for a
    # descriptor that actually qualifies the WIND (adjacent to a "wind" token).
    # This keeps "Lingering light shower …" from injecting a (1, 7) wind range.
    qual = _qualitative_wind_interval(cleaned)
    return qual


def _parse_precip_type(desc: str):
    """
    Recover Ray's precipitation *type* from a forecast description.

    Returns ``"snow"``, ``"rain"``, ``"mixed"`` (both kinds named), ``"none"``
    (an explicitly dry/clear sky), or ``None`` when the text says nothing about
    precipitation either way. Amount is never inferred — Ray publishes no number.
    """
    if not desc:
        return None
    low = desc.lower()

    has_snow = bool(re.search(r"\b(?:snow|flurr|wintry|sleet|ice|icy|freezing)", low))
    # Unambiguous liquid-precip words. "shower"/"thunder"/"storm" are deliberately
    # excluded here because they attach to snow too ("snow showers", "snowstorm")
    # and would otherwise mislabel pure snow as a mix.
    has_rain_word = bool(re.search(r"\b(?:rain|drizzle)", low))
    has_wet_word = has_rain_word or bool(re.search(r"\b(?:shower|thunder|storm)", low))

    if has_snow and has_rain_word:
        return "mixed"
    if has_snow:
        return "snow"
    if has_wet_word:
        return "rain"

    if re.search(r"\b(?:clear|sunny|sun|dry|cloud|cloudy|fair|partly|mostly)\b", low):
        return "none"
    return None


def _parse_daily_forecast(text: str, capture_date: str | None = None) -> list:
    """
    Parse multi-day forecast from Ray's text.

    Ray's actual strip layout (verified against real captures) places each
    ``Hi:``/``Lo:`` line *before* the header it belongs to, and the description
    *after* that header::

      Hi: 71
      Tuesday                         <- daytime header
      Lingering light shower ...      <- daytime description
      Lo: 53
      Tuesday night                   <- night header
      Becoming mainly clear ...       <- overnight description
      Hi: 78
      Wednesday
      ...

    So the ``Hi:`` sitting *above* a weekday header is THAT day's high (not the
    block below it), and the ``Lo:`` above a "<Day> night"/"<Day> overnight"
    header is that day's low. Reading the strip top-to-bottom, we bind each
    pending ``Hi:``/``Lo:`` to the next header we meet and fold the daytime and
    overnight halves of a calendar day into a single entry. This is what fixes
    the off-by-one: the old code chunked from each weekday header to the next
    and grabbed the ``Hi:`` *following* the header, which actually belongs to
    the day after.

    The capture day is always ``daily[0]``. When Ray is captured mid-morning he
    has no bare weekday header for the capture day — only "<Day> overnight" — so
    daily[0] has no daytime ``high_f`` from the strip (it is left ``None`` and
    recovered from the headline forecast by the caller); the ``Lo:`` above the
    "overnight" header is still bound to the capture day. ``day_name`` is always
    recomputed from the assigned date so it agrees with ``date``.

    Dates are anchored to ``capture_date`` (a ``YYYY-MM-DD`` string): daily[0]
    is the capture day and each subsequent day is +1 in encounter order. When
    ``capture_date`` is omitted it defaults to today in EST (live-capture path).
    """
    days_of_week = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    day_set = set(days_of_week)
    # Night headers: "<Day> night" and "<Day> overnight" (Ray uses both forms,
    # the latter for the capture day's already-in-progress evening).
    night_re = re.compile(
        r"^(" + "|".join(days_of_week) + r")\s+(?:night|overnight)$", re.I
    )
    # Noise lines that appear inside the strip for non-subscribers.
    skip_prefixes = ("daytime", "overnight", "extended", "subscribe", "station")

    lines = [l.strip() for l in text.splitlines() if l.strip()]

    if capture_date:
        anchor_dt = datetime.strptime(capture_date, "%Y-%m-%d")
    else:
        anchor_dt = datetime.now(EST)

    # Walk the strip in reading order, accumulating one entry per calendar day in
    # encounter order. Each Hi/Lo value is "pending" until the header it precedes
    # tells us which day (and whether daytime or overnight) it belongs to.
    entries = []          # ordered list of per-day dicts
    by_base_name = {}     # base weekday name -> entry (to fold night into day)
    pending_hi = None
    pending_lo = None

    def _entry_for(base_name):
        """Return the (possibly new) entry for a base weekday name."""
        entry = by_base_name.get(base_name)
        if entry is None:
            entry = {
                "day_name": base_name,
                "high_f": None,
                "low_f": None,
                "daytime_desc": "",
                "overnight_desc": "",
            }
            by_base_name[base_name] = entry
            entries.append(entry)
        return entry

    current = None        # entry currently receiving description lines
    in_night = False      # whether description lines belong to the overnight half

    for line in lines:
        m_hi = re.match(r"^Hi:?\s+([\d.]+)", line, re.I)
        m_lo = re.match(r"^Lo:?\s+([\d.]+)", line, re.I)
        m_night = night_re.match(line)

        if m_hi:
            pending_hi = float(m_hi.group(1))
            continue
        if m_lo:
            pending_lo = float(m_lo.group(1))
            continue
        if m_night:
            base = m_night.group(1).capitalize()
            current = _entry_for(base)
            in_night = True
            if pending_lo is not None and current["low_f"] is None:
                current["low_f"] = pending_lo
            pending_lo = None
            pending_hi = None  # a stray Hi before a night header is not a daytime high
            continue
        if line in day_set:
            current = _entry_for(line)
            in_night = False
            if pending_hi is not None and current["high_f"] is None:
                current["high_f"] = pending_hi
            pending_hi = None
            continue
        if line.lower().startswith(skip_prefixes):
            continue
        # Plain description line — attach to the current day's daytime/overnight.
        if current is None:
            continue
        key = "overnight_desc" if in_night else "daytime_desc"
        current[key] = (current[key] + "; " + line) if current[key] else line

    # Finalize: anchor dates in encounter order, recompute day_name from the date
    # (so the label always agrees with the assigned calendar day), derive wind.
    daily = []
    for idx, entry in enumerate(entries):
        forecast_date = anchor_dt + timedelta(days=idx)

        # Wind interval: prefer the daytime narrative, fall back to the overnight
        # half when the daytime line carries no wind cue.
        wind_iv = _parse_wind_interval(entry["daytime_desc"])
        if wind_iv is None:
            wind_iv = _parse_wind_interval(entry["overnight_desc"])
        if wind_iv is not None:
            wind_lo, wind_hi = wind_iv
            # Keep wind_mph = interval midpoint for backward compatibility with
            # the point-scoring path and existing consumers.
            wind_mph = round((wind_lo + wind_hi) / 2, 1)
        else:
            wind_lo = wind_hi = None
            # Legacy fallback retains prior behaviour if the interval parser
            # found nothing the old midpoint parser could still recover.
            wind_mph = _parse_wind_from_desc(entry["daytime_desc"])
            if wind_mph is None:
                wind_mph = _parse_wind_from_desc(entry["overnight_desc"])

        # Precip type: prefer the daytime narrative, fall back to overnight.
        precip_type = _parse_precip_type(entry["daytime_desc"])
        if precip_type is None:
            precip_type = _parse_precip_type(entry["overnight_desc"])

        daily.append({
            "date": forecast_date.strftime("%Y-%m-%d"),
            "day_name": forecast_date.strftime("%A"),
            "high_f": entry["high_f"],
            "low_f": entry["low_f"],
            "wind_mph": wind_mph,
            "wind_lo": wind_lo,
            "wind_hi": wind_hi,
            "precip_type": precip_type,
            "daytime_desc": entry["daytime_desc"],
            "overnight_desc": entry["overnight_desc"],
            "category": "unknown",
            "precip_in": None,
        })

    return daily


def _check_day0_canary(daily: list, forecast: dict) -> bool:
    """
    Off-by-one canary. With dates anchored to the capture date, daily[0] is the
    capture day, so its high should match the headline "today's" high. If they
    diverge the day labels may be shifted — log a warning (never crash) and
    return False so callers (e.g. backfill) can decide to skip that day.
    Returns True when the canary passes or is indeterminate (missing values).
    """
    if not daily:
        return True
    day0_high = daily[0].get("high_f")
    today_high = forecast.get("today_high_f")
    if day0_high is None or today_high is None:
        return True  # not enough info to judge; don't flag
    if day0_high != today_high:
        print(
            f"  WARNING: day-0 canary — daily[0].high_f={day0_high} != "
            f"forecast.today_high_f={today_high} (possible day-label shift)"
        )
        return False
    return True


# ── rolled-page detection (late captures) ────────────────────────────────────
# GitHub starts the capture workflow hours late. Once Ray's page rolls over to
# "Tonight" (early afternoon), the strip opens with tonight's "Lo:" and the
# capture day has no daytime block left. The first "Hi:" on the strip is then
# TOMORROW's high, and the only wind/precip text for the capture day is the
# overnight half. Reading that page as a normal capture scores Ray on
# tomorrow's forecast (24 Ray days through 11/28/2026, all captured at 1 PM or
# later). A rolled capture is recorded as such, its strip high is NOT treated
# as today's high, and compare.py leaves the day unscored instead of grading
# the wrong forecast.

CAPTURE_STATUS_OK = "ok"
CAPTURE_STATUS_ROLLED = "rolled"


def _detect_rolled_page(forecast: dict, daily: list, text: str = "") -> list:
    """Return the reasons a parsed capture looks rolled to "Tonight" (empty
    list == a normal capture). Any one reason marks the page rolled:

    - the strip's first period is a low (tonight), not a high (today);
    - the capture day (daily[0]) carries no daytime description;
    - the headline reads "Tonight's forecast" rather than "Today's forecast".
    """
    reasons = []
    strip = (forecast or {}).get("raw_strip") or []
    if strip and str(strip[0][0]).lower() == "lo":
        reasons.append("strip starts with tonight's low")
    if daily:
        day0 = daily[0] or {}
        if not (day0.get("daytime_desc") or "").strip():
            reasons.append("no daytime description for the capture day")
    if text and re.search(r"Tonight'?s forecast", text, re.I) and not re.search(r"Today'?s forecast", text, re.I):
        reasons.append("headline is tonight's forecast")
    return reasons


def is_rolled_capture(capture: dict) -> bool:
    """True when a saved rays_boone.json capture was taken after the page rolled.

    Honors the explicit ``capture_status`` written by new captures, and
    re-detects from the stored strip/daily/raw_text for captures saved before
    the flag existed (read-only: used by the health check and the shadow
    scorer, never to rewrite history)."""
    if not isinstance(capture, dict):
        return False
    status = capture.get("capture_status")
    if status == CAPTURE_STATUS_ROLLED:
        return True
    if status == CAPTURE_STATUS_OK:
        return False
    return bool(_detect_rolled_page(capture.get("forecast") or {},
                                    capture.get("daily") or [],
                                    capture.get("raw_text") or ""))


def parse_capture_text(text: str, capture_date: str) -> dict:
    """Pure parse of the forecast-tab text into the capture fields.

    Returns ``forecast``, ``daily``, ``narrative``, ``capture_status`` and
    ``rolled_reasons``. On a rolled page the strip's first "Hi:" belongs to
    tomorrow, so ``forecast.today_high_f`` is set to None (the value is kept
    as ``forecast.first_strip_high_f`` for audit) and the narrative "High N"
    fallback is skipped. ``tonight_low_f`` stays: tonight's low is the
    capture day's low."""
    forecast = _parse_forecast_from_text(text)
    daily = _parse_daily_forecast(text, capture_date=capture_date)
    reasons = _detect_rolled_page(forecast, daily, text)
    if reasons:
        forecast["first_strip_high_f"] = forecast.get("today_high_f")
        forecast["today_high_f"] = None
        status = CAPTURE_STATUS_ROLLED
    else:
        status = CAPTURE_STATUS_OK
        _check_day0_canary(daily, forecast)
        if forecast["today_high_f"] is None:
            m = re.search(r"(?:Today'?s? forecast)[^.]*?High\s+([\d.]+)", text, re.I)
            if m:
                forecast["today_high_f"] = float(m.group(1))
    return {
        "forecast": forecast,
        "daily": daily,
        "narrative": _extract_narrative(text),
        "capture_status": status,
        "rolled_reasons": reasons,
    }


def _extract_narrative(text: str) -> str:
    """Extract the main forecast narrative text."""
    # Look for text between the forecast title and the daily strip
    m = re.search(r"Last Updated.*?by\s+\w+\s+\w+\s*\n(.+?)(?=\n(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\n)", text, re.S)
    if m:
        return m.group(1).strip()
    return ""

# ── entry point ───────────────────────────────────────────────────────────────

def main():
    print(f"🌤  Capturing Ray's Weather for {TODAY}…")
    data = asyncio.run(scrape())

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(data, indent=2))
    print(f"✅ Saved → {OUT_JSON}")

    if data.get("error"):
        print(f"⚠️  Completed with error: {data['error']}")
        sys.exit(1)

    c = data.get("current", {})
    f = data.get("forecast", {})
    print(f"   Current: {c.get('temp_f')}°F  (feels like {c.get('feels_like_f')}°F)")
    print(f"   Wind: {c.get('wind')}  Gust: {c.get('gust_mph')} mph")
    print(f"   Humidity: {c.get('humidity_pct')}%  Rainfall: {c.get('rainfall_in')}\"")
    print(f"   Forecast: Hi {f.get('today_high_f')}° / Lo {f.get('tonight_low_f')}°")
    if data.get("daily"):
        print(f"   Daily entries: {len(data['daily'])}")
        for d in data["daily"]:
            print(f"     {d['day_name']}: Hi {d['high_f']}° / Lo {d['low_f']}°")


if __name__ == "__main__":
    main()
