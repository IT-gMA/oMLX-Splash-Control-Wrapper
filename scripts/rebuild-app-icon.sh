#!/bin/sh
set -eu

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
assets="$root/macos/SplashControl/Resources/AppIcon"
master="$assets/SplashControl-1024.png"
work=$(mktemp -d "$TMPDIR/splash-control-icon.XXXXXX")
trap 'rm -rf "$work"' EXIT HUP INT TERM
iconset="$work/SplashControl.iconset"
mkdir -p "$iconset"

resize() {
    /usr/bin/sips -z "$1" "$1" "$master" --out "$iconset/$2" >/dev/null
}

resize 16 icon_16x16.png
resize 32 icon_16x16@2x.png
resize 32 icon_32x32.png
resize 64 icon_32x32@2x.png
resize 128 icon_128x128.png
resize 256 icon_128x128@2x.png
resize 256 icon_256x256.png
resize 512 icon_256x256@2x.png
resize 512 icon_512x512.png
resize 1024 icon_512x512@2x.png

python3 - "$iconset" "$work/SplashControl.icns" <<'PY'
from pathlib import Path
import struct
import sys

iconset = Path(sys.argv[1])
output = Path(sys.argv[2])
entries = (
    (b"icp4", "icon_16x16.png"),
    (b"ic11", "icon_16x16@2x.png"),
    (b"icp5", "icon_32x32.png"),
    (b"ic12", "icon_32x32@2x.png"),
    (b"ic07", "icon_128x128.png"),
    (b"ic08", "icon_256x256.png"),
    (b"ic13", "icon_128x128@2x.png"),
    (b"ic09", "icon_512x512.png"),
    (b"ic14", "icon_256x256@2x.png"),
    (b"ic10", "icon_512x512@2x.png"),
)
payloads = []
for code, filename in entries:
    data = (iconset / filename).read_bytes()
    payloads.append((code, 8 + len(data), data))

toc_size = 8 + 8 * len(payloads)
file_size = 8 + toc_size + sum(length for _, length, _ in payloads)
with output.open("wb") as stream:
    stream.write(b"icns")
    stream.write(struct.pack(">i", file_size))
    stream.write(b"TOC ")
    stream.write(struct.pack(">i", toc_size))
    for code, length, _ in payloads:
        stream.write(code)
        stream.write(struct.pack(">i", length))
    for code, length, data in payloads:
        stream.write(code)
        stream.write(struct.pack(">i", length))
        stream.write(data)
PY

verify="$work/verified.iconset"
/usr/bin/iconutil --convert iconset --output "$verify" "$work/SplashControl.icns"
count=$(find "$verify" -maxdepth 1 -type f -name '*.png' | wc -l | tr -d ' ')
test "$count" -eq 10

rm -rf "$assets/SplashControl.iconset"
mv "$iconset" "$assets/SplashControl.iconset"
mv "$work/SplashControl.icns" "$assets/SplashControl.icns"
(
    cd "$assets"
    shasum -a 256 SplashControl-1024.png SplashControl.icns \
        SplashControl.iconset/*.png > SHA256SUMS.txt
    shasum -a 256 -c SHA256SUMS.txt >/dev/null
)
