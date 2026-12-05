"""Central indicator engine (فاز ۱: شفافیت و پایش).

Deterministic code over plain dicts the service feeds from queries — the LLM never computes a number, and every
consumer (the insights endpoint, the dashboard, the presentation, the phase-2 alert rules) must read the SAME
values from here. Two rules hold everywhere:

- Missing data is not zero: an indicator with a missing operand is None and its status is None (shown as «—»,
  never as a red light).
- Thresholds are parameters (`service.DEFAULT_THRESHOLDS` / `vr_settings.thresholds`), never hardcoded constants.
"""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

_ZERO = Decimal(0)
_RATIO_STEP = Decimal("0.01")
_PCT_STEP = Decimal("0.1")


def _number(value: Any) -> float | None:
    """Ratio/amount cell as a float for banding only (chart-coordinate rule); None stays None."""
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number else None  # NaN guard


def traffic_light(ratio: Any, red_below: float, yellow_below: float) -> str | None:
    """red | yellow | green | None. Bands: < red_below → red; < yellow_below → yellow; else green; missing → None."""
    number = _number(ratio)
    if number is None:
        return None
    if number < red_below:
        return "red"
    if number < yellow_below:
        return "yellow"
    return "green"


def margin_state(margin: Any) -> str | None:
    """Signed profit (EV − AC): red when negative, green otherwise, None when an operand is missing."""
    number = _number(margin)
    if number is None:
        return None
    return "red" if number < 0 else "green"


def _margin(pv_ev_ac: dict[str, Any]) -> str | None:
    """EV − AC as an exact string (the only cross-field sum this module makes); None unless both exist."""
    ev, ac = pv_ev_ac.get("ev"), pv_ev_ac.get("ac")
    try:
        return f"{(Decimal(str(ev)) - Decimal(str(ac))).quantize(_RATIO_STEP):f}" if ev is not None and ac is not None else None
    except (InvalidOperation, TypeError, ValueError):
        return None


def decorate_evm(evm: dict, thresholds: dict) -> dict:
    """Adds `spi_status`, `cpi_status`, `margin` and `margin_state` to every project, company total and the holding
    total of a `get_evm()` result (in place on copies of the entries, so the caller's dict is mutated cheaply)."""
    red_below, yellow_below = thresholds.get("cpi_red_below", 0.9), thresholds.get("cpi_yellow_below", 1.1)
    for level in (evm.get("actual", {}).get("holding"),):
        if level:
            level["spi_status"] = traffic_light(level.get("spi"), red_below, yellow_below)
            level["cpi_status"] = traffic_light(level.get("cpi"), red_below, yellow_below)
            level["margin"] = _margin(level)
            level["margin_state"] = margin_state(level["margin"])
    for company in evm.get("actual", {}).get("companies", []):
        for level in (company.get("total"), *company.get("projects", [])):
            if not level:
                continue
            level["spi_status"] = traffic_light(level.get("spi"), red_below, yellow_below)
            level["cpi_status"] = traffic_light(level.get("cpi"), red_below, yellow_below)
            level["margin"] = _margin(level)
            level["margin_state"] = margin_state(level["margin"])
    return evm


def forecast_errors(pairs: list[dict]) -> list[dict]:
    """Per-week signed error of the company forecast vs the realized actual, oldest first. Each pair carries
    {company_id, project, period_end, forecast, actual} with exact Decimal-able amounts. error% = (forecast − actual)
    ÷ actual × 100 — positive = the company forecast above what it achieved (خوش‌بین); an actual of zero yields no
    percentage (None) rather than an explosion, and the point stays in the list for counting."""
    out = []
    for pair in sorted(pairs, key=lambda p: (p["company_id"], p["project"], str(p["period_end"]))):
        forecast, actual = pair.get("forecast"), pair.get("actual")
        error = None
        if forecast is not None and actual is not None:
            try:
                forecast_d, actual_d = Decimal(str(forecast)), Decimal(str(actual))
                if actual_d != _ZERO:
                    error = float(((forecast_d - actual_d) / abs(actual_d) * 100).quantize(_PCT_STEP, rounding=ROUND_HALF_UP))
            except (InvalidOperation, TypeError, ValueError):
                error = None
        out.append({**pair, "error_pct": error})
    return out


def forecast_accuracy(errors: list[dict], alert_pct: float = 15.0, streak_weeks: int = 3) -> dict:
    """Per company over its weekly `forecast_errors` points: bias (mean signed error), MAE (mean |error|), and the
    consecutive-week streak of |error| beyond `alert_pct` counted backwards from the latest week («بایاس ۳ هفته
    پیاپی»). Weeks without a percentage (actual 0 / operand missing) break the streak but stay in `weeks`."""
    usable = [e["error_pct"] for e in errors if e["error_pct"] is not None]
    bias = round(sum(usable) / len(usable), 1) if usable else None
    mae = round(sum(abs(e) for e in usable) / len(usable), 1) if usable else None
    streak_kind = streak_count = None
    for point in reversed(errors):
        error = point["error_pct"]
        if error is None:
            break
        kind = "optimistic" if error >= 0 else "pessimistic"
        if abs(error) < alert_pct:
            break
        if streak_kind is None:
            streak_kind = kind
        elif streak_kind != kind:
            break
        streak_count = (streak_count or 0) + 1
        if streak_count >= streak_weeks:
            break
    if streak_count is not None and streak_count < streak_weeks:
        streak_kind, streak_count = None, None
    return {
        "weeks": len(errors),
        "weeks_measured": len(usable),
        "bias_pct": bias,
        "mae_pct": mae,
        "alert_streak_weeks": streak_count,
        "alert_streak_kind": streak_kind,
        "points": errors,
    }


def window_periods(period_ends: list[Any], weeks: int) -> set[str]:
    """The last `weeks` distinct period ends (as ISO strings) — the trends window."""
    ordered = sorted({str(p) for p in period_ends})
    return set(ordered[-weeks:])
