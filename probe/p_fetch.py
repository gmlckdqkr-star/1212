"""2026-12-18: 고친 받기(gridlab/data/fetch.py)를 실제 GitHub에서 처음부터 끝까지 돌려 걸린 시간과 빈 종가 채움을 본다. 결과: probe/res_fetch.json"""
import json, os, sys, time, subprocess
sys.path.insert(0, os.getcwd())
t = time.time()
p = subprocess.run([sys.executable, "-m", "gridlab.data.fetch", "/tmp/raw"], capture_output=True, text=True)
lines = [l for l in p.stdout.splitlines() if "fetch" in l]
st = json.load(open("/tmp/raw/_status.json"))
out = dict(seconds=round(time.time() - t), rc=p.returncode, lines=lines, err_tail=p.stderr[-1500:],
           filled={k: v for k, v in st.items() if v.get("note")},
           failed={k: v.get("last_error") for k, v in st.items() if not v.get("ok")},
           last_obs={k: v.get("last_obs") for k, v in st.items() if k.startswith("yahoo:") and not any(c in k for c in "^=-")})
json.dump(out, open("probe/res_fetch.json", "w"), indent=1, ensure_ascii=False)
print(json.dumps({k: out[k] for k in ("seconds", "rc", "lines", "filled", "failed")}, indent=1, ensure_ascii=False))
