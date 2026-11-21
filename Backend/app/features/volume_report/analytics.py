"""Pure operational analytics over data the pipeline already stored (فاز ۱).

Everything here is deterministic code over pre-fetched dicts — the LLM never computes a number. Inputs are plain
rows shaped like the DB models so the service can feed them straight from queries and tests can build them by hand:

- results: {period_end, company, company_id, site, site_id, item, unit, basis, qty} rows of vr_results (site scope)
- evm:     {period_end, company, company_id, project, contract_amount, pv, ev, ev_net, ac, cpi, spi} actual vr_evm_rows
- income:  {period_end, company_id, site_id, income_total} actual vr_income_totals joined to their sheet's site
- files:   {company_id, company, filename, warnings, lines_total, lines_unmatched, open_questions, unconfirmed_sites}
- expenses:{company_id, company, site_id, site, section, cost, hours, statuses, headcount} rows of vr_expense_rows
"""

from collections import defaultdict
from decimal import Decimal

_ZERO = Decimal(0)


def achievement_rows(results: list[dict], previous: list[dict]) -> list[dict]:
    """Actual vs planned per (site, item) of one period, with the two anomalies we can prove from data:
    a plan copied unchanged from the previous period (`stale_plan`) and an item that dropped out of the report
    while planned (`missing_actual`). `previous` is the same shape for the immediately preceding report."""
    planned: dict[tuple, Decimal | None] = {}
    actual: dict[tuple, Decimal | None] = {}
    meta: dict[tuple, dict] = {}
    for row in results:
        key = (row["company_id"], row["site_id"], row["item"])
        meta[key] = {"company": row["company"], "site": row["site"], "item": row["item"], "unit": row["unit"]}
        if row["basis"] == "planned":
            planned[key] = row["qty"]
        else:
            actual[key] = row["qty"]
    previous_planned: dict[tuple, Decimal | None] = {}
    previous_actual: dict[tuple, Decimal | None] = {}
    for row in previous:
        key = (row["company_id"], row["site_id"], row["item"])
        if row["basis"] == "planned":
            previous_planned[key] = row["qty"]
        else:
            previous_actual[key] = row["qty"]
    out = []
    for key in sorted(set(planned) | set(actual), key=lambda k: (meta[k]["company"], meta[k]["site"], meta[k]["item"])):
        site_actual, site_planned = actual.get(key), planned.get(key)
        ach = None
        if site_actual is not None and site_planned not in (None, _ZERO):
            ach = float((site_actual / site_planned * 100).quantize(Decimal("0.1")))
        prior_plan = previous_planned.get(key)
        prior_actual = previous_actual.get(key)
        out.append({
            **meta[key],
            "actual": str(site_actual) if site_actual is not None else None,
            "planned": str(site_planned) if site_planned is not None else None,
            "ach_pct": ach,
            "stale_plan": bool(prior_plan is not None and site_planned is not None and prior_plan == site_planned and site_planned != _ZERO),
            "missing_actual": bool(site_actual is None and site_planned not in (None, _ZERO) and prior_actual is not None),
        })
    return out


def evm_series(rows: list[dict], period_incomes: dict[tuple, set[Decimal]] | None = None) -> list[dict]:
    """Weekly EVM series per (company, project), oldest first. `ev_is_period_income` marks rows whose EV equals one
    of that period's income totals — the semantic we measured in the real files (محورگستر/سیستان print the period's
    revenue as EV, not the cumulative one): consumers must not diff such series across weeks as if it were cumulative.
    `period_incomes` maps (period_end, company_id) → the set of that company's income totals in that period."""
    grouped: dict[tuple, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[(row["company_id"], row["company"], row["project"])].append(row)
    series = []
    for (company_id, company, project), points in sorted(grouped.items(), key=lambda kv: (kv[0][1], kv[0][2])):
        ordered = sorted(points, key=lambda r: r["period_end"])
        enriched = []
        for point in ordered:
            ev = point.get("ev")
            matches_income = None
            if ev is not None and period_incomes is not None:
                incomes = period_incomes.get((point["period_end"], company_id)) or set()
                matches_income = ev in incomes
            enriched.append({
                "period_end": str(point["period_end"]),
                "pv": str(point["pv"]) if point.get("pv") is not None else None,
                "ev": str(ev) if ev is not None else None,
                "ev_net": str(point["ev_net"]) if point.get("ev_net") is not None else None,
                "ac": str(point["ac"]) if point.get("ac") is not None else None,
                "cpi": float(point["cpi"]) if point.get("cpi") is not None else None,
                "spi": float(point["spi"]) if point.get("spi") is not None else None,
                "ev_is_period_income": matches_income,
            })
        series.append({"company": company, "project": project, "points": enriched})
    return series


def trust_rows(stats: list[dict]) -> list[dict]:
    """Per company: unmatched share, open questions, parse warnings, unconfirmed site kinds → a 0-100 score.
    Deductions: 40 × unmatched ratio, 4 per open question, 2 per warning, 3 per unconfirmed site (floored at 0)."""
    out = []
    for row in sorted(stats, key=lambda r: r["company"]):
        total = row.get("lines_total") or 0
        unmatched = row.get("lines_unmatched") or 0
        ratio = (unmatched / total) if total else 0.0
        score = 100.0
        score -= 40.0 * ratio
        score -= 4.0 * (row.get("open_questions") or 0)
        score -= 2.0 * (row.get("warnings") or 0)
        score -= 3.0 * (row.get("unconfirmed_sites") or 0)
        out.append({
            "company_id": str(row["company_id"]),
            "company": row["company"],
            "lines_total": total,
            "lines_unmatched": unmatched,
            "unmatched_pct": round(ratio * 100, 1),
            "open_questions": row.get("open_questions") or 0,
            "warnings": row.get("warnings") or 0,
            "unconfirmed_sites": row.get("unconfirmed_sites") or 0,
            "score": round(max(score, 0.0), 1),
        })
    return out


def expense_summary(rows: list[dict], value_by_site: dict[tuple, Decimal] | None = None) -> list[dict]:
    """Weekly cost per site from the expense sheets: month total, the sheet's own project/year totals, headcount,
    fleet status counts, and cost ÷ the site's period income (its earned value proxy) when one exists. Individual
    detail rows (name set) are never summed — only section totals (name None) and the three grand totals, so
    nothing counts twice."""
    grouped: dict[tuple, dict] = {}
    for row in rows:
        key = (row["company_id"], row["site_id"])
        entry = grouped.setdefault(key, {
            "company": row["company"], "company_id": str(row["company_id"]),
            "site": row["site"], "site_id": str(row["site_id"]) if row["site_id"] else None,
            "headcount": None, "cost_month": None, "cost_project_to_date": None, "cost_year_to_date": None,
            "machines": 0, "machines_active": 0, "machines_broken": 0, "fleet_hours": _ZERO, "cost": _ZERO,
        })
        is_detail = row.get("name") is not None
        if row["section"] == "machine" and is_detail:
            entry["machines"] += 1
            statuses = row.get("statuses") or {}
            if statuses.get("active") not in (None, 0):
                entry["machines_active"] += 1
            if statuses.get("broken") not in (None, 0):
                entry["machines_broken"] += 1
            if row.get("hours"):
                entry["fleet_hours"] = entry["fleet_hours"] + row["hours"]
        if row["section"] == "labor" and row.get("headcount") is not None:
            entry["headcount"] = int(row["headcount"])
        if not is_detail and row["section"] != "total" and row.get("cost") is not None:
            entry["cost"] = entry["cost"] + row["cost"]  # section-level جمع (ریال) rows (and the labor line) only
        if row["section"] == "total":
            if row.get("cost_kind") == "month" and row.get("cost") is not None:
                entry["cost_month"] = row["cost"]
            elif row.get("cost_kind") == "project_to_date" and row.get("cost") is not None:
                entry["cost_project_to_date"] = row["cost"]
            elif row.get("cost_kind") == "year_to_date" and row.get("cost") is not None:
                entry["cost_year_to_date"] = row["cost"]
    out = []
    for key in sorted(grouped, key=lambda k: (grouped[k]["company"], grouped[k]["site"] or "")):
        entry = grouped[key]
        cost_to_value = None
        value = (value_by_site or {}).get((key[0], key[1]))
        if value not in (None, _ZERO) and entry["cost_month"] not in (None, _ZERO):
            cost_to_value = float((entry["cost_month"] / value).quantize(Decimal("0.01")))
        out.append({
            **entry,
            "fleet_hours": float(entry["fleet_hours"]),
            "cost": float(entry["cost"]),
            "cost_month": float(entry["cost_month"]) if entry["cost_month"] is not None else None,
            "cost_project_to_date": float(entry["cost_project_to_date"]) if entry["cost_project_to_date"] is not None else None,
            "cost_year_to_date": float(entry["cost_year_to_date"]) if entry["cost_year_to_date"] is not None else None,
            "cost_to_value": cost_to_value,
        })
    return out
