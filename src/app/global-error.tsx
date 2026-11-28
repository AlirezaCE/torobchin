"use client";

// Last-resort error page, used only when the root layout itself crashes.
// It replaces the whole layout, so it must render <html> and <body> itself
// and cannot use Header/Footer.
import { fa } from "@/lib/fa";

export default function GlobalError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <html lang="fa" dir="rtl">
      <body style={{ fontFamily: "Tahoma, sans-serif", textAlign: "center", padding: "64px 16px" }}>
        <h1 style={{ fontSize: 20, fontWeight: 700 }}>{fa.errors.title}</h1>
        <p style={{ fontSize: 14, margin: "8px 0 24px" }}>{fa.errors.body}</p>
        <button type="button" onClick={() => reset()} style={{ padding: "8px 16px", cursor: "pointer" }}>
          {fa.errors.retry}
        </button>
      </body>
    </html>
  );
}
