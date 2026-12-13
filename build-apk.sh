#!/usr/bin/env bash
# ============================================================================
# build-apk.sh — build the Hamyar Android APK from the Next.js PWA + FastAPI.
#
# This script runs on YOUR development machine (not in this sandbox), which
# must have: Node.js 18+, JDK 17, and the Android SDK (command-line tools are
# enough). It does NOT run here because the sandbox has no Android SDK.
#
# Prerequisites (one-time):
#   - Node 18+ and bun (or npm)
#   - JDK 17  (export JAVA_HOME=/path/to/jdk-17)
#   - Android SDK with build-tools + platform 34  (export ANDROID_HOME=...)
#
# Usage:
#   cd /path/to/hamyar-nextjs-frontend   # the original Next.js project
#   bash /path/to/hamyar-fastapi/apk-setup/build-apk.sh
#
# Output:
#   android/app/build/outputs/apk/debug/app-debug.apk
# ============================================================================
set -euo pipefail

API_BASE="${NEXT_PUBLIC_API_BASE:-https://api.your-domain.com/api/v1}"
HERE="$(cd "$(dirname "$0")" && pwd)"

echo "==> Hamyar APK build"
echo "    API_BASE = $API_BASE"
echo "    frontend = $(pwd)"

# --- 0) sanity checks -------------------------------------------------------
command -v node >/dev/null || { echo "ERROR: node not found"; exit 1; }
command -v bun >/dev/null 2>&1 || command -v npm >/dev/null || { echo "ERROR: bun/npm not found"; exit 1; }
[ -n "${JAVA_HOME:-}" ] || echo "WARN: JAVA_HOME not set — make sure JDK 17 is on PATH"
[ -n "${ANDROID_HOME:-}" ] || echo "WARN: ANDROID_HOME not set — Android SDK may not be found"

# --- 1) drop in the patched files ------------------------------------------
echo "==> 1/6  patching next.config.ts and api-client.ts for static export"
cp "$HERE/next.config.ts"        ./next.config.ts
cp "$HERE/api-client.ts"         ./src/lib/api-client.ts
cp "$HERE/frontend.env.example"  ./.env
# Inject the absolute API base URL into the build.
case "$(uname)" in
  Darwin) sed -i '' "s#https://api.your-domain.com/api/v1#$API_BASE#" ./.env ;;
  *)       sed -i   "s#https://api.your-domain.com/api/v1#$API_BASE#" ./.env ;;
esac

# --- 2) install frontend deps + Capacitor ----------------------------------
echo "==> 2/6  installing dependencies (incl. Capacitor)"
if command -v bun >/dev/null 2>&1; then bun install; else npm install; fi
PKG="npm"
command -v npm >/dev/null 2>&1 || PKG="bunx --bun"
$PKG install -D @capacitor/cli @capacitor/core @capacitor/android 2>/dev/null || \
  bun add -D @capacitor/cli @capacitor/core @capacitor/android
cp "$HERE/capacitor.config.ts" ./capacitor.config.ts

# --- 3) static export of the Next.js PWA -----------------------------------
echo "==> 3/6  building static export (next build -> out/)"
rm -rf out
if command -v bun >/dev/null 2>&1; then bun run build; else npm run build; fi
[ -d out ] || { echo "ERROR: out/ not created — static export failed"; exit 1; }

# --- 4) add the Android platform (first run only) --------------------------
echo "==> 4/6  adding Android platform"
if [ ! -d android ]; then
  npx cap add android || bunx cap add android
fi

# --- 5) sync the web assets into the native project ------------------------
echo "==> 5/6  syncing web assets"
npx cap sync android || bunx cap sync android

# --- 6) build the debug APK ------------------------------------------------
echo "==> 6/6  assembling debug APK (gradle)"
cd android
./gradlew assembleDebug
cd ..

APK="android/app/build/outputs/apk/debug/app-debug.apk"
if [ -f "$APK" ]; then
  echo ""
  echo "✅ APK built:"
  echo "   $(pwd)/$APK"
  echo "   size: $(du -h "$APK" | cut -f1)"
  echo ""
  echo "Install on a connected device with:"
  echo "   adb install -r $APK"
else
  echo "❌ APK not found at $APK — check the gradle output above."
  exit 1
fi
