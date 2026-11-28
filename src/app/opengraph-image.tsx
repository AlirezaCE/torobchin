import { ImageResponse } from "next/og";

// Default share image. Latin text only: the bundled og font has no Persian
// glyphs and we do not fetch fonts at render time.
export const alt = "Torobchin";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

const BRAND = "#d73948"; // --color-brand
const INK = "#1e293b"; // --color-ink
const PAGE = "#f1f5f9"; // --color-page

export default function OpengraphImage() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          gap: 56,
          background: PAGE,
        }}
      >
        {/* the logo mark: a tray with three rising bars */}
        <div
          style={{
            width: 260,
            height: 260,
            borderRadius: 60,
            background: BRAND,
            display: "flex",
            alignItems: "flex-end",
            justifyContent: "center",
            gap: 22,
            paddingBottom: 58,
          }}
        >
          <div style={{ width: 34, height: 150, borderRadius: 17, background: "#ffffff" }} />
          <div style={{ width: 34, height: 100, borderRadius: 17, background: "#ffffff" }} />
          <div style={{ width: 34, height: 56, borderRadius: 17, background: "#ffffff" }} />
        </div>
        <div style={{ display: "flex", flexDirection: "column" }}>
          <div style={{ display: "flex", fontSize: 112, fontWeight: 700, color: INK, letterSpacing: -2 }}>
            Torob<span style={{ color: BRAND }}>chin</span>
          </div>
          <div style={{ fontSize: 40, color: "#64748b", marginTop: 8 }}>PC builds at today&apos;s prices</div>
        </div>
      </div>
    ),
    size,
  );
}
