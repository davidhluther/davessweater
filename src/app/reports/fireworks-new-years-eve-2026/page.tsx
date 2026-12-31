// /reports/fireworks-new-years-eve-2026 — the winter sibling of the Fourth of
// July fireworks report. In July the unanswered question is "when is dusk";
// on New Year's Eve the time is midnight and the open questions are who can
// actually watch, whether the sky cooperates, and how cold the wait is. Same
// sky rubric (lib/fireworks RUBRIC), same browser-side sightline checker, with
// the verdict window moved to the hour either side of the first shell. Three
// states ship together: preview, "tonight" on December 31, archive from
// January 1. Set FIREWORKS_TODAY=YYYY-MM-DD at build time to preview a state.
// Venue facts and helpers live in lib/nyeFireworks.
import Link from "next/link";
import JsonLd from "@/components/JsonLd";
import OpenTargetDetails from "@/components/OpenTargetDetails";
import SectionBand from "@/components/SectionBand";
import SightlineChecker from "@/components/SightlineChecker";
import { getNyeFireworksForecast } from "@/lib/data";
import {
  RUBRIC, isStale, nightVerdict, windowStatsAt,
  type FireworksForecastFile, type FireworksHour, type NightOutlook, type PageMode, type Verdict,
} from "@/lib/fireworks";
import {
  NYE_NO_SHOW_TOWNS, NYE_PATH, NYE_SEASON, NYE_VENUES, hourAtStart, nyePageMode,
  showWindowPrefixes, startLabel, windChillF, type NyeVenue,
} from "@/lib/nyeFireworks";
import { breadcrumbs } from "@/lib/schema";
import { BURST_FINALE_M, BURST_TYPICAL_M, MARGIN_NOISE_M, ftFromM50 } from "@/lib/sightline";
import { NY_TZ, fmtTime, localDateString, solarPacket, zonedTimeToUtcMs } from "@/lib/solar";

const PAGE_URL = `https://davessweater.com${NYE_PATH}`;
const BOONE = { lat: 36.2168, lon: -81.6746 };
const YEAR = NYE_SEASON.year;
const PRECIP_WORD = "Snow or rain";

function today(): string {
  return process.env.FIREWORKS_TODAY ?? localDateString(NY_TZ);
}

function fmtNight(date: string): string {
  return new Intl.DateTimeFormat("en-US", { timeZone: NY_TZ, month: "long", day: "numeric" })
    .format(new Date(zonedTimeToUtcMs(date, 12, 0, NY_TZ)));
}

function fmtStamp(iso: string): string {
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return "unknown";
  return new Intl.DateTimeFormat("en-US", {
    timeZone: NY_TZ, month: "long", day: "numeric", hour: "numeric", minute: "2-digit",
  }).format(new Date(t));
}

export async function generateMetadata() {
  const description =
    `Three High Country fireworks shows ring in ${YEAR + 1}, all at midnight, all at ski resorts. Sugar Mountain ` +
    `and Beech Mountain are free to watch; Appalachian Ski Mtn. is reservation holders only. Sky forecast, ` +
    `midnight wind chill, and a sightline check from any address.`;
  return {
    title: `New Year's Eve ${YEAR} Fireworks in Boone & the High Country: Times, Sky Forecast, and Who Can Watch`,
    description,
    alternates: { canonical: NYE_PATH },
    openGraph: {
      title: `New Year's Eve ${YEAR} fireworks in Boone and the High Country: where, when, and how cold`,
      description, url: PAGE_URL, type: "website",
    },
  };
}

const VERDICT_STYLE: Record<Verdict, { label: string; cls: string }> = {
  clear: { label: "Clear Skies", cls: "text-green-700" },
  iffy: { label: "Iffy Skies", cls: "text-orange-600" },
  obstructed: { label: "Bad Skies", cls: "text-red-700" },
  unavailable: { label: "No Forecast", cls: "text-muted" },
};

function VerdictLabel({ verdict }: { verdict: Verdict }) {
  const v = VERDICT_STYLE[verdict];
  return <span className={`whitespace-nowrap text-sm font-bold ${v.cls}`}>{v.label}</span>;
}

interface VenueView {
  venue: NyeVenue;
  outlook: NightOutlook;
  /** The captured hour the show starts in; null when the feed is stale or missing. */
  atStart: FireworksHour | null;
  feelsLikeF: number | null;
}

function buildViews(forecast: FireworksForecastFile | null, stale: boolean): VenueView[] {
  return NYE_VENUES.map((venue) => {
    const hours = !forecast || stale ? null : forecast.venues[venue.id]?.nights[venue.date] ?? null;
    const outlook = nightVerdict(
      hours ? windowStatsAt(hours, showWindowPrefixes(venue.startLocal)) : null,
      PRECIP_WORD,
    );
    const atStart = hourAtStart(hours, venue.startLocal);
    const feelsLikeF = atStart && atStart.temp_f !== null && atStart.wind_mph !== null
      ? windChillF(atStart.temp_f, atStart.wind_mph)
      : null;
    return { venue, outlook, atStart, feelsLikeF };
  });
}

/** "midnight" for a stated time, "midnight (reported)" when only secondary sources give it. */
function timeLabel(v: NyeVenue): string {
  return v.timeStatedByOrganizer ? startLabel(v.startLocal) : `${startLabel(v.startLocal)} (reported)`;
}

interface Faq { id: string; q: string; a: string }

function buildFaqs(views: VenueView[], sunset: string | null): Faq[] {
  const temps = views
    .filter((v) => v.atStart?.temp_f != null)
    .map((v) => `${v.venue.name} ${Math.round(v.atStart!.temp_f as number)}°F (feels like ${Math.round(v.feelsLikeF ?? (v.atStart!.temp_f as number))}°F)`);
  return [
    {
      id: "faq-boone",
      q: "Does Boone have New Year's Eve fireworks?",
      a: "No. Downtown Boone's midnight is the Horton Hotel's rooftop ball drop, and no Boone listing mentions fireworks. The High Country's New Year's Eve fireworks are all at ski resorts: Sugar Mountain, Beech Mountain, and Appalachian Ski Mtn. The closest to Boone is Appalachian Ski Mtn., and this year it admits reservation holders only.",
    },
    {
      id: "faq-time",
      q: "What time are the New Year's Eve fireworks in the High Country?",
      a: "All three are set for midnight. Sugar Mountain Resort and Beech Mountain Resort both state midnight on their own pages; Sugar adds a torchlight parade down the slopes at 11:45 PM. Appalachian Ski Mtn. confirms fireworks without printing a time, and local coverage puts it at about midnight too. We found no early, kid-bedtime show anywhere in the three counties this year.",
    },
    {
      id: "faq-free",
      q: "Which New Year's Eve fireworks are free to watch?",
      a: "Sugar Mountain and Beech Mountain. Sugar's page says of its outdoor parade and fireworks, \"No fee is required.\" Beech's says \"Fireworks are free, and parking is also available at no cost.\" Appalachian Ski Mtn. is the exception, where parking and admission that night go only to guests with advance skiing, snowboarding, or ice skating reservations.",
    },
    {
      id: "faq-both",
      q: "Can I see more than one show?",
      a: "Attend more than one, no. All three are set for the same time. Sugar and Beech sit about five miles apart with Banner Elk in the valley between them, so a high, open spot between them has a chance at both; run your address through the checker on this page and it will tell you what the terrain allows.",
    },
    {
      id: "faq-cold",
      q: "How cold will it be at midnight?",
      a: temps.length
        ? `As of this morning's forecast, at midnight: ${temps.join("; ")}. "Feels like" is the National Weather Service wind chill. You will be standing still on snow while you wait, which feels colder than the number.`
        : "The per-show midnight temperature and wind chill appear on this page once the forecast is within range. Plan for below freezing at resort elevation, standing still on snow.",
    },
    {
      id: "faq-canceled",
      q: "Will the fireworks be canceled?",
      a: "None of the three resorts publishes a weather policy for the show. Low cloud, dense fog, or high wind on the ridge are what usually stop a mountain display, and the sky verdicts above watch for the first two. This page rebuilds each morning and cannot see a same-day afternoon call, so check the resort's own page, linked on each show, before you drive.",
    },
    {
      id: "faq-dusk",
      q: "What happened to the dusk math?",
      a: `It is on winter break. On December 31 the sun sets in Boone at ${sunset ?? "about 5:22 PM"}, so the sky has been dark for more than six hours by the first shell. In July the listings say "at dusk" and we compute what that means; in December the listings say "midnight," which is, for once, a time.`,
    },
  ];
}

function buildJsonLd(views: VenueView[], faqs: Faq[], todayStr: string) {
  const events = views.map(({ venue }) => ({
    "@context": "https://schema.org",
    "@type": "Event",
    name: venue.showName,
    // A clock time enters schema ONLY when the organizer states one; a
    // reported time stays in the prose. Eastern Standard Time in winter.
    startDate: venue.timeStatedByOrganizer ? `${venue.startLocal}:00-05:00` : venue.date,
    eventStatus: "https://schema.org/EventScheduled",
    eventAttendanceMode: "https://schema.org/OfflineEventAttendanceMode",
    isAccessibleForFree: venue.access === "free",
    location: {
      "@type": "Place",
      name: venue.locationName,
      address: { "@type": "PostalAddress", addressLocality: venue.town, addressRegion: "NC", addressCountry: "US" },
      geo: { "@type": "GeoCoordinates", latitude: venue.lat, longitude: venue.lon },
    },
    description: venue.officialWording
      ? `Official listing: "${venue.officialWording}" Sky forecast and wind chill at ${PAGE_URL}`
      : `Fireworks confirmed by the resort; start time reported as about midnight. Details at ${PAGE_URL}`,
    image: "https://davessweater.com/assets/fireworks-photo.webp",
    organizer: { "@type": "Organization", name: venue.sources[0].name, url: venue.sources[0].url },
  }));
  return [
    breadcrumbs([
      { name: "Home", path: "/" },
      { name: "Resources", path: "/resources" },
      { name: "Reports", path: "/resources/reports" },
      { name: `New Year's Eve ${YEAR} fireworks in Boone and the High Country`, path: NYE_PATH },
    ]),
    {
      "@context": "https://schema.org",
      "@type": "WebPage",
      name: `New Year's Eve ${YEAR} fireworks in Boone and the High Country: times, sky forecast, and who can watch`,
      url: PAGE_URL,
      dateModified: todayStr,
      description: "Verified show details, a fireworks-specific sky forecast, midnight wind chill, and terrain sightlines for the New Year's Eve fireworks at Sugar Mountain, Beech Mountain, and Appalachian Ski Mtn.",
      isPartOf: { "@type": "WebSite", name: "Dave's Sweater", url: "https://davessweater.com" },
    },
    ...events,
    {
      "@context": "https://schema.org",
      "@type": "FAQPage",
      mainEntity: faqs.map((f) => ({
        "@type": "Question",
        name: f.q,
        acceptedAnswer: { "@type": "Answer", text: f.a },
      })),
    },
  ];
}

const SOURCE_LINK = "text-teal underline underline-offset-2";

function Sources({ sources }: { sources: { name: string; url: string }[] }) {
  if (!sources.length) return null;
  return (
    <p className="mt-2 ds-caption">
      Source{sources.length > 1 ? "s" : ""}:{" "}
      {sources.map((s, i) => (
        <span key={s.url}>
          {i > 0 && " | "}
          <a href={s.url} target="_blank" rel="nofollow noopener noreferrer" className={SOURCE_LINK}>{s.name}</a>
        </span>
      ))}
    </p>
  );
}

export default async function Page() {
  const todayStr = today();
  const mode: PageMode = nyePageMode(todayStr);
  const forecast = await getNyeFireworksForecast();
  const stale = !forecast || isStale(forecast.fetched_at);
  const live = mode !== "archive";
  const showSky = live && !stale;
  const views = buildViews(forecast, stale);
  const nyePacket = solarPacket({ ...BOONE, date: NYE_SEASON.night, tz: NY_TZ });
  const newYearPacket = solarPacket({ ...BOONE, date: NYE_SEASON.newYear, tz: NY_TZ });
  const sunset = fmtTime(nyePacket.sunset, NY_TZ);
  const faqs = buildFaqs(showSky ? views : views.map((v) => ({ ...v, atStart: null, feelsLikeF: null })), sunset);
  // The moon is down at midnight when its last event on the 31st was a set and
  // it does not rise again until after the first shell.
  const midnightMs = zonedTimeToUtcMs(NYE_SEASON.newYear, 0, 0, NY_TZ);
  const moonDownAtMidnight =
    nyePacket.moonset !== null &&
    (nyePacket.moonrise === null || nyePacket.moonrise.getTime() < nyePacket.moonset.getTime()) &&
    newYearPacket.moonrise !== null && newYearPacket.moonrise.getTime() > midnightMs;
  const windBits = views
    .map(({ venue, outlook }) =>
      outlook.stats?.windAvgMph != null && outlook.stats.windCompass
        ? `${venue.name} ${Math.round(outlook.stats.windAvgMph)} mph ${outlook.stats.windCompass}`
        : null,
    )
    .filter((b): b is string => b !== null);

  return (
    <>
      <JsonLd data={buildJsonLd(views, faqs, todayStr)} />
      <OpenTargetDetails />

      {/* Branded header: the July page's band, with the same volley (.fw in
          globals.css) — masked quiet over the text column, still under reduced motion. */}
      <section className="relative isolate w-full overflow-hidden bg-teal-700 text-white">
        <div aria-hidden="true" className="fw pointer-events-none absolute inset-0 -z-10 overflow-hidden">
          <i className="fw-1 fw-white" />
          <i className="fw-2 fw-blue" />
          <i className="fw-3 fw-white" />
          <i className="fw-4 fw-red" />
          <i className="fw-5 fw-white" />
          <i className="fw-6 fw-blue" />
        </div>
        <div className="mx-auto w-full max-w-4xl px-4 py-10 sm:py-12">
          <p className="ds-kicker text-orange-300">
            {live ? "The High Country fireworks page | New Year's Eve edition" : "The High Country fireworks page"}
          </p>
          <h1 className="mt-1 ds-h1">{`New Year's Eve ${YEAR} fireworks in Boone & the High Country`}</h1>
          <p className="mt-2 max-w-2xl text-sm text-white/70">
            Three shows, all at ski resorts, all set for midnight. Two are free to watch and one is reservation
            holders only. Below are each show&apos;s sky forecast, the wind chill you will be standing in,
            and a sightline check from any address.
          </p>
          {mode === "tonight" && (
            <div className="mt-4 rounded-md bg-white/10 px-4 py-3 text-sm">
              <strong className="font-semibold">Tonight at midnight.</strong>{" "}
              {views.map((v, i) => (
                <span key={v.venue.id}>
                  {i > 0 && " | "}
                  <a href={`#${v.venue.id}`} className="text-orange-300 underline underline-offset-2">{v.venue.name}</a>{" "}
                  ({v.venue.access === "free" ? "free" : "reservations only"})
                </span>
              ))}
            </div>
          )}
          {mode === "archive" && (
            <div className="mt-4 rounded-md bg-white/10 px-4 py-3 text-sm text-white/80">
              The shows that rang in {YEAR + 1} are in the books. Show details get re-verified next
              December.
            </div>
          )}

          <p className="mt-5 flex flex-wrap gap-3">
            <a
              href="#forecast"
              className="inline-flex min-h-10 items-center rounded-lg bg-orange-600 px-4 text-sm font-bold text-white transition-colors hover:bg-[#9a3412]"
            >
              Fireworks forecast &darr;
            </a>
            <a
              href="#checker"
              className="inline-flex min-h-10 items-center rounded-lg border border-white/30 px-4 text-sm font-bold text-white transition-colors hover:bg-white/10"
            >
              Check my view &darr;
            </a>
            <a
              href="#shows"
              className="inline-flex min-h-10 items-center rounded-lg border border-white/30 px-4 text-sm font-bold text-white transition-colors hover:bg-white/10"
            >
              Event details &darr;
            </a>
          </p>
          <p className="mt-3 text-xs text-white/70">
            <a href="#cold" className="underline underline-offset-2 hover:text-white">Midnight wind chill</a>
            {" | "}
            <a href="#method" className="underline underline-offset-2 hover:text-white">Our methodology</a>
            {" | "}
            <a href="#faq" className="underline underline-offset-2 hover:text-white">Fireworks FAQs</a>
          </p>
        </div>
      </section>

      <SectionBand tone="surface" id="forecast" className="max-w-4xl">
        <h2 className="ds-h2">
          {live ? "New Year's Eve Fireworks Forecast for the High Country" : `The Shows That Rang in ${YEAR + 1}`}
        </h2>
        <p className="mt-1 max-w-2xl ds-body text-muted">
          A regular forecast answers whether it will snow. Mountain fireworks get lost to other things,
          like a cloud deck sitting at burst height or fog on the slope, so we call each show&apos;s sky
          from the hourly signals at its launch site for the hour either side of midnight.
        </p>
        {live && stale && (
          <div className="mt-4 rounded-md border border-border bg-background px-4 py-3 ds-body text-muted">
            The forecast feed is {forecast ? "stale" : "missing"} this morning, so we are showing nothing
            instead of yesterday&apos;s sky. The show details below are unaffected.
            {forecast && <> Last fetch: {fmtStamp(forecast.fetched_at)}.</>}
          </div>
        )}
        <div className="mt-4 grid gap-3 sm:grid-cols-3">
          {views.map(({ venue, outlook, atStart, feelsLikeF }) => (
            <div key={venue.id} className="rounded-lg border border-border bg-background p-4">
              <div className="flex flex-wrap items-baseline justify-between gap-x-2">
                <h3 className="ds-h4">{venue.name}</h3>
                {showSky && <VerdictLabel verdict={outlook.verdict} />}
              </div>
              <p className="mt-1 ds-body text-muted">
                <strong className="font-semibold text-foreground">{timeLabel(venue).replace(/^m/, "M")}</strong> | {venue.accessLabel}
              </p>
              {showSky && atStart?.temp_f != null && (
                <p className="mt-1.5 ds-body text-muted">
                  <strong className="font-semibold text-foreground">{Math.round(atStart.temp_f)}°F</strong> at
                  midnight, feels like {Math.round(feelsLikeF ?? atStart.temp_f)}°F.
                </p>
              )}
              {showSky && outlook.verdict !== "unavailable" && outlook.stats && (
                <p className="mt-1.5 ds-body text-muted">
                  {outlook.reasons.length > 0
                    ? outlook.reasons.join(" ")
                    : `Low cloud ${Math.round(outlook.stats.cloudLowAvg ?? 0)}%${
                        outlook.stats.precipProbAvg !== null
                          ? `, snow or rain chance ${Math.round(outlook.stats.precipProbAvg)}%`
                          : ""
                      }; no flags.`}
                </p>
              )}
              {showSky && outlook.verdict === "unavailable" && (
                <p className="mt-1.5 ds-body text-muted">No usable sky data for this site; we do not guess.</p>
              )}
              <p className="mt-1.5 text-xs">
                <a href={`#${venue.id}`} className={SOURCE_LINK}>Show details</a>
              </p>
            </div>
          ))}
        </div>
        {showSky && windBits.length > 0 && (
          <p className="mt-3 max-w-2xl ds-body text-muted">
            <strong className="text-foreground">Smoke check.</strong> Wind averaged over the hour either side of midnight runs{" "}
            {windBits.join(" | ")}. Smoke drifts downwind, so stand on the upwind side of whichever show you
            pick.
          </p>
        )}
        {showSky && forecast && (
          <p className="mt-2 ds-caption">
            Sky verdicts fetched {fmtStamp(forecast.fetched_at)} by the same pipeline that grades Ray. Exact
            thresholds live in <a href="#method" className="underline underline-offset-2">how we compute</a>.
          </p>
        )}
      </SectionBand>

      <SectionBand tone="dark" id="cold" className="max-w-4xl">
        <h2 className="ds-h2">How Cold Is Midnight on the Mountain?</h2>
        <p className="mb-3 mt-1 max-w-2xl text-sm text-white/70">
          The sun sets in Boone at {sunset ?? "5:22 PM"} on December 31, so darkness is settled long
          before midnight. The number that decides your night is the one you stand in.{" "}
          <strong className="text-orange-300">Feels Like</strong> is the National Weather Service wind
          chill at each launch site for the midnight hour.
        </p>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[36rem] text-sm">
            <thead>
              <tr className="border-b border-white/20 text-left text-white/70">
                <th className="py-2 pr-3">Show</th>
                <th className="py-2 pr-3 font-bold text-orange-300">Feels Like</th>
                <th className="py-2 pr-3">Air Temp</th>
                <th className="py-2 pr-3">Wind</th>
                <th className="py-2 pr-3">First Shell</th>
                <th className="py-2">Who Can Watch</th>
              </tr>
            </thead>
            <tbody>
              {views.map(({ venue, atStart, feelsLikeF }) => (
                <tr key={venue.id} className="border-b border-white/10">
                  <td className="py-2 pr-3 font-medium">
                    <a href={`#${venue.id}`} className="underline decoration-white/40 underline-offset-2 hover:decoration-white">
                      {venue.name}
                    </a>
                  </td>
                  <td className="py-2 pr-3 tabular-nums whitespace-nowrap font-semibold text-orange-300">
                    {showSky && feelsLikeF !== null ? `${Math.round(feelsLikeF)}°F` : "—"}
                  </td>
                  <td className="py-2 pr-3 tabular-nums whitespace-nowrap">
                    {showSky && atStart?.temp_f != null ? `${Math.round(atStart.temp_f)}°F` : "—"}
                  </td>
                  <td className="py-2 pr-3 tabular-nums whitespace-nowrap">
                    {showSky && atStart?.wind_mph != null ? `${Math.round(atStart.wind_mph)} mph` : "—"}
                  </td>
                  <td className="py-2 pr-3 whitespace-nowrap">
                    {timeLabel(venue).replace(/^m/, "M")}
                  </td>
                  <td className="py-2 whitespace-nowrap">{venue.access === "free" ? "Anyone, free" : "Reservations only"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-3 max-w-2xl text-sm text-white/70">
          A sweater alone does not cover this. Expect to stand still on snow for a while; Sugar&apos;s
          torchlight parade starts 15 minutes before the first shell. Dress for colder than the table says
          and bring something to stand on.
        </p>
        {moonDownAtMidnight && (
          <p className="mt-3 max-w-2xl text-sm text-white/70">
            <strong className="text-white">The moon, since you asked.</strong> The{" "}
            {newYearPacket.moon.name} does not rise until {fmtTime(newYearPacket.moonrise, NY_TZ)}, after
            the finales. Photographers get a
            moonless sky for the whole show.
          </p>
        )}
      </SectionBand>

      <SectionBand tone="light" id="checker" className="max-w-4xl">
        <h2 className="ds-h2">Can You See Them From Where You Are?</h2>
        <p className="mb-3 mt-1 max-w-2xl ds-body text-muted">
          Share your location or type an address. Your browser computes the terrain between you and all
          three launch sites, pairs it with the night&apos;s sky forecast, and makes the call. That matters
          most for a rental on Sugar or Beech, where a deck with the right angle beats a cold parking lot,
          and for anyone hoping to catch Appalachian Ski Mtn.&apos;s show without a reservation.
        </p>
        <SightlineChecker
          venues={NYE_VENUES.map(({ id, name, lat, lon }) => ({ id, name, lat, lon }))}
          sky={views.map(({ venue, outlook }) => ({
            id: venue.id, name: venue.name, verdict: showSky ? outlook.verdict : "unavailable",
          }))}
          spots={[]}
        />
      </SectionBand>

      <SectionBand tone="surface" id="shows" className="max-w-4xl">
        <h2 className="ds-h2">High Country New Year&apos;s Eve Firework Show Details</h2>
        <p className="mt-1 max-w-2xl ds-body text-muted">
          Details below come from each resort&apos;s own page, read on {fmtNight("2026-12-31")}, with the
          source linked. Where the resort is silent and we lean on local coverage, the entry says so.
        </p>
        <div className="mt-4 space-y-4">
          {views.map(({ venue }) => (
            <details key={venue.id} id={venue.id} open className="group scroll-mt-20 rounded-lg border border-border bg-background">
              <summary className="cursor-pointer list-none p-4 [&::-webkit-details-marker]:hidden">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <h3 className="ds-h4">
                    {venue.showName} <span className="font-normal text-muted">| {timeLabel(venue)}</span>
                  </h3>
                  <span className="flex items-baseline gap-3">
                    <span className="text-xs font-semibold text-green-700">verified {fmtNight(venue.verifiedOn)}</span>
                    <span className="text-xs font-medium text-teal">
                      <span className="group-open:hidden">More ▾</span>
                      <span className="hidden group-open:inline">Less ▴</span>
                    </span>
                  </span>
                </div>
                <p className="mt-1.5 ds-body text-muted">
                  <strong className="text-foreground">{venue.locationName}, {venue.town}.</strong>{" "}
                  {venue.officialWording
                    ? <>The resort says, &ldquo;{venue.officialWording}&rdquo;</>
                    : <>The resort confirms fireworks and publishes no start time; local coverage says about midnight.</>}
                </p>
                <p className={`mt-1.5 text-sm font-semibold ${venue.access === "free" ? "text-green-700" : "text-orange-600"}`}>
                  {venue.accessLabel}
                </p>
              </summary>
              <div className="px-4 pb-4">
                <ul className="space-y-1 ds-body text-muted">
                  {venue.logistics.map((l) => <li key={l}>· {l}</li>)}
                </ul>
                <p className="mt-2 ds-body text-muted">
                  <strong className="text-foreground">Weather policy.</strong> {venue.weatherPolicy}
                </p>
                {venue.caveats.map((c) => (
                  <p key={c} className="mt-2 text-sm text-orange-600">{c}</p>
                ))}
                <Sources sources={venue.sources} />
              </div>
            </details>
          ))}
          {NYE_NO_SHOW_TOWNS.map((t) => (
            <div key={t.id} id={t.id} className="scroll-mt-20 rounded-lg border border-dashed border-border bg-background p-4">
              <h3 className="ds-h4">{t.town} <span className="font-normal text-muted">| {t.headline}</span></h3>
              <p className="mt-1.5 ds-body text-muted">{t.note}</p>
              <Sources sources={t.sources} />
            </div>
          ))}
        </div>
      </SectionBand>

      <SectionBand tone="light" id="faq">
        <h2 className="ds-h2">Questions People Search</h2>
        <div className="mt-3 max-w-2xl space-y-5">
          {faqs.map((f) => (
            <div key={f.id} id={f.id}>
              <h3 className="ds-h4">{f.q}</h3>
              <p className="mt-1 ds-body text-muted">{f.a}</p>
            </div>
          ))}
        </div>
      </SectionBand>

      <SectionBand tone="surface" id="method">
        <h2 className="ds-h2">How the Math Works</h2>
        <p className="mt-1 max-w-2xl ds-body text-muted">
          This is the winter edition of the{" "}
          <Link href="/reports/fireworks-fourth-july-2026" className={SOURCE_LINK}>
            Fourth of July fireworks report
          </Link>
          , and it runs the same rubric. The only change is the window. July judges 8 to 11 PM; here each
          show is judged on the three hours around its first shell, which for a midnight show means 11 PM,
          midnight, and 1 AM.
        </p>
        <div className="mt-4 max-w-2xl rounded-md border border-border bg-background px-4 py-3">
          <h3 className="ds-h4">How We Call the Sky (the Thresholds)</h3>
          <ul className="mt-2 space-y-1 ds-body text-muted">
            <li>
              <strong className="text-foreground">Bad skies</strong> when, averaged over the window, low
              cloud exceeds {RUBRIC.obstructed.cloudLowAvgPct}%, or visibility drops under{" "}
              {RUBRIC.obstructed.visibilityMinMi} miles (fog), or snow or rain is both likely
              (≥{RUBRIC.obstructed.precipProbAvgPct}%) and material (≥{RUBRIC.obstructed.precipTotalIn}″
              liquid).
            </li>
            <li>
              <strong className="text-foreground">Iffy skies</strong> when low cloud exceeds{" "}
              {RUBRIC.iffy.cloudLowAvgPct}%, mid-level cloud exceeds {RUBRIC.iffy.cloudMidAvgPct}%, the
              chance of snow or rain is ≥{RUBRIC.iffy.precipProbAvgPct}%, the temp and dew point pinch
              under {RUBRIC.iffy.spreadMinF}°F (the fog setup), or visibility dips under{" "}
              {RUBRIC.iffy.visibilityMinMi} miles.
            </li>
            <li><strong className="text-foreground">Clear skies</strong> otherwise.</li>
            <li>
              With no data, or data older than {RUBRIC.staleAfterHours} hours, we say so and show nothing.
              A stale forecast is not a forecast.
            </li>
          </ul>
        </div>
        <p className="mt-3 max-w-2xl ds-body text-muted">
          The sky verdicts pull Open-Meteo&apos;s hourly model for each launch site every morning from
          December 26 through the 31st. &ldquo;Feels like&rdquo; is the National Weather Service wind chill
          formula applied to the midnight hour&apos;s air temperature and 10-meter wind; under 3 mph of
          wind it equals the air temperature. The thresholds sit here in full because{" "}
          <Link href="/methodology" className={SOURCE_LINK}>receipts are a habit here</Link>.
        </p>
        <p className="mt-3 max-w-2xl ds-body text-muted">
          The sightline check uses USGS bare-earth elevation (about 33 ft resolution) from the open AWS
          terrain tiles, earth curvature with a standard refraction allowance, eye height about 6 ft above
          the local high ground, and a published ±{ftFromM50(MARGIN_NOISE_M)} ft noise band. Typical shells
          burst around {ftFromM50(BURST_TYPICAL_M)} ft up and finales near {ftFromM50(BURST_FINALE_M)} ft.{" "}
          Launch coordinates are each resort&apos;s base area, since none of the three publishes its exact
          launch point, so treat a close call as a maybe. The model cannot see trees or buildings.
        </p>
        <p className="mt-3 max-w-2xl ds-body text-muted">
          Show details were read off each resort&apos;s own page on {fmtNight("2026-12-31")}. One resort
          still has last year&apos;s fireworks page online at a nearly identical address, which is why this
          page checks years.
        </p>
      </SectionBand>
    </>
  );
}
