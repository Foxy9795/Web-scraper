import type { Metadata } from "next";
import "./globals.css";
import { CurrencyProvider } from "@/context/CurrencyContext";
import { SettingsProvider } from "@/context/SettingsContext";
import { AuthProvider } from "@/context/AuthContext";
import { AppShell } from "@/components/AppShell";
import { AuthModal } from "@/components/AuthModal";

export const metadata: Metadata = {
  title: "PriceHound Gen 6 | Authentic Multi-Store Price Comparison & Deal Radar",
  description: "Real-time price tracking and comparison covering 850+ US, Indian, and Global retailers with authentic data provenance, 90-day history, and live deal analytics.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="" />
        {/* eslint-disable-next-line @next/next/no-page-custom-font -- the themes name these font families directly in globals.css; next/font would rename them */}
        <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600;700&family=Inter:wght@400;500;600&family=Newsreader:opsz,wght@6..72,500;6..72,600&family=Bricolage+Grotesque:opsz,wght@12..96,700;12..96,800&family=Unbounded:wght@500;700&family=Sora:wght@600;700&display=swap" />
      </head>
      <body className="min-h-screen flex flex-col antialiased" suppressHydrationWarning>
        <AuthProvider>
          <SettingsProvider>
            <CurrencyProvider>
              <AppShell>
                {children}
              </AppShell>
              {/* Mounted once so openAuthModal() works from any page (it was never rendered before). */}
              <AuthModal />
            </CurrencyProvider>
          </SettingsProvider>
        </AuthProvider>
      </body>
    </html>
  );
}
