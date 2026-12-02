#!/usr/bin/env bash
set -euo pipefail

checks=$(cd -- "$(dirname -- "$0")" && pwd)
baseline=
navigation=0
if [[ $# == 1 && $1 == "--player-navigation" ]]; then
    navigation=1
elif [[ $# == 2 && $1 == "--compare-baseline" ]]; then
    baseline=$2
elif [[ $# != 0 ]]; then
    echo "Usage: $0 [--compare-baseline CardCover.swift | --player-navigation]" >&2
    exit 2
fi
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

# Prefer the newest installed iOS runtime; break ties using an ordinary iPhone model.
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
            pairs.append((tuple(map(int, version[1].split("-"))), ordinary, name.endswith("-Pro"), runtime, model))
if not pairs:
    sys.exit("No installed iPhone simulator and runtime")
*_, runtime, model = max(pairs)
print(model, runtime)
PY
)
read -r model runtime <<< "$pair"
echo "UIKit simulator: $model on $runtime"
device=$(xcrun simctl create "LiLiteCardCover-$$" "$model" "$runtime")
xcrun simctl boot "$device"

app="$temp/CardCoverTest.app"
mkdir -p "$app"
sdk=$(xcrun --sdk iphonesimulator --show-sdk-path)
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
xcrun simctl bootstatus "$device" -b
bundle=com.lilite.tests.cardcover
run_renderer() {
    local renderer=$1 expected=$2 result
    echo "Testing $renderer"
    local sources=("$renderer" "$checks/CardCoverSceneTests.swift")
    if [[ $navigation == 1 ]]; then
        local ui="$checks/../../ViewerCount152"
        sources+=(-D PLAYER_NAVIGATION "$ui/HomeNavigation.swift" "$ui/HomeButton.swift"
                  "$ui/OriginNavigation.swift" "$ui/OriginTransition.swift" "$ui/Checks/OriginNavigationChecks.swift"
                  "$ui/Checks/SwiftUIOriginChecks.swift" "$ui/Checks/ItemOriginChecks.swift"
                  "$ui/DockTransition.swift" "$ui/Checks/HomeButtonChecks.swift" "$ui/Checks/DockReturnChecks.swift")
    fi
    xcrun --sdk iphonesimulator swiftc -sdk "$sdk" -target "$(uname -m)-apple-ios17.0-simulator" \
        -parse-as-library -module-name CardCoverTest "${sources[@]}" \
        -o "$app/CardCoverTest"
    codesign --force --sign - "$app"
    xcrun simctl install "$device" "$app"
    xcrun simctl launch "$device" "$bundle"
    result="$(xcrun simctl get_app_container "$device" "$bundle" data)/tmp/card-cover-result"
    for ((i=0; i<90; i++)); do
        if [[ -f "$result" ]]; then
            cat "$result"
            echo
            grep -q "$expected" "$result"
            xcrun simctl uninstall "$device" "$bundle"
            return 0
        fi
        sleep 1
    done
    echo "Timed out waiting for UIKit card-cover tests" >&2
    return 1
}

if [[ -n "$baseline" ]]; then
    run_renderer "$baseline" '^FAIL: PLAYER_SURFACE_LUMINANCE_DIP '
fi
run_renderer "${CARD_COVER_RENDERER:-$checks/../CardCover.swift}" '^PASS:'
