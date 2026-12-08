#!/usr/bin/env bash
# 갤럭시(안드로이드)용 앱 파일을 만든다. 서명 전 단계까지.
# 쓰는 것: 안드로이드 SDK의 기본 도구(aapt2, d8, zipalign)와 javac. 바깥 라이브러리 없음.
# 사용: VERSION_CODE=12 VERSION_NAME=1.0.12 bash android/build.sh  →  android/build/aligned.apk
set -euo pipefail
cd "$(dirname "$0")"

SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-}}"
[ -n "$SDK" ] && [ -d "$SDK" ] || { echo "안드로이드 SDK 위치(ANDROID_HOME)를 찾지 못했습니다." >&2; exit 1; }
BT="$(ls -d "$SDK"/build-tools/* | sort -V | tail -1)"
JAR="$SDK/platforms/android-${TARGET_SDK:-34}/android.jar"
[ -f "$JAR" ] || JAR="$(ls -d "$SDK"/platforms/android-*/android.jar | sort -V | tail -1)"
echo "build-tools: $BT"
echo "android.jar: $JAR"

MIN_SDK=24
TARGET_SDK="${TARGET_SDK:-34}"
VC="${VERSION_CODE:-1}"
VN="${VERSION_NAME:-1.0.$VC}"
OUT=build
rm -rf "$OUT"; mkdir -p "$OUT/gen" "$OUT/classes" "$OUT/dex"

"$BT/aapt2" compile --dir res -o "$OUT/res.zip"
"$BT/aapt2" link -o "$OUT/base.apk" -I "$JAR" --manifest AndroidManifest.xml \
  --java "$OUT/gen" --min-sdk-version "$MIN_SDK" --target-sdk-version "$TARGET_SDK" \
  --version-code "$VC" --version-name "$VN" "$OUT/res.zip"

find src "$OUT/gen" -name '*.java' > "$OUT/sources.txt"
javac -encoding UTF-8 -source 8 -target 8 -Xlint:-options \
  -bootclasspath "$JAR" -classpath "$JAR" -d "$OUT/classes" @"$OUT/sources.txt"

find "$OUT/classes" -name '*.class' > "$OUT/classes.txt"
"$BT/d8" --release --min-api "$MIN_SDK" --lib "$JAR" --output "$OUT/dex" @"$OUT/classes.txt"

( cd "$OUT/dex" && zip -q -j ../base.apk classes.dex )
"$BT/zipalign" -f -p 4 "$OUT/base.apk" "$OUT/aligned.apk"
ls -l "$OUT/aligned.apk"
