"""The New Year's Eve fireworks capture: season gate, midnight-crossing hours, and venue sync."""
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import capture_nye_fireworks_forecast as cap  # noqa: E402


def test_season_gate():
    assert cap.in_season(date(2026, 12, 26))
    assert cap.in_season(date(2026, 12, 31))
    assert not cap.in_season(date(2026, 12, 25))
    assert not cap.in_season(date(2027, 1, 1))
    assert not cap.in_season(date(2026, 7, 4))


def test_hours_cross_midnight():
    times = [f"2026-12-31T{h:02d}:00" for h in range(24)] + [f"2027-01-01T{h:02d}:00" for h in range(24)]
    payload = {"hourly": {"time": times, "temperature_2m": list(range(48))}}
    hours = cap.nye_hours(payload, date(2026, 12, 31))
    assert [h["time"] for h in hours] == (
        [f"2026-12-31T{h:02d}:00" for h in range(17, 24)] + ["2027-01-01T00:00", "2027-01-01T01:00"]
    )
    assert hours[-2]["temp_f"] == 24  # index of 2027-01-01T00:00
    assert hours[0]["cloud_low"] is None  # absent field stays None, never a guess


def test_venues_match_the_site():
    ts = (ROOT / "src" / "lib" / "nyeFireworks.ts").read_text()
    found = {
        m.group(1): (float(m.group(2)), float(m.group(3)))
        for m in re.finditer(r'id: "([a-z-]+)",\n    name:.*?lat: ([\d.]+),\n\s+lon: (-[\d.]+)', ts, re.S)
    }
    assert found == {k: (lat, lon) for k, (lat, lon) in cap.VENUES.items()}
