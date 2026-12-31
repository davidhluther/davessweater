import { describe, expect, it } from "vitest";
import { nightVerdict, windowStats, windowStatsAt, type FireworksHour } from "@/lib/fireworks";
import {
  NYE_VENUES, hourAtStart, nyePageMode, showWindowPrefixes, startLabel, windChillF,
} from "@/lib/nyeFireworks";

function hour(overrides: Partial<FireworksHour> & { time: string }): FireworksHour {
  return {
    cloud_low: 0, cloud_mid: 10, cloud_high: 10,
    precip_prob: 0, precip_in: 0, temp_f: 30, dewpoint_f: 15,
    wind_mph: 5, wind_dir_deg: 270, visibility_m: 24_000,
    ...overrides,
  };
}

const MIDNIGHT = "2027-01-01T00:00";
const night = (o: Partial<FireworksHour> = {}) => [
  hour({ time: "2026-12-31T22:00", cloud_low: 100 }),
  hour({ time: "2026-12-31T23:00", ...o }),
  hour({ time: "2027-01-01T00:00", ...o }),
  hour({ time: "2027-01-01T01:00", ...o }),
];

describe("showWindowPrefixes", () => {
  it("crosses midnight and the year", () => {
    expect(showWindowPrefixes(MIDNIGHT)).toEqual(["2026-12-31T23", "2027-01-01T00", "2027-01-01T01"]);
  });
  it("handles an evening show", () => {
    expect(showWindowPrefixes("2026-12-31T21:00")).toEqual(["2026-12-31T20", "2026-12-31T21", "2026-12-31T22"]);
  });
});

describe("windowStatsAt", () => {
  it("uses only the hours around the first shell", () => {
    const s = windowStatsAt(night({ cloud_low: 20 }), showWindowPrefixes(MIDNIGHT))!;
    expect(s.hoursUsed).toBe(3);
    expect(s.cloudLowAvg).toBe(20);
  });
  it("returns null when the window is missing", () => {
    expect(windowStatsAt([hour({ time: "2026-12-31T18:00" })], showWindowPrefixes(MIDNIGHT))).toBeNull();
  });
  it("leaves the July 8-11 PM window untouched", () => {
    // None of the New Year's window hours fall in 8, 9, or 10 PM except 10 PM.
    expect(windowStats(night())!.hoursUsed).toBe(1);
  });
});

describe("winter verdict wording", () => {
  it("names snow or rain instead of rain", () => {
    const s = windowStatsAt(night({ precip_prob: 80, precip_in: 0.1 }), showWindowPrefixes(MIDNIGHT));
    const o = nightVerdict(s, "Snow or rain");
    expect(o.verdict).toBe("obstructed");
    expect(o.reasons[0]).toMatch(/^Snow or rain is likely/);
  });
  it("keeps the July default", () => {
    const s = windowStatsAt(night({ precip_prob: 40 }), showWindowPrefixes(MIDNIGHT));
    expect(nightVerdict(s).reasons[0]).toMatch(/^Rain chance/);
  });
});

describe("windChillF", () => {
  it("matches the NWS chart", () => {
    expect(Math.round(windChillF(30, 10))).toBe(21);
    expect(Math.round(windChillF(0, 15))).toBe(-19);
  });
  it("returns air temperature in calm or mild air", () => {
    expect(windChillF(30, 2)).toBe(30);
    expect(windChillF(55, 20)).toBe(55);
  });
});

describe("page mode and venues", () => {
  it("flips on the build date", () => {
    expect(nyePageMode("2026-12-30")).toBe("preview");
    expect(nyePageMode("2026-12-31")).toBe("tonight");
    expect(nyePageMode("2027-01-01")).toBe("archive");
  });
  it("labels midnight and finds the start hour", () => {
    expect(startLabel(MIDNIGHT)).toBe("midnight");
    expect(startLabel("2026-12-31T21:30")).toBe("9:30 PM");
    expect(hourAtStart(night(), MIDNIGHT)?.time).toBe(MIDNIGHT);
    expect(hourAtStart(null, MIDNIGHT)).toBeNull();
  });
  it("carries a source and coordinates for every venue", () => {
    for (const v of NYE_VENUES) {
      expect(v.sources.length).toBeGreaterThan(0);
      expect(v.lat).toBeGreaterThan(36);
      expect(v.lon).toBeLessThan(-81);
    }
  });
});
