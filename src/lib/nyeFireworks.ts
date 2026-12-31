// New Year's Eve fireworks facts and helpers for
// /reports/fireworks-new-years-eve-2026, the winter sibling of the Fourth of
// July report. The sky rubric is the SAME object the July page publishes
// (lib/fireworks RUBRIC); what changes is the show window (midnight, so it
// crosses the date line) and the fact that the cold is now part of the answer.
// Every venue claim was read off the organizer's own page on `verifiedOn`.
// The Python capture mirrors these ids and coordinates; keep
// scripts/capture_nye_fireworks_forecast.py in sync.
// Strings here feed JSON-LD rendered as text: avoid raw <, >, & (see JsonLd).
import type { FireworksHour, PageMode } from "@/lib/fireworks";
import type { VenueSource } from "@/lib/fireworksVenues";

export const NYE_SEASON = { year: 2026, night: "2026-12-31", newYear: "2027-01-01" } as const;
export const NYE_PATH = "/reports/fireworks-new-years-eve-2026";

/** Preview before the 31st, "tonight" on it, archive from New Year's Day on. */
export function nyePageMode(todayLocal: string): PageMode {
  if (todayLocal > NYE_SEASON.night) return "archive";
  if (todayLocal === NYE_SEASON.night) return "tonight";
  return "preview";
}

export interface NyeVenue {
  id: string;
  name: string;
  showName: string;
  town: string;
  /** The night the party is on; the shells themselves go up at `startLocal`. */
  date: string;
  /** Local wall-clock start, "2027-01-01T00:00". Set even when only a secondary source states it. */
  startLocal: string;
  /** True only when the organizer's own page states the clock time. */
  timeStatedByOrganizer: boolean;
  /** Verbatim start-time wording from the organizer; "" when they publish none. */
  officialWording: string;
  /** Who can actually stand there and watch. */
  access: "free" | "reservation-only";
  accessLabel: string;
  locationName: string;
  lat: number;
  lon: number;
  sources: VenueSource[];
  verifiedOn: string;
  weatherPolicy: string;
  logistics: string[];
  caveats: string[];
}

export const NYE_VENUES: NyeVenue[] = [
  {
    id: "sugar-mountain",
    name: "Sugar Mountain",
    showName: "Sugar Mountain Resort New Year's Eve Fireworks",
    town: "Sugar Mountain",
    date: NYE_SEASON.night,
    startLocal: "2027-01-01T00:00",
    timeStatedByOrganizer: true,
    officialWording: "The alpine torch light parade begins at 11:45 p.m. and the firework show at midnight. No fee is required.",
    access: "free",
    accessLabel: "Free to watch",
    locationName: "Sugar Mountain Resort base lodge, 1009 Sugar Mountain Dr",
    lat: 36.1302,
    lon: -81.8591,
    sources: [
      { name: "Sugar Mountain Resort (official)", url: "https://skisugar.com/new-years/" },
      { name: "ExploreBoone (Watauga County TDA)", url: "https://www.exploreboone.com/event/new-years-eve-at-sugar-mountain/25565/" },
    ],
    verifiedOn: "2026-12-31",
    weatherPolicy: "Not stated on the resort's page.",
    logistics: [
      "Skiers carry torches down the mountain at 11:45 PM; the fireworks follow at midnight. Watching either costs nothing.",
      "The base lodge bakery sells drinks, snacks, and sandwiches until 11:30 PM.",
      "The Village Ski Shuttle runs until 1 AM, per the resort.",
      "The indoor party (9 PM to 1 AM) needs a reservation and a fee, and the resort lists both rooms as sold out. The outdoor show does not care.",
    ],
    caveats: [
      "The county TDA's listing shows a 9:00 PM time. That is the indoor party; the resort's own page puts the fireworks at midnight.",
    ],
  },
  {
    id: "beech-mountain",
    name: "Beech Mountain",
    showName: "Beech Mountain Resort New Years Firework Celebration",
    town: "Beech Mountain",
    date: NYE_SEASON.night,
    startLocal: "2027-01-01T00:00",
    timeStatedByOrganizer: true,
    officialWording: "Join us at Beech Mountain Resort for New Year's Eve fireworks at midnight. Watch from the village by the firepits or just outside the lodge.",
    access: "free",
    accessLabel: "Free to watch, free parking",
    locationName: "Beech Mountain Resort village, 1007 Beech Mountain Pkwy",
    lat: 36.1961,
    lon: -81.8778,
    sources: [
      { name: "Beech Mountain Resort (official), fireworks", url: "https://www.beechmountainresort.com/event/new-years-firework-celebration/" },
      { name: "Beech Mountain Resort (official), family party", url: "https://www.beechmountainresort.com/event/family-new-years-eve-at-beech-mountain-resort/" },
    ],
    verifiedOn: "2026-12-31",
    weatherPolicy: "Not stated on the resort's event page.",
    logistics: [
      "The resort's words: \"Fireworks are free, and parking is also available at no cost.\"",
      "The viewing spots it names are the village firepits and the ground just outside the lodge.",
      "The free family party runs at the Lodge from 7 PM to midnight, with food trucks and a DJ in the village beforehand.",
      "Beech sits above 5,000 feet. Midnight on December 31 up there is past sweater weather and into every-layer-you-own weather.",
    ],
    caveats: [
      "The resort still has last year's fireworks page online at a nearly identical address. This report reads the one dated January 1, 2027.",
    ],
  },
  {
    id: "app-ski-mtn",
    name: "Appalachian Ski Mtn.",
    showName: "Appalachian Ski Mtn. New Year's Eve Celebration Fireworks",
    town: "Blowing Rock",
    date: NYE_SEASON.night,
    startLocal: "2027-01-01T00:00",
    timeStatedByOrganizer: false,
    officialWording: "",
    access: "reservation-only",
    accessLabel: "Reservation holders only",
    locationName: "Appalachian Ski Mtn., 940 Ski Mountain Rd",
    lat: 36.174,
    lon: -81.6619,
    sources: [
      { name: "Appalachian Ski Mtn. (official)", url: "https://appskimtn.com/news/new-years-eve-celebration" },
      { name: "Watauga Democrat roundup", url: "https://www.wataugademocrat.com/news/main_street/new-years-eve-in-the-high-country-brings-music-and-fireworks/article_fc7b450a-c6c1-4279-b19d-d8168e4e2bfe.html" },
      { name: "ExploreBoone (Watauga County TDA)", url: "https://www.exploreboone.com/event/new-years-eve-at-appalachian-ski-mountain/28613/" },
      { name: "High Country Host roundup", url: "https://highcountryhost.com/NC-High-Country-New-Years-Celebrations-2026" },
    ],
    verifiedOn: "2026-12-31",
    weatherPolicy: "Not stated.",
    logistics: [
      "This one is not a drive-up show. The resort, verbatim: \"parking for NYE is limited to guests who have made advanced skiing, snowboarding or ice skating reservations ONLY. No admission will be given this year to people who have not made reservations.\"",
      "The resort confirms fireworks, late-night skiing, and ice skating for the night. It names no outside viewing spot.",
      "The county TDA lists the slopes open until 11:30 PM and a torchlight parade at 11:45 PM. The Watauga Democrat puts the torchlight show and fireworks at 12 a.m., so be in place by 11:45.",
      "Questions about a reservation go to the resort at (828) 295-7828.",
    ],
    caveats: [
      "The resort's own page promises fireworks and gives no clock time. Midnight comes from the Watauga Democrat (\"about midnight\") and the High Country Host roundup (\"midnight fireworks\"), so we mark the time as reported.",
    ],
  },
];

/** Towns people search for that have no New Year's Eve fireworks we could find. */
export const NYE_NO_SHOW_TOWNS: { id: string; town: string; headline: string; note: string; sources: VenueSource[] }[] = [
  {
    id: "boone",
    town: "Boone",
    headline: "a ball drop, no fireworks",
    note:
      "Downtown Boone's midnight is the Horton Hotel's rooftop ball drop, which the county TDA says you can watch free from the Jones House lawn across King Street. No Boone listing we could find mentions fireworks. The nearest show is Appalachian Ski Mtn., which is reservation holders only this year, so the nearest one you can walk up to is Sugar Mountain or Beech Mountain.",
    sources: [
      { name: "ExploreBoone, Horton Hotel ball drop", url: "https://www.exploreboone.com/event/the-horton-hotel-nye-ball-drop/26667/" },
    ],
  },
  {
    id: "blowing-rock",
    town: "Blowing Rock",
    headline: "no town show",
    note:
      "The fireworks people mean when they say Blowing Rock on New Year's Eve are Appalachian Ski Mtn.'s, off US-321 between Boone and Blowing Rock. We found no separate town show.",
    sources: [],
  },
  {
    id: "elsewhere",
    town: "Banner Elk, West Jefferson, and the rest",
    headline: "parties, no fireworks listed",
    note:
      "Banner Elk, West Jefferson, Wilkesboro, and Sparta all list New Year's Eve dinners and parties, and none lists fireworks. Both regional roundups name only the three ski-resort shows. That describes where we looked; a private display that nobody listed would not show up here.",
    sources: [
      { name: "High Country Host roundup", url: "https://highcountryhost.com/NC-High-Country-New-Years-Celebrations-2026" },
    ],
  },
];

/** The verdict window: the hour before the first shell, its own hour, and the hour after. */
export function showWindowPrefixes(startLocal: string): string[] {
  const [d, t] = startLocal.split("T");
  const [y, m, day] = d.split("-").map(Number);
  const base = Date.UTC(y, m - 1, day, Number(t.slice(0, 2)));
  return [-1, 0, 1].map((off) => new Date(base + off * 3_600_000).toISOString().slice(0, 13));
}

/** The captured hour the show starts in, or null. */
export function hourAtStart(hours: FireworksHour[] | null, startLocal: string): FireworksHour | null {
  return hours?.find((h) => h.time.slice(0, 13) === startLocal.slice(0, 13)) ?? null;
}

/**
 * NWS wind chill (2001 formula), °F. Defined for temps at or below 50°F and
 * wind of 3 mph or more; outside that it returns the air temperature.
 */
export function windChillF(tempF: number, windMph: number): number {
  if (tempF > 50 || windMph < 3) return tempF;
  const v = Math.pow(windMph, 0.16);
  return 35.74 + 0.6215 * tempF - 35.75 * v + 0.4275 * tempF * v;
}

/** "12:00 AM" from a local "YYYY-MM-DDTHH:MM"; midnight reads as "midnight". */
export function startLabel(startLocal: string): string {
  const h = Number(startLocal.slice(11, 13));
  const mm = startLocal.slice(14, 16);
  if (h === 0 && mm === "00") return "midnight";
  return `${((h + 11) % 12) + 1}:${mm} ${h < 12 ? "AM" : "PM"}`;
}
