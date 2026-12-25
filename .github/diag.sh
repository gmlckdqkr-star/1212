#!/usr/bin/env bash
bash android/smoke.sh; R=$?
echo "=== RESULT $R"
adb logcat -d -b all 2>/dev/null | grep -E "app\.gridlab|am_kill|am_proc_died|am_low_memory|Force stopping|lowmemorykiller|has died" | cut -c1-260 | tail -60 | sed 's/^/LC /'
python3 - <<'P'
import base64,os
p='smoke_out/shot1.png'
if os.path.exists(p):
    from subprocess import run
    run(['convert',p,'-resize','40%','-quality','70','/tmp/s.jpg'])
    if os.path.exists('/tmp/s.jpg'):
        b=base64.b64encode(open('/tmp/s.jpg','rb').read()).decode()
        print('@@BEGIN shot1'); [print('@@'+b[i:i+400]) for i in range(0,len(b),400)]; print('@@END shot1')
P
exit $R
