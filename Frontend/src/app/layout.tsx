import type { Metadata } from "next";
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

// Fallback for B Nazanin (see globals.css). Self-hosted (OFL licence) so the
// app never depends on Google Fonts — which is unreliable from inside Iran.
const vazirmatn = localFont({
  src: "../../public/fonts/Vazirmatn-Variable.woff2",
  weight: "100 900",
  variable: "--font-vazirmatn",
  display: "swap",
});

const plusJakarta = localFont({
  src: "../../public/fonts/PlusJakartaSans-Latin.woff2",
  weight: "400 700",
  variable: "--font-latin",
  display: "swap",
});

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
    <html lang="fa" dir="rtl" data-scroll-behavior="smooth" className={`${vazirmatn.variable} ${plusJakarta.variable}`} suppressHydrationWarning>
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
