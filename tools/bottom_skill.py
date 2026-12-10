"""바닥 확률 구별력 검증 바로 돌리기 (본체는 gridlab/calib/bottom_skill.py, 기준은 docs/bottom_skill_plan.md).
    python tools/bottom_skill.py sim 300
    python tools/bottom_skill.py run work"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import runpy
sys.argv[0] = "gridlab.calib.bottom_skill"
runpy.run_module("gridlab.calib.bottom_skill", run_name="__main__")
