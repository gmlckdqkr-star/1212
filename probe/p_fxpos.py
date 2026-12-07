"""임시 점검: 실제 자료로 통화 가격 위치 계산. 합치기 전에 지운다."""
import json, os, sys
os.environ["GRIDLAB_DATA"] = "/tmp/pd"; os.environ["GRIDLAB_OUT"] = "/tmp/po"
sys.path.insert(0, os.getcwd())
from gridlab.data import fetch
st = fetch.fetch_all("/tmp/pd", ["fred", "bis"])
from gridlab.macro import fxpos
w = []; r = fxpos.build(w)
bad = {k: v for k, v in st.items() if not v.get("ok")}
json.dump(dict(reer=r, warn=w, failed=bad), open("probe/res_fxpos.json", "w"), ensure_ascii=False, default=float)
for p in (r or {}).get("pos", []):
    print(p.get("area"), p.get("score"), json.dumps(p.get("validation"), ensure_ascii=False)[:600])
