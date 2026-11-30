#!/usr/bin/env bash
set -euo pipefail

checks=$(cd -- "$(dirname -- "$0")" && pwd)
mode=${1:-}
if [[ $# -gt 1 || ( -n "$mode" && "$mode" != "--baseline" ) ]]; then
    echo "Usage: $0 [--baseline]" >&2
    exit 2
fi
renderer=${CARD_COVER_RENDERER:-$checks/../CardCover.swift}
temp=$(mktemp -d)
device=
cleanup() {
    if [[ -n "$device" ]]; then
        xcrun simctl shutdown "$device" >/dev/null 2>&1 || true
        xcrun simctl delete "$device" >/dev/null 2>&1 || true
    fi
    rm -rf -- "$temp"
}
trap cleanup EXIT

# Reuse an installed iPhone model/runtime pair, in a disposable simulator.
xcrun simctl list -j devices available > "$temp/devices.json"
pair=$(python3 - "$temp/devices.json" <<'PY'
import json, re, sys
with open(sys.argv[1]) as handle:
    inventory = json.load(handle)["devices"]
pairs = []
for runtime, devices in inventory.items():
    version = re.search(r"\.iOS-(\d+(?:-\d+)*)", runtime)
    if not version:
        continue
    for device in devices:
        model = device.get("deviceTypeIdentifier", "")
        name = model.rsplit(".", 1)[-1]
        if device.get("isAvailable") and name.startswith("iPhone"):
            ordinary = re.fullmatch(r"iPhone-\d+(?:-Pro(?:-Max)?)?", name) is not None
            pairs.append((ordinary, tuple(map(int, version[1].split("-"))), name.endswith("-Pro"), runtime, model))
if not pairs:
    sys.exit("No installed iPhone simulator and runtime")
*_, runtime, model = max(pairs)
print(model, runtime)
PY
)
read -r model runtime <<< "$pair"
device=$(xcrun simctl create "LiLiteCardCover-$$" "$model" "$runtime")
xcrun simctl boot "$device"

app="$temp/CardCoverTest.app"
mkdir -p "$app"
sdk=$(xcrun --sdk iphonesimulator --show-sdk-path)
xcrun --sdk iphonesimulator swiftc -sdk "$sdk" -target "$(uname -m)-apple-ios17.0-simulator" \
    -parse-as-library -module-name CardCoverTest "$renderer" "$checks/CardCoverSceneTests.swift" \
    -o "$app/CardCoverTest"
cat > "$app/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>com.lilite.tests.cardcover</string>
<key>CFBundleExecutable</key><string>CardCoverTest</string>
<key>CFBundleName</key><string>CardCoverTest</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleVersion</key><string>1</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
<key>MinimumOSVersion</key><string>17.0</string>
<key>CFBundleSupportedPlatforms</key><array><string>iPhoneSimulator</string></array>
<key>UIDeviceFamily</key><array><integer>1</integer></array>
<key>UILaunchScreen</key><dict/>
<key>UIApplicationSceneManifest</key><dict><key>UIApplicationSupportsMultipleScenes</key><false/>
<key>UISceneConfigurations</key><dict/></dict>
</dict></plist>
PLIST
codesign --force --sign - "$app"
xcrun simctl bootstatus "$device" -b
bundle=com.lilite.tests.cardcover
xcrun simctl install "$device" "$app"
xcrun simctl launch "$device" "$bundle"
result="$(xcrun simctl get_app_container "$device" "$bundle" data)/tmp/card-cover-result"
for ((i=0; i<90; i++)); do
    if [[ -f "$result" ]]; then
        cat "$result"
        echo
        if [[ "$mode" == "--baseline" ]]; then
            grep -q '^FAIL: HANDOFF_LUMINANCE_DIP ' "$result"
        else
            grep -q '^PASS:' "$result"
        fi
        exit
    fi
    sleep 1
done
echo "Timed out waiting for UIKit card-cover tests" >&2
exit 1
