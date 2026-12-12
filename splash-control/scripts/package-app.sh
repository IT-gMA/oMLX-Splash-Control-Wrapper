#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
icon_dir="$root/macos/SplashControl/Resources/AppIcon"
scratch="$root/.build/package"
bundle="$scratch/Splash-Control.app"
if [ -e "$bundle" ]; then
    printf '%s\n' "Bundle already exists at $bundle" >&2
    exit 2
fi
mkdir -p "$scratch"
module_cache="$scratch/clang"
mkdir -p "$module_cache"
export CLANG_MODULE_CACHE_PATH="$module_cache"
stage=$(mktemp -d "$scratch/.bundle.XXXXXX")
trap 'rm -rf "$stage"' EXIT
mkdir -p "$stage/Contents/MacOS" "$stage/Contents/Resources"
(cd "$icon_dir" && shasum -a 256 -c SHA256SUMS.txt >/dev/null)
cp "$icon_dir/SplashControl.icns" "$stage/Contents/Resources/SplashControl.icns"
swiftc -O -swift-version 6 -parse-as-library -module-name SplashControl \
    -target arm64-apple-macos14.0 -module-cache-path "$module_cache" \
    "$root"/macos/SplashControl/Sources/SplashControl/*.swift \
    -o "$stage/Contents/MacOS/SplashControl"
cat > "$stage/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleDevelopmentRegion</key><string>en</string>
  <key>CFBundleExecutable</key><string>SplashControl</string>
  <key>CFBundleIdentifier</key><string>local.splash-control.omlx</string>
  <key>CFBundleDisplayName</key><string>Splash Control</string>
  <key>CFBundleName</key><string>Splash Control</string>
  <key>CFBundleIconFile</key><string>SplashControl.icns</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>0.1.0</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>LSMinimumSystemVersion</key><string>14.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
PLIST
/usr/bin/plutil -lint "$stage/Contents/Info.plist"
/usr/bin/codesign --force --sign - "$stage"
/usr/bin/codesign --verify --strict "$stage"
mv "$stage" "$bundle"
printf '%s\n' "$bundle"
