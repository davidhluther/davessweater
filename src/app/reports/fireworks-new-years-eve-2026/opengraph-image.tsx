import { ImageResponse } from "next/og";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { NYE_SEASON, NYE_VENUES } from "@/lib/nyeFireworks";

export const alt =
  "New Year's Eve fireworks in Boone and the High Country: three midnight shows, sky forecast, and wind chill from Dave's Sweater.";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

// The New Year's Eve share card: the three facts the page exists to state.
// Read from lib/nyeFireworks so the card cannot disagree with the page.
export default async function OgImage() {
  const font = await readFile(join(process.cwd(), "src/assets/space-grotesk-700.woff"));
  const free = NYE_VENUES.filter((v) => v.access === "free").length;
  const chips = [
    { label: "Shows, all at ski resorts", value: String(NYE_VENUES.length), color: "#ffffff", border: "rgba(148, 163, 184, 0.35)" },
    { label: "Free to watch", value: String(free), color: "#ffffff", border: "rgba(148, 163, 184, 0.35)" },
    { label: "First shells", value: "Midnight", color: "#fdba74", border: "rgba(249, 115, 22, 0.6)" },
  ];
  // The hero volley, quoted in the card's sky.
  const bursts = [
    { top: -150, right: -110, size: 430, rgb: "248, 113, 113" },
    { top: -110, right: 300, size: 220, rgb: "255, 255, 255" },
    { top: 170, right: -60, size: 320, rgb: "96, 165, 250" },
  ];

  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          position: "relative",
          padding: "56px 64px",
          backgroundColor: "#26323d",
          backgroundImage: "radial-gradient(circle at 24px 24px, rgba(255, 255, 255, 0.05) 2px, transparent 2px)",
          backgroundSize: "48px 48px",
          fontFamily: "Space Grotesk",
          color: "#ffffff",
        }}
      >
        {bursts.map((b) => (
          <div
            key={b.rgb}
            style={{
              position: "absolute",
              top: b.top,
              right: b.right,
              width: b.size,
              height: b.size,
              background: `radial-gradient(circle closest-side, rgba(${b.rgb}, 0.9), rgba(${b.rgb}, 0.35) 30%, rgba(${b.rgb}, 0.12) 55%, rgba(0, 0, 0, 0) 75%)`,
            }}
          />
        ))}

        <div style={{ display: "flex", fontSize: 26, letterSpacing: 3, color: "rgba(255, 255, 255, 0.75)" }}>
          <span>DAVE&apos;S SWEATER&nbsp;|&nbsp;</span>
          <span style={{ color: "#fdba74" }}>THE HIGH COUNTRY FIREWORKS PAGE</span>
        </div>

        <div style={{ display: "flex", flexDirection: "column", marginTop: 28, fontSize: 74, lineHeight: 1.08 }}>
          <span>Midnight on the mountain.</span>
          <span style={{ color: "#f97316" }}>Dress for it.</span>
        </div>

        <div style={{ display: "flex", marginTop: 48, gap: 24 }}>
          {chips.map((c) => (
            <div
              key={c.label}
              style={{
                display: "flex",
                flexDirection: "column",
                padding: "18px 36px",
                borderRadius: 18,
                backgroundColor: "#2e4150",
                border: `2px solid ${c.border}`,
              }}
            >
              <span style={{ fontSize: 44, color: c.color }}>{c.value}</span>
              <span style={{ fontSize: 22, color: "rgba(255, 255, 255, 0.7)" }}>{c.label}</span>
            </div>
          ))}
        </div>

        <div
          style={{
            display: "flex",
            marginTop: "auto",
            justifyContent: "space-between",
            alignItems: "center",
            fontSize: 22,
          }}
        >
          <span>davessweater.com/reports/fireworks-new-years-eve-2026</span>
          <span style={{ color: "rgba(255, 255, 255, 0.65)" }}>
            December 31, {NYE_SEASON.year} | NC High Country
          </span>
        </div>
      </div>
    ),
    {
      ...size,
      fonts: [{ name: "Space Grotesk", data: font, weight: 700, style: "normal" }],
    }
  );
}
