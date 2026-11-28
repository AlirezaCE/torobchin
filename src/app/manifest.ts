import type { MetadataRoute } from "next";
import { faBrand } from "@/lib/fa/common";
import { faMeta } from "@/lib/fa/meta";

// Colors = globals.css tokens: --color-brand (#d73948), --color-page (#f1f5f9).
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: faBrand,
    short_name: faBrand,
    description: faMeta.description,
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
