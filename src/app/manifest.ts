import type { MetadataRoute } from "next";
import { fa } from "@/lib/fa";

// Colors = globals.css tokens: --color-brand (#d73948), --color-page (#f1f5f9).
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: fa.brand,
    short_name: fa.brand,
    description: fa.meta.description,
    lang: "fa",
    dir: "rtl",
    start_url: "/",
    scope: "/",
    display: "standalone",
    background_color: "#f1f5f9",
    theme_color: "#d73948",
    icons: [{ src: "/icon.svg", sizes: "any", type: "image/svg+xml", purpose: "any" }],
  };
}
