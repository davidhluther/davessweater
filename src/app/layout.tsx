import type { Metadata } from "next";
import localFont from "next/font/local";
import "./globals.css";
import { cn } from "@/lib/utils";
import { weatherNavTowns } from "@/lib/towns";
import SiteHeader from "@/components/SiteHeader";
import SiteFooter from "@/components/SiteFooter";
import ChromeGate from "@/components/ChromeGate";
import JsonLd from "@/components/JsonLd";
import AnalyticsScripts from "@/components/AnalyticsScripts";
import TrackingOptOut from "@/components/TrackingOptOut";

// Self-hosted (both SIL Open Font License, latin subset, variable weight) so a
// build never depends on reaching Google Fonts; a failed fetch there failed a
// deploy on 12/31/2026.
const inter = localFont({
  src: "../assets/fonts/inter-latin-wght-normal.woff2",
  weight: "100 900", style: "normal", display: "swap", variable: "--font-inter",
});
const spaceGrotesk = localFont({
  src: "../assets/fonts/space-grotesk-latin-wght-normal.woff2",
  weight: "300 700", style: "normal", display: "swap", variable: "--font-space-grotesk",
});

export const metadata: Metadata = {
  metadataBase: new URL("https://davessweater.com"),
  title: {
    default: "Dave's Sweater: Boone's most mostly reliable weather tracker and resource",
    template: "%s | Dave's Sweater",
  },
  description: "The free forecasts keep beating the paid one. We score every Boone forecast against what actually happened, and keep the receipts.",
  icons: { icon: "/favicon.ico", apple: "/apple-touch-icon.png" },
  other: {
    "google-site-verification": "Ajmlc52hA5hJQr-7WY7T9YU4Vlej8vkx1_GHmYHCAJo",
  },
  openGraph: {
    title: "Dave's Sweater: Boone's #1 weather (service) tracker",
    description: "Every Boone forecast, graded daily against what actually happened. Boone's most mostly reliable weather resource.",
    url: "https://davessweater.com", type: "website",
  },
  twitter: {
    card: "summary_large_image",
    title: "Dave's Sweater: Boone's most mostly reliable weather tracker",
    description: "The free forecasts keep beating the paid one. We score every Boone forecast against what actually happened, and keep the receipts.",
  },
};

const siteJsonLd = [
  {
    "@context": "https://schema.org",
    "@type": "WebSite",
    "name": "Dave's Sweater",
    "url": "https://davessweater.com",
    "description": "Boone, NC weather forecast accuracy tracker. We score every local forecast against what actually happened.",
  },
  {
    "@context": "https://schema.org",
    "@type": "Organization",
    "name": "Dave's Sweater",
    "url": "https://davessweater.com",
    "logo": "https://davessweater.com/assets/logo-white.png",
    "description": "Boone, NC satirical weather tracker scoring local forecast accuracy over time.",
  },
];

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const towns = await weatherNavTowns();
  return (
    <html lang="en" className={cn("antialiased", inter.variable, spaceGrotesk.variable)}>
      <body className="flex min-h-screen flex-col">
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[100] focus:rounded-md focus:bg-teal-900 focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-white"
        >
          Skip to content
        </a>
        <JsonLd data={siteJsonLd} />
        <ChromeGate><SiteHeader towns={towns} /></ChromeGate>
        <main id="main" className="flex-1">{children}</main>
        <ChromeGate><SiteFooter /></ChromeGate>
        <TrackingOptOut />
        <AnalyticsScripts clarityId={process.env.NEXT_PUBLIC_CLARITY_PROJECT_ID} />
      </body>
    </html>
  );
}
