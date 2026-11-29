#!/bin/bash
# README の画像（docs/screenshots.png）を今の画面で撮り直す。画面の見た目を変えたら同じコミットで流す
# 架空の記録を入れたシミュレータで、起動画面・聞き取り中の画面・「ここまでの流れ」の3枚を撮って並べる
# 使い方: scripts/readme-image.sh [シミュレータ名（既定: iPhone 17 Pro）]
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
DEVICE_NAME="${1:-iPhone 17 Pro}"
BUNDLE_ID="com.minoruonda.handytranslator"
WORK="$(mktemp -d)"
trap 'rm -rf "${WORK}"' EXIT

cd "${PROJECT_DIR}"
xcodegen generate >/dev/null
xcodebuild -project HandyTranslator.xcodeproj -scheme HandyTranslator \
    -sdk iphonesimulator -destination 'generic/platform=iOS Simulator' \
    -derivedDataPath build/readme -configuration Debug CODE_SIGNING_ALLOWED=NO build -quiet
APP="${PROJECT_DIR}/build/readme/Build/Products/Debug-iphonesimulator/HandyTranslator.app"

DEVICE="$(xcrun simctl list devices available -j | python3 -c '
import json, sys
name = sys.argv[1]
for runtime in json.load(sys.stdin)["devices"].values():
    for d in runtime:
        if d["name"] == name:
            print(d["udid"]); sys.exit()
sys.exit(f"シミュレータが見つかりません: {name}")
' "${DEVICE_NAME}")"
WAS_BOOTED=0
xcrun simctl list devices | grep -q "${DEVICE}) (Booted)" && WAS_BOOTED=1
[ "${WAS_BOOTED}" = 1 ] || xcrun simctl boot "${DEVICE}"
xcrun simctl bootstatus "${DEVICE}" >/dev/null
xcrun simctl status_bar "${DEVICE}" override --time 9:41 --dataNetwork wifi --wifiBars 3 \
    --cellularMode active --cellularBars 4 --batteryState charged --batteryLevel 100

# 前回の記録や設定が写らないよう、入れ直してから架空の記録だけを置く
xcrun simctl uninstall "${DEVICE}" "${BUNDLE_ID}" || true
xcrun simctl install "${DEVICE}" "${APP}"
CONTAINER="$(xcrun simctl get_app_container "${DEVICE}" "${BUNDLE_ID}" data)"
uv run -q scripts/readme-image.py fixtures "${WORK}/fixtures" >/dev/null
mv "${WORK}/fixtures/replay.json" "${CONTAINER}/tmp/replay.json"
mkdir -p "${CONTAINER}/Documents"
cp "${WORK}"/fixtures/*.json "${CONTAINER}/Documents/"

shoot() {  # shoot <出力先> [環境変数=値 ...]
    local output="$1"; shift
    env "$@" xcrun simctl launch --terminate-running-process "${DEVICE}" "${BUNDLE_ID}" >/dev/null
    sleep 5  # 画面とシートの表示を待つ
    xcrun simctl io "${DEVICE}" screenshot --type=png "${output}" >/dev/null 2>&1
}
# 入れ直した直後の初回起動は描画が遅いので、一度起動しておく
xcrun simctl launch "${DEVICE}" "${BUNDLE_ID}" >/dev/null
sleep 8
REPLAY="SIMCTL_CHILD_HANDY_REPLAY=${CONTAINER}/tmp/replay.json"
shoot "${WORK}/1-records.png"
shoot "${WORK}/2-live.png" "${REPLAY}"
shoot "${WORK}/3-history.png" "${REPLAY}" SIMCTL_CHILD_HANDY_SHEET=history

xcrun simctl terminate "${DEVICE}" "${BUNDLE_ID}" || true
xcrun simctl status_bar "${DEVICE}" clear
[ "${WAS_BOOTED}" = 1 ] || xcrun simctl shutdown "${DEVICE}"

uv run -q scripts/readme-image.py compose docs/screenshots.png \
    "${WORK}/1-records.png" "${WORK}/2-live.png" "${WORK}/3-history.png"
