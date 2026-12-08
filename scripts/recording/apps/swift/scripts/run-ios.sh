#!/usr/bin/env bash
# Builds the app, installs it on an iOS simulator and launches it, attached to
# its console. Ctrl-C stops it.
#
#   scripts/run-ios.sh <simulator id>      an id from `xcrun simctl list devices`
set -euo pipefail
cd "$(dirname "$0")/.."
device="${1:?usage: scripts/run-ios.sh <simulator id>}"

xcodegen generate --quiet
xcodebuild build -project CoffeeShop.xcodeproj -scheme CoffeeShop \
  -destination "id=$device" -derivedDataPath build
xcrun simctl install "$device" build/Build/Products/Debug-iphonesimulator/CoffeeShop.app
xcrun simctl launch --console-pty --terminate-running-process "$device" com.example.coffeeshop
