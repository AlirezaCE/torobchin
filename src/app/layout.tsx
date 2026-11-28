import type { Metadata, Viewport } from "next";
import { Vazirmatn } from "next/font/google";
import "./globals.css";
import Header from "@/components/layout/Header";
import Footer from "@/components/layout/Footer";
import { fa } from "@/lib/fa";
import { SITE_URL } from "@/lib/site";
import { THEME_KEY } from "@/lib/theme";

const vazirmatn = Vazirmatn({
  subsets: ["arabic", "latin"],
  weight: ["400", "700"],
  variable: "--font-vazirmatn",
  display: "swap",
});

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: {
    default: fa.meta.title,
    template: "%s | ترب‌چین",
  },
  description: fa.meta.description,
  applicationName: fa.brand,
  openGraph: {
    type: "website",
    locale: "fa_IR",
    siteName: fa.brand,
    title: fa.meta.title,
    description: fa.meta.description,
    url: "/",
  },
  twitter: {
    card: "summary_large_image",
    title: fa.meta.title,
    description: fa.meta.description,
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
          {fa.nav.skip}
        </a>
        <Header />
        <main id="main" tabIndex={-1} className="min-h-[70vh] focus:outline-none">{children}</main>
        <Footer />
      </body>
    </html>
  );
}
