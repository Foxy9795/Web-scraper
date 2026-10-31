import type { Metadata } from "next";
import "./globals.css";
import { CurrencyProvider } from "@/context/CurrencyContext";
import { AddressProvider } from "@/context/AddressContext";
import { SettingsProvider } from "@/context/SettingsContext";
import { SearchProvider } from "@/context/SearchContext";
import { AuthProvider } from "@/context/AuthContext";
import { AppShell } from "@/components/AppShell";
import { AuthModal } from "@/components/AuthModal";

export const metadata: Metadata = {
  title: "PriceHound | Multi-store price tracker",
  description: "Track and compare the prices stores show, with the date each price was read.",
  manifest: "/manifest.json",
  icons: { icon: [{ url: "/icon.svg", type: "image/svg+xml" }, { url: "/favicon.ico", sizes: "any" }], apple: "/apple-touch-icon.png" },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        {/* Runs before the first paint: without it a light theme starts on the dark default (color-scheme: dark, dark canvas) and shows a black band until React sets the theme. */}
        <script
          dangerouslySetInnerHTML={{
            __html: `try{var t=localStorage.getItem("pricehound_theme");var L={"pure-light":"#f3f5f8","nordic-frost":"#faf7f1","clay":"#f6efe8"};if(t&&L[t]){var r=document.documentElement;r.setAttribute("data-theme",t);r.setAttribute("data-theme-mode","light");r.classList.add("light");r.style.backgroundColor=L[t];}}catch(e){}`,
          }}
        />
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="" />
        {/* eslint-disable-next-line @next/next/no-page-custom-font -- the themes name these font families directly in globals.css; next/font would rename them */}
        <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600;700&family=Inter:wght@400;500;600&family=Newsreader:opsz,wght@6..72,500;6..72,600&display=swap" />
      </head>
      <body className="min-h-screen flex flex-col antialiased pb-24 md:pb-0" suppressHydrationWarning>
        <AuthProvider>
          <SettingsProvider>
            <CurrencyProvider>
              <AddressProvider>
                <SearchProvider>
                  <AppShell>
                    {children}
                  </AppShell>
                </SearchProvider>
                {/* Mounted once so openAuthModal() works from any page (it was never rendered before). */}
                <AuthModal />
              </AddressProvider>
            </CurrencyProvider>
          </SettingsProvider>
        </AuthProvider>
      </body>
    </html>
  );
}
