"""Draft the operational-project ↔ Rahkaran-contract mapping (فاز ۰ of the analytics plan).

Reads the volume-report side from Postgres (vr_companies + vr_sites + the EVM project names) and the contract
centres from the Rahkaran `ai` layer (ai.cost_centers, is_contract = 66xxxx), then fuzzy-matches the names. The
output is a CSV draft for human confirmation — NEVER an automatic mapping: the real files show names drifting
(سهراب's EVM row is literally labelled «احداث پد شماره 4»), so a human must confirm each row before the analytics
layer trusts it.

    python scripts/draft_project_map.py -o data/an_project_map_draft.csv
    (needs DATABASE_URL + RAHKARAN_DB_PASSWORD / RAHKARAN_DB_HOST, RAHKARAN_DB_NAME)
"""

import argparse
import csv
import difflib
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import asyncio  # noqa: E402

from sqlalchemy import select  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.database import async_session_factory  # noqa: E402
from app.features.volume_report.models import Company, EvmRow, ReportFile, Site  # noqa: E402

_settings = get_settings()

_FILLER = re.compile(r"\b(پروژه|احداث|عملیات|اجرای|تکمیل|باقیمانده|باقی|مانده|محور|قطعه|باند دوم|باند|بهسازی|طرح|سامانه|شرکت|نصر)\b", re.I)


def tokens(name: str) -> set[str]:
    value = unicodedata.normalize("NFKC", name or "")
    value = value.replace("ي", "ی").replace("ك", "ک").replace("‌", " ")
    return {t for t in re.split(r"[^\wء-ی]+", value) if len(t) > 1 and not t.isdigit() or len(t) >= 2}


def clean(name: str) -> str:
    value = " ".join(tokens(name))
    return _FILLER.sub(" ", value).strip()


def best_match(name: str, contracts: list[tuple[str, str]]) -> tuple[str, str, float]:
    key = clean(name)
    best = ("", "", 0.0)
    for dl_code, cname in contracts:
        ckey = clean(cname)
        if not key or not ckey:
            continue
        ratio = difflib.SequenceMatcher(None, key, ckey).ratio()
        overlap = len(tokens(key) & tokens(ckey)) / max(len(tokens(key) | tokens(ckey)), 1)
        score = max(ratio, overlap * 1.1)
        if score > best[2]:
            best = (dl_code, cname, round(min(score, 1.0), 3))
    return best


async def operational_names(db) -> list[tuple[str, str, str, str]]:
    """(company, kind, name) for every site and every EVM project name ever seen."""
    companies = {c.id: c.name for c in (await db.execute(select(Company))).scalars().all()}
    rows: list[tuple[str, str, str, str]] = []
    sites = (await db.execute(select(Site))).scalars().all()
    for site in sites:
        rows.append((companies.get(site.company_id, "?"), "site", site.name, ""))
    evm = (await db.execute(
        select(ReportFile.company_id, EvmRow.project_name)
        .join(EvmRow, EvmRow.report_file_id == ReportFile.id)
        .where(EvmRow.is_total.is_(False), EvmRow.project_name.is_not(None))
        .distinct()
    )).all()
    seen: set = set()
    for company_id, name in evm:
        if (company_id, name) in seen or not name.strip():
            continue
        seen.add((company_id, name))
        rows.append((companies.get(company_id, "?"), "evm_project", name.strip(), ""))
    return rows


def load_contracts() -> list[tuple[str, str]]:
    import pymssql

    conn = pymssql.connect(
        _settings.rahkaran_db_host, user=_settings.rahkaran_db_user, password=_settings.rahkaran_db_password,
        database=_settings.rahkaran_db_name, port=str(_settings.rahkaran_db_port), charset="UTF-8", login_timeout=30,
    )
    cur = conn.cursor()
    cur.execute("SELECT dl_code, cost_center_name FROM ai.cost_centers WHERE is_contract = 1 ORDER BY dl_code")
    contracts = [(str(c), n.strip()) for c, n in cur.fetchall()]
    conn.close()
    return contracts


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("-o", "--output", default="data/an_project_map_draft.csv")
    parser.add_argument("--min-score", type=float, default=0.35, help="below this the row is marked needs_review")
    args = parser.parse_args()
    contracts = load_contracts()
    async with async_session_factory() as db:
        names = await operational_names(db)
    rows = []
    for company, kind, name, _ in sorted(names):
        dl_code, cname, score = best_match(name, contracts)
        rows.append({
            "company": company, "kind": kind, "name": name,
            "contract_dl_code": dl_code, "contract_name": cname, "score": score,
            "status": "auto" if score >= args.min_score else "needs_review", "confirmed": "",
        })
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    auto = sum(1 for r in rows if r["status"] == "auto")
    print(f"{len(rows)} operational names → {out} ({auto} auto candidates, {len(rows) - auto} need review)")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
