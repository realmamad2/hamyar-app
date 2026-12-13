// next.config.ts  —  STATIC EXPORT build for the Capacitor APK.
//
// Replace the original next.config.ts with this file before building the APK.
// Key change: `output: "export"` produces a fully static HTML/JS/CSS bundle in
// `out/` (no Node server needed). The API is served by the FastAPI backend.
//
// `images: { unoptimized: true }` is required for static export (no Image
// Optimization server). `trailingSlash: true` makes local file routing inside
// the Capacitor WebView reliable.
import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
  typescript: { ignoreBuildErrors: true },
  reactStrictMode: false,
};

export default nextConfig;
