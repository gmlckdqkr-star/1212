"""구리/금 비율의 옛 자료(월평균) 파일을 다시 만드는 도구. 평소 실행에는 쓰이지 않습니다.

출처(둘 다 공개 자료, ODC-PDDL):
  구리  IMF Primary Commodity Prices (USD/톤, 월평균)      github.com/datasets/commodity-prices
  금    World Bank Commodity Markets "Pink Sheet" (USD/온스, 월평균)   github.com/datasets/gold-prices
사용:  python tools/history_copper_gold.py commodity-prices.csv monthly.csv
"""
import os, sys
import pandas as pd

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "history", "copper_gold_monthly.csv")
LB_PER_TON = 2204.62

def main(copper_csv, gold_csv):
    c = pd.read_csv(copper_csv)[["Date", "Copper"]].dropna()
    c["month"] = c["Date"].str[:7]
    g = pd.read_csv(gold_csv); g["month"] = g["Date"].str[:7]
    d = c.merge(g, on="month")[["month", "Copper", "Price"]]
    d["copper_usd_lb"] = (d["Copper"] / LB_PER_TON).round(4)
    d["gold_usd_oz"] = d["Price"].round(2)
    d["ratio"] = (d["copper_usd_lb"] / d["gold_usd_oz"] * 1000).round(4)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("# 구리/금 비율 옛 자료(월평균). ratio = 구리(USD/파운드) / 금(USD/온스) x 1000\n")
        f.write("# 구리: IMF Primary Commodity Prices (github.com/datasets/commodity-prices, ODC-PDDL)\n")
        f.write("# 금: World Bank Pink Sheet (github.com/datasets/gold-prices, ODC-PDDL)\n")
        f.write("# 다시 만들기: python tools/history_copper_gold.py\n")
        d[["month", "copper_usd_lb", "gold_usd_oz", "ratio"]].to_csv(f, index=False)
    print(len(d), d["month"].iloc[0], d["month"].iloc[-1])

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
