import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
  display: "swap"
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
  display: "swap"
});

export const metadata: Metadata = {
  metadataBase: new URL("https://vanta.run"),
  title: {
    default: "Vanta - Voice-native AI terminal",
    template: "%s | Vanta"
  },
  description:
    "Vanta is an open-source voice-native AI terminal environment for Gemini CLI with semantic narration, interruption-aware conversation, and terminal-native overlays.",
  keywords: [
    "voice AI terminal",
    "Gemini CLI voice assistant",
    "AI terminal assistant",
    "conversational terminal",
    "open-source voice assistant",
    "terminal AI workflow"
  ],
  authors: [{ name: "Vanta contributors" }],
  creator: "Vanta",
  openGraph: {
    title: "Vanta - Voice-native AI terminal",
    description:
      "Open-source voice layer for Gemini CLI with semantic narration and interruptible terminal workflows.",
    url: "https://vanta.run",
    siteName: "Vanta",
    images: [
      {
        url: "/og.svg",
        width: 1200,
        height: 630,
        alt: "Vanta voice-native AI terminal"
      }
    ],
    locale: "en_US",
    type: "website"
  },
  twitter: {
    card: "summary_large_image",
    title: "Vanta - Voice-native AI terminal",
    description:
      "Open-source voice layer for Gemini CLI with semantic narration and interruptible terminal workflows.",
    images: ["/og.svg"]
  },
  alternates: {
    canonical: "https://vanta.run"
  },
  robots: {
    index: true,
    follow: true
  }
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#070809",
  colorScheme: "dark"
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body className={`${geistSans.variable} ${geistMono.variable} font-sans antialiased`}>
        {children}
      </body>
    </html>
  );
}
