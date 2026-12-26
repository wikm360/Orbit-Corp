import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import { AntdRegistry } from "@ant-design/nextjs-registry";

import { BrandingProvider } from "@/features/branding/BrandingProvider";
import { AppThemeProviders } from "@/shared/theme/AppThemeProviders";
import { getBranding } from "@/shared/lib/branding";
import { InteractiveFluidCursor } from "@/shared/components/interaction/InteractiveFluidCursor";
import { InteractiveDotGrid } from "@/shared/components/layout/InteractiveDotGrid";
import "./globals.css";
import "@/core/styles/tokens.css";
import "@/core/styles/hostpay.css";

// Persian UI fonts, self-hosted: B Nazanin for text, B Titr for headings. Both ship TrueType hinting, which
// Windows needs for clean small text. B Nazanin has no bold file (the browser synthesises it) and runs small
// for its point size, hence size-adjust.
// Persian digits everywhere: in both files the ASCII digits are remapped to the Persian digit glyphs, and
// Plus Jakarta (first in the stack) leaves digits out so they fall through to these fonts. Data is unchanged.
const bNazanin = localFont({
  src: "../../public/fonts/BNazanin.ttf",
  weight: "400",
  variable: "--font-bnazanin",
  display: "swap",
  declarations: [{ prop: "size-adjust", value: "122%" }],
});

const bTitr = localFont({
  src: "../../public/fonts/BTitr-Bold.ttf",
  weight: "100 900", // one face for every weight, so headings are never double-bolded
  variable: "--font-btitr",
  display: "swap",
});

// Fallback for glyphs the B fonts lack (loaded only when needed).
const vazirmatn = localFont({
  src: "../../public/fonts/Vazirmatn-Variable.woff2",
  weight: "100 900",
  variable: "--font-vazirmatn",
  display: "swap",
  preload: false,
});

const plusJakarta = localFont({
  src: "../../public/fonts/PlusJakartaSans-Latin.woff2",
  weight: "400 700",
  variable: "--font-latin",
  display: "swap",
  adjustFontFallback: false, // the generated Arial fallback would otherwise catch the digits
  declarations: [{ prop: "unicode-range", value: "U+0000-002F, U+003A-05FF, U+2000-20CF" }], // everything Latin but 0-9
});

// viewport-fit=cover lets the layout use env(safe-area-inset-*) on notched phones; the theme colours match --bg-base.
export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f4f4f1" },
    { media: "(prefers-color-scheme: dark)", color: "#0f0f10" },
  ],
};

// Title, description and favicon come from the organisation's branding (set by a super admin in the admin panel).
export async function generateMetadata(): Promise<Metadata> {
  const branding = await getBranding();
  return {
    title: branding.app_title,
    description: branding.description,
    icons: branding.logo_url ? { icon: branding.logo_url } : undefined,
  };
}

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const branding = await getBranding();
  return (
    // next-themes flips the class before hydration; suppress React's mismatch warning.
    <html lang="fa" dir="rtl" data-scroll-behavior="smooth" className={`${bNazanin.variable} ${bTitr.variable} ${vazirmatn.variable} ${plusJakarta.variable}`} suppressHydrationWarning>
      <head>
        {/* Apply the saved effect switches (profile → «جلوه‌های تصویری») before first paint.
            دیفالت اول‌باز: grid/glow روشن (فقط با false صریح خاموش)، cursor خاموش (فقط با true صریح روشن). */}
        <script dangerouslySetInnerHTML={{ __html: "try{var f=JSON.parse(localStorage.getItem('orbit-fx')||'{}'),d=document.documentElement;['cursor','grid','glow'].forEach(function(k){var off=k==='cursor'?f[k]!==true:f[k]===false;if(off)d.setAttribute('data-fx-'+k,'off')})}catch(e){}" }} />
      </head>
      <body className="orbit-body">
        <BrandingProvider branding={branding}>
          <AntdRegistry>
            <AppThemeProviders>
              <InteractiveFluidCursor />
              <div className="orbit-app-root">
                {/* One persistent dot-grid backdrop for every route; lives under all app content. */}
                <InteractiveDotGrid />
                {children}
              </div>
            </AppThemeProviders>
          </AntdRegistry>
        </BrandingProvider>
      </body>
    </html>
  );
}
