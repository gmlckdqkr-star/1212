"""Explain cash actions without changing the traded price or model inputs."""
import math


def daily_cash_context(prior, close, row, fetch, observed):
    if not isinstance(fetch, dict) or fetch.get("ok") is not True or fetch.get("last_obs") != observed:
        return {"status": "unconfirmed"}
    if str(fetch.get("note", "")).startswith(observed + " 종가는 야후 마감 가격"):
        return {"status": "provisional"}
    try:
        dividend = float(row["Dividends"])
        capital = float(row.get("Capital Gains", 0))
        split = float(row["Stock Splits"])
        if not all(math.isfinite(x) for x in (prior, close, dividend, capital, split)):
            return {"status": "unconfirmed"}
        if min(prior, close) <= 0 or min(dividend, capital, split) < 0:
            return {"status": "unconfirmed"}
        if split:
            return {"status": "split"}
        cash = dividend + capital
        if not cash:
            return None
        return dict(status="cash", date=observed, per_share=round(cash, 6),
                    cash_inclusive_pct=round(((close + cash) / prior - 1) * 100, 3))
    except (KeyError, TypeError, ValueError, OverflowError):
        return {"status": "unconfirmed"}
