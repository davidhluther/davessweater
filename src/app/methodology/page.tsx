import Link from "next/link";
import SectionBand from "@/components/SectionBand";
import JsonLd from "@/components/JsonLd";
import CoverageMatrix from "@/components/CoverageMatrix";
import { getScores } from "@/lib/data";
import { getLeadtimeScores, warmBiasRange } from "@/lib/leadtime";
import { getRoadsForecast } from "@/lib/roads";
import { MIN_SCORED_DAYS } from "@/lib/gating";

export const metadata = {
  title: "How we score weather forecast accuracy",
  description:
    "How Dave's Sweater grades every Boone forecast against what actually happened: the 100-point model, how unpublished fields are handled, and where the actual weather comes from.",
  alternates: { canonical: "/methodology" },
  openGraph: {
    title: "How Dave's Sweater scores forecast accuracy",
    description:
      "The 100-point model, how we handle fields a forecaster leaves blank, and where the actual weather comes from.",
    url: "https://davessweater.com/methodology",
    type: "article",
  },
};

const jsonLd = [
  {
    "@context": "https://schema.org",
    "@type": "TechArticle",
    "headline": "How Dave's Sweater scores weather forecast accuracy",
    "description":
      "The 100-point model, the NWS qualitative-wind mapping, and where the actual weather comes from.",
    "about": "Weather forecast accuracy scoring methodology",
    // Real dates from the changelog: page shipped with R4 (2026-06-26); last
    // substantive change was crediting Ray's per-town sky icon as his
    // precipitation call on the town boards (2026-07-27); the recalibration
    // (2026-07-26) added the 1°F temp window + merged 20-pt precip field. Bump
    // dateModified when the scoring model or a documented grading rule changes.
    "datePublished": "2026-06-26",
    "dateModified": "2026-07-27",
    "isAccessibleForFree": true,
    "author": { "@type": "Organization", "name": "Dave's Sweater" },
    "publisher": { "@type": "Organization", "name": "Dave's Sweater", "url": "https://davessweater.com" },
    "mainEntityOfPage": "https://davessweater.com/methodology",
    "url": "https://davessweater.com/methodology",
  },
  {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    "itemListElement": [
      { "@type": "ListItem", "position": 1, "name": "Home", "item": "https://davessweater.com" },
      { "@type": "ListItem", "position": 2, "name": "Methodology", "item": "https://davessweater.com/methodology" },
    ],
  },
];

export default async function Page() {
  const [scores, leadtime, roads] = await Promise.all([
    getScores(),
    getLeadtimeScores(),
    getRoadsForecast(),
  ]);
  // Road rubric numbers rendered from the committed forecast so the page shows
  // the exact thresholds the pipeline ran (never hand-copied). Fallback to the
  // defaults in scripts/roads.py if the artifact is missing.
  const rr = roads?.rubric ?? {};
  const num = (k: string, d: number) => (typeof rr[k] === "number" ? rr[k] : d);
  const hazardSnow = num("hazard_snow_in", 2.0);
  const refreezeLow = num("refreeze_low_f", 30);
  const slushySnow = num("slushy_snow_in", 0.1);
  const wetRain = num("wet_rain_in", 0.1);
  // Ray's warm-bias disclosure, computed at build from the lead-time artifact
  // (never hardcoded — the daily run moves it). Null (sentence omitted) when
  // the data is absent or no longer warm at every horizon.
  const rayBias = warmBiasRange(leadtime, "raysweather");
  return (
    <>
      <JsonLd data={jsonLd} />
      <SectionBand tone="surface">
        <h1 className="ds-h1">How we score it</h1>
        <p className="mt-2 max-w-2xl ds-body text-muted">
          Every score on this site is tracked data, not opinion. One rubric runs against every forecaster, every
          day. Here is what it measures, and where the actual weather comes from.
        </p>
      </SectionBand>

      <SectionBand tone="light">
        <h2 className="ds-h2">The 100-point model</h2>
        <p className="mb-3 mt-1 ds-body text-muted">
          Each day we compare a forecast to the actual recorded conditions across four fields. Closer to the
          truth earns more points, out of 100:
        </p>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[34rem] text-sm">
            <thead>
              <tr className="border-b border-border text-left text-muted">
                <th className="py-2 pr-3">Field</th>
                <th className="py-2 pr-3">Max</th>
                <th className="py-2">Full credit when&hellip;</th>
              </tr>
            </thead>
            <tbody className="align-top">
              <tr className="border-b border-border/60">
                <td className="py-2 pr-3 font-medium">High temp</td>
                <td className="py-2 pr-3 tabular-nums">30</td>
                <td className="py-2">Within 1&deg;F of actual, then &minus;3 pts per &deg;F beyond.</td>
              </tr>
              <tr className="border-b border-border/60">
                <td className="py-2 pr-3 font-medium">Low temp</td>
                <td className="py-2 pr-3 tabular-nums">30</td>
                <td className="py-2">Within 1&deg;F of actual, then &minus;3 pts per &deg;F beyond.</td>
              </tr>
              <tr className="border-b border-border/60">
                <td className="py-2 pr-3 font-medium">Wind</td>
                <td className="py-2 pr-3 tabular-nums">20</td>
                <td className="py-2">
                  Within 3 mph of actual, then &minus;2 pts per mph beyond. A forecast given as a{" "}
                  <em>range</em>{" "}is scored at its midpoint, then taxed by half the range width for vagueness. A
                  5&ndash;15 mph range scores lower than a precise 10 mph for the same midpoint. A single number
                  has zero width and pays no tax.
                </td>
              </tr>
              <tr>
                <td className="py-2 pr-3 font-medium">Precip</td>
                <td className="py-2 pr-3 tabular-nums">20</td>
                <td className="py-2">
                  One field for what fell and how much. Type and amount are graded together so the same
                  wet-or-dry fact is never scored twice. On a <em>dry</em> day the whole 20 measures the predicted
                  amount against zero. Predict no precip and none falls, full marks. On a <em>wet</em>{" "}day it
                  splits into 10 for identifying the form (rain, snow, or mixed) and 10 for the amount. Rain earns
                  full credit within 0.1&Prime;, then &minus;2 pts per extra 0.1&Prime;; snow within 1&Prime; or 20% of
                  the actual, whichever is larger, because snow totals are noisier. Naming the wrong form, say
                  rain when it snowed, caps the amount half at 5. A miss inside the trace band still earns 6 of
                  the 10 identification points. When the only disagreement between &ldquo;none&rdquo; and
                  &ldquo;precip&rdquo; is an amount small enough to count as zero (rain of 0.1&Prime; or less, snow
                  of 1&Prime; or less), the call was nearly right, and no forecast is graded fully wrong on the
                  form while fully right on the total.
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </SectionBand>

      <SectionBand tone="surface">
        <h2 className="ds-h2">Saying &ldquo;no rain&rdquo; is a forecast too</h2>
        <p className="mt-1 max-w-2xl ds-body text-muted">
          Every forecast is scored out of a fixed 100. The one wrinkle is the rain total. A forecast of no rain
          is a zero-inch prediction, so on a dry day it earns those points like any other right call. A forecast
          of rain with no stated total leaves the amount blank and earns nothing for it. The trace-band
          partial credit above follows the same logic in reverse, and it also demands the number. A source
          that predicted rain but never said how much cannot claim its miss was only a trace.
        </p>
        <p className="mt-3 max-w-2xl ds-body text-muted">
          That matters for{" "}
          <Link href="/right-wrong-ray" className="text-teal underline underline-offset-2">Ray&apos;s Weather</Link>,
          who never publishes a numeric rain total. He earns the amount points on the days he forecasts dry, and
          forfeits them on the days he forecasts rain. Staying quiet on the hard number cannot beat answering it.
          A blank is never worth more than a real forecast.
        </p>
        <p className="mt-3 max-w-2xl ds-body text-muted">
          One result runs backward, and we would rather say so. On a trace day, when precip fell but stayed
          inside the band we count as zero, a correct rain call with no total earns 10 of the 20 precip points,
          while a dry call earns 16. Ray&apos;s made that call on 51 of his 267 scored days through November 28,
          2026, which costs him about one point on his season average. The only fix would pay for a blank
          total, so the rule stays.
        </p>
      </SectionBand>

      <SectionBand tone="light">
        <h2 className="ds-h2">When the forecast is in words</h2>
        <p className="mt-1 max-w-2xl ds-body text-muted">
          Ray&apos;s often describes wind in words instead of numbers. We map those to the National Weather
          Service scale, then score the result as a range like any other:
        </p>
        <ul className="mt-2 grid max-w-md grid-cols-2 gap-x-6 gap-y-1 ds-body text-muted">
          <li><strong className="text-foreground">Calm</strong> is 0&ndash;1 mph</li>
          <li><strong className="text-foreground">Light</strong> is 1&ndash;7 mph</li>
          <li><strong className="text-foreground">Breezy</strong> is 12&ndash;20 mph</li>
          <li><strong className="text-foreground">Windy or gusty</strong> is 18&ndash;30 mph</li>
        </ul>
        <p className="mt-2 max-w-2xl ds-body text-muted">
          A word only counts as a wind descriptor when it sits next to the word &ldquo;wind,&rdquo; so a phrase
          like &ldquo;light rain&rdquo; is not read as light wind. We also strip any &ldquo;gusting to N&rdquo;
          clause, so only sustained wind is scored.
        </p>
      </SectionBand>

      <SectionBand tone="light">
        <h2 className="ds-h2">Reading the overnight low</h2>
        <p className="mt-1 max-w-2xl ds-body text-muted">
          Most services hand us a finished daily low that already covers the whole day, including the pre-dawn
          hours. Two of them, Met.no and OpenWeather, don&apos;t. We rebuild their daily low ourselves from an
          hour-by-hour feed, and by the time we capture at midday that feed no longer reaches back to the
          overnight low.
        </p>
        <p className="mt-3 max-w-2xl ds-body text-muted">
          So for those two we read the low from the forecast they published the morning before, when the full day
          was still ahead. That is a longer lead time than the same-day number every other source gets, so if
          anything it is a slightly harder test. Sources that give us a full-day low directly are scored on it
          as is.
        </p>
      </SectionBand>

      <SectionBand tone="surface">
        <h2 className="ds-h2">Grades</h2>
        <p className="mt-1 ds-body text-muted">The day&apos;s score becomes a verdict:</p>
        <ul className="mt-2 space-y-1 ds-body text-muted">
          <li><strong className="text-foreground">90&ndash;100</strong>: Right (5 rays)</li>
          <li><strong className="text-foreground">75&ndash;89</strong>: Right (4 rays)</li>
          <li><strong className="text-foreground">60&ndash;74</strong>: Meh (3 rays)</li>
          <li><strong className="text-foreground">under 60</strong>: Wrong (1&ndash;2 rays)</li>
        </ul>
      </SectionBand>

      <SectionBand tone="light">
        <h2 className="ds-h2">How the Dave&apos;s Sweater Index is built</h2>
        <p className="mt-1 max-w-2xl ds-body text-muted">
          The Dave&apos;s Sweater Index (DSI) is our own forecast, a consensus of the independent
          automated forecasters we track. It is not a black box, and it is graded by the same 100-point rubric
          as every source it draws on. Here is exactly how each day&apos;s number is made:
        </p>
        <ul className="mt-2 max-w-2xl space-y-1 ds-body text-muted">
          <li>
            <strong className="text-foreground">Members.</strong>{" "}Every free, automated forecaster with a
            forecast that day. Ray&apos;s Weather is excluded (it&apos;s the forecast we grade against), as is
            the Apple slot when it&apos;s the Open-Meteo fallback (it would double-count Open-Meteo). The index
            forms only when at least two members report.
          </li>
          <li>
            <strong className="text-foreground">High, low, wind, amount.</strong>{" "}A straight average of the
            members. No source is weighted above another. The point of a consensus is that independent
            errors cancel.
          </li>
          <li>
            <strong className="text-foreground">Precip type, the one rule.</strong>{" "}A plain majority
            vote is the wrong tool here. Rain days are the minority, and the costly miss is calling a wet day
            &ldquo;dry.&rdquo; So a dry majority does not get to veto a credible minority. If at least a quarter
            of the members (and never fewer than two) forecast precipitation, the index forecasts precipitation;
            rain versus snow follows the majority among those callers, and a genuine rain/snow split reads
            &ldquo;wintry mix.&rdquo;
          </li>
        </ul>
        <p className="mt-2 max-w-2xl ds-body text-muted">
          That precip rule is the only place the index does anything other than average, and it uses no
          weighting and no memory of past performance. It&apos;s a fixed rule you can apply by hand to
          any day&apos;s forecasts. We adopted it because, measured across the record, it recovers the points a
          majority vote was throwing away on marginal-precipitation days. When we change how the index is built,
          it&apos;s to make it more accurate against what the sky actually did, and the change shows up
          here first.
        </p>
      </SectionBand>

      <SectionBand tone="light">
        <h2 className="ds-h2">What counts as &ldquo;actual&rdquo;</h2>
        <p className="mt-1 max-w-2xl ds-body text-muted">
          The conditions we grade against come from the{" "}
          <a href="https://open-meteo.com/en/docs/historical-weather-api" className="text-teal underline underline-offset-2"
             target="_blank" rel="noopener noreferrer">Open-Meteo historical archive</a>, a reanalysis of observed
          weather for Boone. We say this plainly because it cuts both ways. One forecaster we track, Open-Meteo,
          is graded partly against its own provider&apos;s archive. The same numbers apply to every source, and
          the free-versus-Ray&apos;s comparison that carries the thesis does not lean on that one source. To close
          the gap for good, we are standing up an independent weather station in Boone. Once it is live, its
          readings become the actual.
        </p>
      </SectionBand>

      <SectionBand id="locations" tone="light">
        <h2 className="ds-h2">Every town, its own numbers</h2>
        <p className="mt-1 max-w-2xl ds-body text-muted">
          Boone is the flagship, but we grade a{" "}
          <Link href="/weather" className="text-teal underline underline-offset-2">forecast for each town</Link>{" "}
          we track, and every one stands on its own. The same 100-point rubric runs unchanged from town to
          town, with no per-town tuning, but each town&apos;s forecasts are graded against that
          town&apos;s own actuals: the Open-Meteo historical archive read at that town&apos;s own coordinates,
          not Boone&apos;s. A forecast for a 5,400-foot ridge is scored against what happened on that ridge.
        </p>
        <p className="mt-3 max-w-2xl ds-body text-muted">
          We never blend towns into one average. A combined score would mix places of very different forecast
          difficulty, and the whole point is that each place is real. A new town launches provisional and stays
          that way until it crosses {MIN_SCORED_DAYS} scored days, the same gate every forecast source
          on the site clears before its record is called established, and then it ranks like the rest. The
          future Boone weather station upgrades Boone&apos;s actuals only; every other town keeps the archive as
          its ground truth.
        </p>
        <p className="mt-3 max-w-2xl ds-body text-muted">
          Ray&apos;s Weather gives each town its own high, low and sky icon, so his town boards are graded on
          all three. We read the icon as his precipitation call. A dry icon counts as a no-rain forecast
          (and earns the amount points on days it stays dry), a rain or thunderstorm icon as rain. The
          mapping is a fixed, source-blind lookup from his icon families (dry, rain, lightning, snow); an
          icon we don&apos;t recognize is forfeited, never guessed. His wind, by contrast, is a single regional
          sentence repeated verbatim on every town page, so we don&apos;t grade town wind against it. An honest
          forfeit beats a stamped number. Numeric precip amount he still never publishes, so on wet days he
          earns the form call and forfeits the amount, exactly as on the Boone board.
        </p>
      </SectionBand>

      <SectionBand tone="surface">
        <h2 className="ds-h2">Grading forecasts by lead time</h2>
        <p className="mt-1 max-w-2xl ds-body text-muted">
          The daily scoreboard grades each morning&apos;s same-day forecast. We also grade every forecast at
          longer range: for a given day, the forecast each source published one to five days earlier, scored
          with the same 100-point model. Nothing about the rubric changes with distance, only the difficulty.
          Lead 0 is the same-day forecast; lead 3 is what a source said three days out.
        </p>
        {/* data-dependent claim — re-verify against leadtime_scores when editing
            ("a single scored day" = raysweather lead-5 n; the n>=10 floor test
            fails loudly if it ever accumulates past the floor) */}
        <p className="mt-3 max-w-2xl ds-body text-muted">
          We stop at five days, the longest horizon we can score consistently across sources. Ray&apos;s rows reliably
          reach about four to five days out, but his five-day sample is a single scored day so far, so the
          charts floor it out: a lead is not charted until it holds at least 10 scored days.
          {rayBias && (
            <>
              {" "}One pattern already holds at every horizon we track: Ray&apos;s highs have averaged
              +{rayBias.min.toFixed(1)} to +{rayBias.max.toFixed(1)}&deg;F warm.
            </>
          )}
        </p>
        {/* data-dependent claim — re-verify against leadtime_scores when editing */}
        <p className="mt-3 max-w-2xl ds-body text-muted">
          Two honesty notes. The comparison is at matched elevation. His Boone station sits at 3,240 feet, our
          grading point at 3,242. And on the high temperature alone, Open-Meteo beats Ray&apos;s at every
          horizon, but by days 3 and 4 that gap narrows to a few tenths of a degree. The score gap is the
          meaningful one. It prices the fields Ray&apos;s extended days leave unanswered.
        </p>
        <p className="mt-3 max-w-2xl ds-body text-muted">
          The actuals behind every lead are the same Open-Meteo archive described above, and the caveat there
          applies to lead-time scoring too.
        </p>
      </SectionBand>

      <SectionBand id="roads" tone="surface">
        <h2 className="ds-h2">Grading the road-condition forecast</h2>
        <p className="mt-1 max-w-2xl ds-body text-muted">
          The{" "}
          <Link href="/roads" className="text-teal underline underline-offset-2">road-condition forecast</Link>{" "}
          uses no new data. It reads the snow, ice, and temperature we already forecast and sorts each day onto
          one of five ordered surface levels, best to worst: Clear, Wet, Slushy, Icy, Hazardous. The exact
          thresholds, the same numbers the code runs:
        </p>
        <ul className="mt-2 max-w-2xl space-y-1 ds-body text-muted">
          <li>
            <strong className="text-foreground">Hazardous.</strong> {hazardSnow}&Prime; or more of
            forecast snow, or freezing rain (rain falling into sub-freezing air).
          </li>
          <li>
            <strong className="text-foreground">Icy.</strong>{" "}Any snow or rain with an overnight low at or
            below {refreezeLow}&deg;F, when a wet surface can refreeze into black ice.
          </li>
          <li>
            <strong className="text-foreground">Slushy.</strong> {slushySnow}&Prime; or more of snow above
            that refreeze line.
          </li>
          <li>
            <strong className="text-foreground">Wet.</strong> {wetRain}&Prime; or more of rain with no
            freeze expected.
          </li>
          <li>
            <strong className="text-foreground">Clear.</strong>{" "}Dry, or only a trace.
          </li>
        </ul>
        <p className="mt-3 max-w-2xl ds-body text-muted">
          Scoring is ordinal, because the levels are ordered. An exact call scores 100, and every level of
          distance between the forecast and what happened costs 25 points. One level off is 75, two is 50, and
          so on to a floor of zero. Calling Icy when it was Slushy is a near miss; calling Clear when it was
          Hazardous is not.
        </p>
        <p className="mt-3 max-w-2xl ds-body text-muted">
          The actual comes from NCDOT&apos;s{" "}
          <a href="https://drivenc.gov" rel="nofollow noopener" className="text-teal underline underline-offset-2">
            DriveNC
          </a>{" "}
          road-condition report for Division 11 (Watauga, Avery, and Ashe), reduced to the worst surface it
          lists that day. Two honesty notes, in the spirit of the weather caveat above. Those categories are
          entered by hand by people in the field, not a sensor, so the actual is softer than a measured number.
          And this is one public agency grading against another&apos;s report; a future phase adds our own
          roadside cameras as an independent ground truth, the same arc as the weather station. Off-season the
          report reads &ldquo;No Report&rdquo; and the forecast simply accrues no scored days until winter.
        </p>
      </SectionBand>

      <SectionBand tone="light">
        <h2 className="ds-h2">What each service reports</h2>
        <p className="mb-4 mt-1 max-w-2xl ds-body text-muted">
          Not every forecaster publishes every field. Here is what each one gives us to score. A blank means the
          question went unanswered, not that they got it wrong.
        </p>
        <CoverageMatrix scores={scores} />
        <p className="mt-6 max-w-2xl ds-body text-muted">
          To see the model applied, read{" "}
          <Link href="/resources/articles/is-rays-weather-accurate" className="text-teal underline underline-offset-2">
            the 118-day review of Ray&apos;s Weather
          </Link>
          ,{" "}
          <Link href="/report-card/2026-06" className="text-teal underline underline-offset-2">
            the June 2026 report card
          </Link>
          , or{" "}
          <Link href="/resources/articles/how-accurate-is-a-10-day-forecast" className="text-teal underline underline-offset-2">
            what a 10-day forecast is actually good for
          </Link>
          .
        </p>
      </SectionBand>
    </>
  );
}
