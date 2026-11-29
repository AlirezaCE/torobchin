import type { NextConfig } from "next";
import { OPTIMIZED_IMAGE_HOSTS } from "./src/lib/image-hosts";

// Security headers for every route. The CSP is deliberately minimal (no
// script-src: Next's inline bootstrap scripts would need nonces); it only
// blocks framing, <base> hijacking, foreign form targets and plugins.
const SECURITY_HEADERS = [
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
  {
    key: "Content-Security-Policy",
    value: "frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'",
  },
];

// /api/* is served by the Django backend (backend/). The rewrite keeps all
// client-side relative fetch("/api/...") calls working without CORS.
// NOTE: rewrites are baked into the standalone build — pass API_ORIGIN as a
// build ARG in Docker (defaults there to http://api:8000).
// SKIP_BUILD_CHECKS=1 (set by the Dockerfile) skips lint + type-check inside
// `next build`: on a 1 GB server that step gets OOM-killed. Run `npm run lint`
// and `npx tsc --noEmit` locally / in CI instead.
const skipBuildChecks = process.env.SKIP_BUILD_CHECKS === "1";

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  eslint: { ignoreDuringBuilds: skipBuildChecks },
  typescript: { ignoreBuildErrors: skipBuildChecks },
  experimental: { webpackMemoryOptimizations: true },
  images: {
    remotePatterns: OPTIMIZED_IMAGE_HOSTS.map((hostname) => ({ protocol: "https" as const, hostname })),
    // product photos change rarely: let the optimizer keep them a day
    minimumCacheTTL: 86_400,
  },
  async headers() {
    return [{ source: "/:path*", headers: SECURITY_HEADERS }];
  },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${process.env.API_ORIGIN ?? "http://127.0.0.1:8000"}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
