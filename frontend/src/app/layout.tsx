import type { Metadata } from "next";
import "./globals.css";
import { ThemeProvider } from "@/context/ThemeContext";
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
      <body className="min-h-screen flex flex-col antialiased" suppressHydrationWarning>
        <AuthProvider>
          <ThemeProvider>
            <SettingsProvider>
              <CurrencyProvider>
                <AppShell>
                  {children}
                </AppShell>
                {/* Mounted once so openAuthModal() works from any page (it was never rendered before). */}
                <AuthModal />
              </CurrencyProvider>
            </SettingsProvider>
          </ThemeProvider>
        </AuthProvider>
      </body>
    </html>
  );
}
