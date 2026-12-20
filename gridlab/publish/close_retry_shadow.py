"""Shadow-only close retry routing. Never fetches or modifies an accepted snapshot."""
from datetime import datetime, timezone
from pathlib import Path
import re
from .close_health import _price, compare_close

BASIS = "unadjusted_regular_session"
DIGEST = re.compile(r"[0-9a-f]{64}")
TICKER = re.compile(r"[A-Z][A-Z0-9.-]{0,14}")


def _utc(value):
    when = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if when.utcoffset() is None:
        raise ValueError("timezone required")
    return when.astimezone(timezone.utc)


def route(event, expected, session_gate, code_changed, snapshot, receipt):
    """Caller supplies trusted session/code facts and a provenance-bound receipt."""
    if event != "schedule" or code_changed is not False:
        return "full"
    try:
        if (snapshot.get("ok") is not True or snapshot["asof"] != expected
                or _utc(snapshot["generated_at"]) < _utc(session_gate)):
            return "full"
        checks = snapshot["close_verification"]["tickers"]
        if not checks or any(
            not TICKER.fullmatch(t) or v.get("primary_date") != expected
            or v.get("status") in (None, "missing_primary", "primary_stale")
            for t, v in checks.items()
        ):
            return "full"
        if snapshot["close_verification"].get("ok") is True:
            return "schedules_only" if all(v.get("status") == "matched" for v in checks.values()) else "full"
        if (receipt["asof"] != expected or receipt["generated_at"] != snapshot["generated_at"]
                or not DIGEST.fullmatch(receipt["primary_input_sha256"])
                or receipt["basis"] != BASIS or receipt["source"] != "yahoo"
                or set(checks) != set(receipt["closes"])):
            return "full"
        for value in receipt["closes"].values():
            if not isinstance(value, str):
                return "full"
            _price(value)
        return "verify_shadow"
    except (AttributeError, KeyError, TypeError, ValueError, ArithmeticError):
        return "full"


def diagnose(snapshot, receipt, secondary_dir, freshly_received):
    """Caller must first get verify_shadow. Local derivative files only, no writes."""
    expected = snapshot["asof"]
    return {
        t: compare_close(Path(secondary_dir) / f"nasdaq_{t}.csv", expected, expected,
                         receipt["closes"][t], source_ok=t in freshly_received)
        for t in snapshot["close_verification"]["tickers"] if TICKER.fullmatch(t)
    }
