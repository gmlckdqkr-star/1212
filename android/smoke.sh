#!/usr/bin/env bash
# 가상 휴대폰에서 앱을 깔고 켜 본다. 잠금 화면이 뜨고, 틀린 코드를 넣으면 "맞지 않습니다"가 나와야 통과.
# (진짜 초대 코드는 여기서 절대 쓰지 않는다.)
set -uo pipefail
PKG=app.gridlab.viewer
OUT=smoke_out; mkdir -p "$OUT"

dump() {  # $1 = 이름. 화면에 보이는 글자를 뽑아 저장
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1
  adb exec-out cat /sdcard/ui.xml > "$OUT/$1.xml" 2>/dev/null
  python3 - "$OUT/$1.xml" <<'PY' > "$OUT/$1.txt" 2>/dev/null || true
import re, sys
s = open(sys.argv[1], encoding='utf-8', errors='replace').read()
for m in re.finditer(r'<node [^>]*>', s):
    n = m.group(0)
    t = re.search(r' text="([^"]*)"', n); c = re.search(r' class="([^"]*)"', n); b = re.search(r' bounds="([^"]*)"', n)
    if (t and t.group(1)) or (c and 'EditText' in c.group(1)):
        print((c.group(1) if c else ''), (b.group(1) if b else ''), (t.group(1) if t else ''), sep='\t')
PY
}

adb install -r etf-app.apk || { echo "설치 실패"; exit 1; }
# 알림 허락 창이 화면을 가리지 않게 미리 허락해 둔다(실제 폰에서는 처음 켤 때 한 번 묻는다)
adb shell pm grant "$PKG" android.permission.POST_NOTIFICATIONS 2>/dev/null || true
adb shell am start -W -n "$PKG/.MainActivity" || { echo "실행 실패"; exit 1; }
sleep 30
adb exec-out screencap -p > "$OUT/shot1.png"
dump ui1; sleep 3; dump ui1
echo "--- 화면 1 ---"; cut -c1-160 "$OUT/ui1.txt" | head -20

# 입력 칸을 눌러 틀린 코드를 넣어 본다
XY="$(awk -F'\t' '/EditText/ {print $2; exit}' "$OUT/ui1.txt" | python3 -c "
import re,sys
m = re.findall(r'\d+', sys.stdin.read())
print((int(m[0])+int(m[2]))//2, (int(m[1])+int(m[3]))//2) if len(m) >= 4 else print('')")"
if [ -n "$XY" ]; then
  adb shell input tap $XY; sleep 2
  adb shell input text "9-TEST-FAIL"; sleep 1
  adb shell input keyevent 66
  sleep 20
  adb exec-out screencap -p > "$OUT/shot2.png"
  dump ui2
  echo "--- 화면 2 ---"; cut -c1-160 "$OUT/ui2.txt" | head -20
fi

adb logcat -d > "$OUT/logcat_all.txt" 2>/dev/null
grep -E "AndroidRuntime|FATAL EXCEPTION|chromium" "$OUT/logcat_all.txt" | tail -80 > "$OUT/log.txt"
grep -A20 "FATAL EXCEPTION" "$OUT/logcat_all.txt" | head -40   # 앱이 죽었으면 원인을 실행 기록에 바로 보이게
rm -f "$OUT/logcat_all.txt"
PID="$(adb shell pidof "$PKG" | tr -d '\r')"
FOCUS="$(adb shell dumpsys window | grep -E 'mCurrentFocus' | tr -d '\r')"
echo "pid=$PID"; echo "$FOCUS"

# 시장 알림: 확인 예약이 걸렸는지, 바로 한 번 돌려서 휴대폰 알림이 뜨는지
JOBS="$(adb shell dumpsys jobscheduler | tr -d '\r' | grep -c "$PKG/.AlertCheck")"
echo "예약된 알림 확인 작업: $JOBS"
adb shell cmd jobscheduler run -f "$PKG" 1; sleep 20
adb shell dumpsys notification --noredact | tr -d '\r' > "$OUT/notif.txt" 2>/dev/null
NOTIF="$(grep -c "pkg=$PKG" "$OUT/notif.txt")"
echo "띄운 알림: $NOTIF"; grep -E "android.title=|android.bigText=" "$OUT/notif.txt" | head -6
# 같은 알림을 다시 띄우지 않는지: 한 번 더 돌려도 알림 수가 그대로여야 한다
N1="$(grep -c "android.title=String (" "$OUT/notif.txt")"
adb shell cmd jobscheduler run -f "$PKG" 1; sleep 20
N2="$(adb shell dumpsys notification --noredact | tr -d '\r' | grep -c "android.title=String (")"
echo "두 번째 확인 뒤 알림 수: $N1 -> $N2"
# 앱은 7일 안에 생긴 알림만 띄운다(AlertCheck.MAX_AGE_MS). 오래 켜져 있는 알림만 남은 날에 앱 탓으로 실패하지 않게 같은 기준으로 센다(2026-12-30)
LIVE="$(curl -s https://gmlckdqkr-star.github.io/1212/data/alerts.json | python3 -c "
import datetime as d, json, sys
j = json.load(sys.stdin); day = lambda x: d.date.fromisoformat(str(x)[:10])
print(sum((day(j['asof']) - day(a['since'])).days <= 7 for a in j.get('active', [])))" 2>/dev/null || echo 0)"
echo "7일 안에 생겨 켜져 있는 알림 수(자료 파일): $LIVE"

fail=0
[ "$JOBS" -ge 1 ] || { echo "실패: 알림 확인 작업이 예약되지 않았습니다"; fail=1; }
if [ "$LIVE" -ge 1 ]; then
  [ "$NOTIF" -ge 1 ] || { echo "실패: 켜진 알림이 있는데 휴대폰 알림이 뜨지 않았습니다"; fail=1; }
  [ "$N2" -le "$N1" ] || { echo "실패: 같은 알림을 다시 띄웠습니다"; fail=1; }
fi
[ -n "$PID" ] || { echo "실패: 앱이 꺼져 있습니다"; fail=1; }
grep -A2 "FATAL EXCEPTION" "$OUT/log.txt" | grep -q "Process: $PKG" && { echo "실패: 앱 오류 기록이 있습니다"; fail=1; }   # 시험 도구(UiAutomation)가 죽은 것은 앱 오류가 아님
grep -q "초대 코드를 넣어 주세요" "$OUT/ui1.txt" || { echo "실패: 잠금 화면 글자를 찾지 못했습니다"; fail=1; }
if [ -n "$XY" ]; then
  grep -q "코드가 맞지 않습니다" "$OUT/ui2.txt" || { echo "실패: 틀린 코드에 대한 안내가 나오지 않았습니다"; fail=1; }
else
  echo "실패: 입력 칸을 찾지 못했습니다"; fail=1
fi
{ echo "pid=$PID"; echo "$FOCUS"; echo "fail=$fail"; } > "$OUT/result.txt"
exit $fail
