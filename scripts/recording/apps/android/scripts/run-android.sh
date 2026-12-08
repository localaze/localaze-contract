#!/usr/bin/env bash
# Builds the app, installs it on an emulator or device and launches it, then
# follows its Localaze log lines. Ctrl-C stops following.
#
#   scripts/run-android.sh <serial>      a serial from `adb devices`
set -euo pipefail
cd "$(dirname "$0")/.."
export ANDROID_SERIAL="${1:?usage: scripts/run-android.sh <serial>}"

./gradlew installDebug
adb shell am start -W -n com.example.coffeeshop/.MainActivity
adb logcat -v tag --pid="$(adb shell pidof -s com.example.coffeeshop)" -s Localaze
