# 바닥 확률 구별력 검증을 실제 순차 백테스트 사건(캐시의 work/bt_*)으로 한 번 돌린다. 기준: docs/bottom_skill_plan.md
import json, os, subprocess, sys, glob
print("files:", sorted(os.path.basename(f) for f in glob.glob("work/bt_*_F_part*.csv")), os.path.exists("work/calibration.json"))
sys.path.insert(0, "tools")
import bottom_skill as bs
r = bs.run("work", "probe/res_bskill.json")
print(json.dumps({k: v for k, v in r.items() if k != "rows"}, ensure_ascii=False, indent=1))
