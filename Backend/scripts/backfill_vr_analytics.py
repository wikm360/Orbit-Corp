"""Backfill opt-in expense and line-price analytics for one volume report.

Dry run (default):
    python scripts/backfill_vr_analytics.py --report-id <UUID>

Write the two analytics side tables in one transaction:
    python scripts/backfill_vr_analytics.py --report-id <UUID> --apply

This does not update quantities, classifications, results, report status, or snapshots.
"""

import argparse
import asyncio
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.core.database import async_session_factory  # noqa: E402
from app.features.documents.models import Document  # noqa: E402
from app.features.volume_report import service  # noqa: E402
from app.features.volume_report.extraction.normalize import Lexicon  # noqa: E402
from app.features.volume_report.extraction.runner import extract_file  # noqa: E402
from app.features.volume_report.models import LinePrice, Report, ReportFile  # noqa: E402


async def _table_names(db) -> set[str]:
    def inspect_tables(sync_conn):
        from sqlalchemy import inspect

        return set(inspect(sync_conn).get_table_names())

    async with db.bind.connect() as conn:
        return await conn.run_sync(inspect_tables)


async def _prepare(db, report_id: uuid.UUID):
    report = await db.get(Report, report_id)
    if report is None:
        raise ValueError(f"Report {report_id} was not found")
    files = (await db.execute(
        select(ReportFile).where(ReportFile.report_id == report_id).order_by(ReportFile.created_at)
    )).scalars().all()
    if not files:
        raise ValueError("This report has no source files")

    prepared = []
    lexicon = Lexicon([])  # Expense and line-price parsers do not use learned quantity rules.
    for rfile in files:
        document = await db.get(Document, rfile.document_id) if rfile.document_id else None
        if document is None or document.project_id != report.project_id:
            raise ValueError(f"Source document is unavailable for {rfile.filename}; no data was written")
        path = service.resolve_document_path(document)
        extraction = await asyncio.to_thread(
            extract_file,
            path,
            lexicon,
            report.period_label,
            None,
            rfile.kind == "monthly_plan" or rfile.forecast_for != "auto",
            rfile.kind == "monthly_pv",
            file_name=rfile.filename,
            with_analytics=True,
        )
        prepared.append((rfile, extraction))
    return report, prepared


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--report-id", required=True, type=uuid.UUID, help="process exactly one report")
    parser.add_argument("--apply", action="store_true", help="write analytics side tables (default: dry run)")
    args = parser.parse_args()

    async with async_session_factory() as db:
        tables = await _table_names(db)
        required = {"vr_expense_rows", "vr_line_prices"}
        if not required.issubset(tables):
            missing = ", ".join(sorted(required - tables))
            raise RuntimeError(f"Analytics tables are missing ({missing}); apply the analytics migration first")

        report, prepared = await _prepare(db, args.report_id)
        total_expenses = total_prices = 0
        for rfile, extraction in prepared:
            expense_count = sum(
                len(section.machines) if section.kind == "machine" else len(section.items)
                for sheet in extraction.expenses for section in sheet.sections
            )
            price_count = sum(len(sheet.rows) for sheet in extraction.line_prices)
            total_expenses += expense_count
            total_prices += price_count
            print(
                f"{rfile.filename}: expense sheets={len(extraction.expenses)}, "
                f"expense detail rows={expense_count}, price sheets={len(extraction.line_prices)}, "
                f"price rows={price_count}"
            )

        print(f"Report {report.id}: {len(prepared)} files; {total_expenses} expense details; {total_prices} price rows")
        if not args.apply:
            print("Dry run — database unchanged. Re-run with --apply to replace only this report's analytics side rows.")
            return 0

        try:
            for rfile, extraction in prepared:
                await service.store_analytics_extraction(db, report, rfile, extraction, record_activity=False)
            await db.commit()
        except Exception:
            await db.rollback()
            raise
        print("Done. Analytics side tables were replaced in one transaction.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except Exception as exc:  # noqa: BLE001 - provide a concise CLI failure with a non-zero exit status.
        print(f"Backfill failed: {exc}", file=sys.stderr)
        sys.exit(1)
