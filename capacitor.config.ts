// capacitor.config.ts  —  wraps the static Next.js export as an Android APK.
//
// Place this file at the ROOT of the Next.js frontend project (next to
// package.json) after `npm install @capacitor/core @capacitor/cli
// @capacitor/android`.
//
// `webDir` must point to the static export output folder ("out" when
// next.config.ts uses `output: "export"`).
import type { CapacitorConfig } from "@capacitor/cli";

const config: CapacitorConfig = {
  appId: "app.hamyar",
  appName: "همیار",
  webDir: "out",
  server: {
    // The static assets are bundled into the APK and served from this origin.
    androidScheme: "https",
  },
  android: {
    // Allow the WebView to send cookies cross-origin to the FastAPI backend
    // (the session cookie is SameSite=Lax; Capacitor's https scheme is treated
    // as a secure context, so Secure cookies work too).
    allowMixedContent: false,
  },
};

export default config;
