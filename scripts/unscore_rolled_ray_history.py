#!/usr/bin/env python3
"""One-time history fix (owner's yes, 11/30/2026, decision 24): leave Ray's Weather unscored on the
24 days through 11/28 whose capture ran after his page rolled to "Tonight", so the stored forecast
was tomorrow's. Same rule the 11/30 capture fix applies going forward (compare.py, capture_status
"rolled"). Dates come from the 11/30 capture audit: first strip temperature was the low and the
day had no daytime text. Marks each stored Ray capture, swaps the scored Ray entry in that day's
comparison for compare.py's unscored note, then rebuilds scores.json. Idempotent."""
import json
from pathlib import Path

import compare

DATA = Path(__file__).resolve().parent.parent / "data"
ROLLED = [
    "2026-03-05", "2026-06-01", "2026-06-02", "2026-06-03", "2026-06-15", "2026-06-16", "2026-06-22",
    "2026-08-27", "2026-08-28", "2026-10-05", "2026-10-12", "2026-11-02", "2026-11-09", "2026-11-16",
    "2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20", "2026-11-23", "2026-11-24", "2026-11-25",
    "2026-11-26", "2026-11-27", "2026-11-28",
]
NOTE = "Captured after the page rolled to tonight; today's forecast was gone, so not scored"


def main():
    changed = 0
    for d in ROLLED:
        cap = DATA / "predictions" / d / "rays_boone.json"
        rd = json.load(open(cap))
        if rd.get("capture_status") != "rolled":
            rd["capture_status"] = "rolled"
            rd["capture_status_note"] = "Marked 12/01/2026 from the 11/30 capture audit (late capture, page rolled)"
            json.dump(rd, open(cap, "w"), indent=2)
        comp_path = DATA / "comparisons" / f"{d}.json"
        comp = json.load(open(comp_path))
        ray = comp.get("sources", {}).get("raysweather", {})
        if "score" in ray:
            comp["sources"]["raysweather"] = {"note": NOTE, "capture_status": "rolled",
                                              "screenshot": f"predictions/{d}/rays_forecast.png",
                                              "unscored_on": "2026-12-01"}
            json.dump(comp, open(comp_path, "w"), indent=2)
            changed += 1
    compare._update_running_scores(None, None)
    print(f"unscored {changed} Ray days")


if __name__ == "__main__":
    main()
