import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import "./globals.css";
import Header from "@/components/layout/Header";
import Footer from "@/components/layout/Footer";
import { faBrand, faNav } from "@/lib/fa/common";
import { faMeta } from "@/lib/fa/meta";
import { SITE_URL } from "@/lib/site";
import { THEME_KEY } from "@/lib/theme";

// Bundled locally (OFL, see fonts/OFL.txt): next/font/google downloads at build
// time and Google Fonts is unreachable from the Iranian server.
const vazirmatn = localFont({
  src: [
    { path: "./fonts/Vazirmatn-Regular.woff2", weight: "400", style: "normal" },
    { path: "./fonts/Vazirmatn-Bold.woff2", weight: "700", style: "normal" },
  ],
  variable: "--font-vazirmatn",
  display: "swap",
});

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: {
    default: faMeta.title,
    template: "%s | ترب‌چین",
  },
  description: faMeta.description,
  applicationName: faBrand,
  openGraph: {
    type: "website",
    locale: "fa_IR",
    siteName: faBrand,
    title: faMeta.title,
    description: faMeta.description,
    url: "/",
  },
  twitter: {
    card: "summary_large_image",
    title: faMeta.title,
    description: faMeta.description,
  },
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#ffffff" },
    { media: "(prefers-color-scheme: dark)", color: "#111a2b" },
  ],
};

// Applies the saved light/dark choice before first paint (no flash). Without a
// saved choice nothing is set and the CSS follows the operating system.
const THEME_INIT = `try{var t=localStorage.getItem(${JSON.stringify(THEME_KEY)});if(t==="light"||t==="dark")document.documentElement.setAttribute("data-theme",t)}catch(e){}`;

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="fa" dir="rtl" className={vazirmatn.variable} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT }} />
      </head>
      <body className="font-sans antialiased">
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:start-2 focus:z-50 focus:rounded-lg focus:bg-surface focus:px-4 focus:py-2 focus:text-sm focus:font-bold focus:text-brand focus:shadow"
        >
          {faNav.skip}
        </a>
        <Header />
        <main id="main" tabIndex={-1} className="min-h-[70vh] focus:outline-none">{children}</main>
        <Footer />
      </body>
    </html>
  );
}
