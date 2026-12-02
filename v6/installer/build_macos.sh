#!/usr/bin/env bash
# StudyMate macOS builder: makes  dist-mac/StudyMate.app  and  installer/Output/StudyMate-<version>-mac.dmg
#
#   bash installer/build_macos.sh 1.0.2          (run from the v6 folder, on a Mac)
#
# Normally GitHub Actions runs this for you (.github/workflows/macos.yml), so you don't need a Mac.
# Builds for the Mac it runs on: Apple Silicon (arm64) on GitHub's macos-latest.
set -euo pipefail

VERSION="${1:-1.0.2}"
V6="$(cd "$(dirname "$0")/.." && pwd)"
DIST="$V6/dist-mac"
APP="$DIST/StudyMate.app"
RES="$APP/Contents/Resources"          # everything StudyMate needs lives here
PY="$RES/python/bin/python3"
ASSETS="$RES/engine/assets"
OUT="$V6/installer/Output"

case "$(uname -m)" in
  arm64)  TRIPLE="aarch64-apple-darwin" ;;
  x86_64) TRIPLE="x86_64-apple-darwin" ;;
  *) echo "Unknown Mac CPU $(uname -m)"; exit 1 ;;
esac

echo "[1/7] Fresh app bundle"
rm -rf "$DIST"
mkdir -p "$RES" "$APP/Contents/MacOS" "$OUT"

echo "[2/7] Portable Python 3.12 (python-build-standalone, $TRIPLE)"
AUTH=()
[ -n "${GITHUB_TOKEN:-}" ] && AUTH=(-H "Authorization: Bearer $GITHUB_TOKEN")
URL=$(curl -fsSL ${AUTH[@]+"${AUTH[@]}"} -H "User-Agent: studymate-build" \
        https://api.github.com/repos/astral-sh/python-build-standalone/releases/latest |
      TRIPLE="$TRIPLE" python3 -c '
import json, os, re, sys
pat = re.compile(r"cpython-3\.12\.\d+\+\d+-" + re.escape(os.environ["TRIPLE"]) + r"-install_only\.tar\.gz$")
print(next(a["browser_download_url"] for a in json.load(sys.stdin)["assets"] if pat.match(a["name"])))')
curl -fsSL "$URL" | tar -xz -C "$RES"                     # creates Resources/python/

echo "[3/7] Packages from requirements.txt"
"$PY" -m pip install --upgrade pip -q
"$PY" -m pip install -r "$V6/requirements.txt"

echo "[4/7] Chromium (headless shell only), inside the app"
PLAYWRIGHT_BROWSERS_PATH="$RES/browsers" "$PY" -m playwright install --only-shell chromium

echo "[5/7] StudyMate code"
for d in app engine kaggle; do
  rsync -a --exclude __pycache__ --exclude .git --exclude '*.part' \
        --exclude node_modules --exclude excalidraw-libraries --exclude bioicons --exclude voices \
        "$V6/$d/" "$RES/$d/"
done
cp "$V6/README.md" "$RES/"
for f in app/main.py app/job.py engine/run.py engine/paths.py engine/web/index.html; do
  [ -f "$RES/$f" ] || { echo "Copy check failed: $f is missing"; exit 1; }
done

echo "[6/7] Icon libraries and voices"
git clone --depth 1 https://github.com/excalidraw/excalidraw-libraries "$ASSETS/excalidraw-libraries" && rm -rf "$ASSETS/excalidraw-libraries/.git" || echo "    excalidraw-libraries skipped"
git clone --depth 1 https://github.com/duerrsimon/bioicons "$ASSETS/bioicons" && rm -rf "$ASSETS/bioicons/.git" || echo "    bioicons skipped"
if command -v npm >/dev/null; then npm install --prefix "$ASSETS" --no-audit --no-fund; else echo "    npm missing: icon sets skipped"; fi
mkdir -p "$ASSETS/voices"
KOKORO="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
for f in kokoro-v1.0.int8.onnx voices-v1.0.bin; do curl -fsSL -o "$ASSETS/voices/$f" "$KOKORO/$f"; done
(cd "$ASSETS/voices" && "$PY" -m piper.download_voices en_US-lessac-medium)

# --- make it a real Mac app: launcher, Info.plist, icon ---
cat > "$APP/Contents/MacOS/StudyMate" <<'EOF'
#!/bin/bash
# Starts StudyMate with the Python that ships inside this app.
RES="$(cd "$(dirname "$0")/../Resources" && pwd)"
export PLAYWRIGHT_BROWSERS_PATH="$RES/browsers"
cd "$RES"
exec "$RES/python/bin/python3" "$RES/app/main.py"
EOF
chmod +x "$APP/Contents/MacOS/StudyMate"

ICONSET="$DIST/StudyMate.iconset"; mkdir -p "$ICONSET"
for s in 16 32 128 256 512; do
  sips -z $s $s "$V6/installer/studymate.png" --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
  sips -z $((s*2)) $((s*2)) "$V6/installer/studymate.png" --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$RES/StudyMate.icns"; rm -rf "$ICONSET"

cat > "$APP/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>StudyMate</string>
  <key>CFBundleDisplayName</key><string>StudyMate</string>
  <key>CFBundleIdentifier</key><string>com.collinssenaya.studymate</string>
  <key>CFBundleVersion</key><string>$VERSION</string>
  <key>CFBundleShortVersionString</key><string>$VERSION</string>
  <key>CFBundleExecutable</key><string>StudyMate</string>
  <key>CFBundleIconFile</key><string>StudyMate</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
EOF

# ad-hoc signature (free, no Apple account): Apple Silicon refuses to run unsigned code at all
codesign --force --deep --sign - "$APP" || echo "    (ad-hoc signing reported problems; the app may still open)"

echo "[7/7] Disk image"
STAGE="$DIST/dmg"; mkdir -p "$STAGE"
mv "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"                # drag StudyMate onto this
DMG="$OUT/StudyMate-$VERSION-mac.dmg"
rm -f "$DMG"
hdiutil create -volname "StudyMate $VERSION" -srcfolder "$STAGE" -ov -format UDZO "$DMG"
echo "Done: $DMG ($(du -h "$DMG" | cut -f1))"
