"""The review-ahead step: what projects the selected files contain, and which past site each one is.

`preview_sites` runs the very extraction a run would run (threaded, no LLM, nothing written) and groups
the parsed sheets by (company, site name); every group is matched against the company's existing sites
with the same `pipeline._pick_site` logic a run would use on its own — so a suggestion can never
disagree with what the run would have decided without a choice. `confirm_sites` stores the operator's
choices per file (`vr_report_files.site_overrides`, name_norm → site_id | "new") and the run obeys them;
override keys of sheets that changed since are ignored, so they can never break a run.
"""

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError
from app.features.documents.models import Document
from app.features.volume_report import pipeline, service
from app.features.volume_report.extraction.runner import extract_file
from app.features.volume_report.extraction.normalize import normalize_text
from app.features.volume_report.models import Company, Report, ReportFile, Site


async def preview_sites(db: AsyncSession, report: Report) -> dict:
    """Run extraction on every selected file and return the site names grouped per company, each with a
    suggested existing site (or none = suggest a new one). Reads nothing from the database."""
    service._require_editable(report)
    lexicon = await service.load_lexicon(db)
    files = (await db.execute(
        select(ReportFile).where(ReportFile.report_id == report.id).order_by(ReportFile.created_at))).scalars().all()
    companies = {c.id: c for c in (await db.execute(select(Company))).scalars()}
    entries: dict[tuple, dict] = {}
    failed: list[dict] = []
    company_sites: dict = {}
    for rfile in files:
        document = await db.get(Document, rfile.document_id) if rfile.document_id else None
        try:
            if document is None or document.project_id != report.project_id:
                raise ValueError("Source document is no longer available")
            path = service.resolve_document_path(document)
            extraction = await asyncio.to_thread(
                extract_file, path, lexicon, report.period_label, None, False, False, False, rfile.filename, False)
        except Exception as exc:
            failed.append({"file_id": str(rfile.id), "filename": rfile.filename, "error": str(exc)[:300]})
            continue
        if rfile.company_id not in company_sites:
            company_sites[rfile.company_id] = (await db.execute(
                select(Site).where(Site.company_id == rfile.company_id))).scalars().all()
        for sheet in extraction.sheets:
            if sheet.status != "ok" or not sheet.site_name_norm:
                continue
            key = (rfile.company_id, sheet.site_name_norm)
            entry = entries.get(key)
            if entry is None:
                site, method, score = pipeline.match_site(list(company_sites[rfile.company_id]), sheet.site_name_norm)
                suggestion = None
                if site is not None:
                    suggestion = {"site_id": str(site.id), "site_name": site.name, "method": method, "score": score}
                entry = {
                    "company_id": str(rfile.company_id), "company": companies[rfile.company_id].name,
                    "name": sheet.site_name, "name_norm": sheet.site_name_norm, "kind": sheet.site_kind_guess,
                    "suggestion": suggestion,
                    "override": next((str(r.site_overrides.get(sheet.site_name_norm)) for r in files
                                      if r.company_id == rfile.company_id and sheet.site_name_norm in (r.site_overrides or {})), None),
                    "sheets": [],
                }
                entries[key] = entry
            entry["sheets"].append({
                "file_id": str(rfile.id), "filename": rfile.filename, "sheet_name": sheet.sheet_name,
                "basis": sheet.basis, "rows": len(sheet.lines),
            })

    grouped: dict[str, dict] = {}
    for entry in entries.values():
        grouped.setdefault(entry["company_id"], {
            "company_id": entry["company_id"], "company": entry["company"], "entries": []})["entries"].append(entry)
    return {
        "report_id": str(report.id),
        "companies": sorted(grouped.values(), key=lambda c: c["company"]),
        "files_failed": failed,
    }


async def confirm_sites(db: AsyncSession, report: Report, items: list) -> dict:
    """Store the operator's mapping (name_norm → site_id | "new") on every file of the named company.
    Keys that a file's sheets never produce are ignored by the run, so blanket-writing is safe."""
    service._require_editable(report)
    validated: list[tuple] = []
    for item in items:
        value = "new"
        if item.site_id is not None:
            site = await db.get(Site, item.site_id)
            if site is None or site.company_id != item.company_id:
                raise BadRequestError("Site does not belong to the item's company")
            value = str(site.id)
        validated.append((item.company_id, normalize_text(item.name_norm), value))
    if not validated:
        raise BadRequestError("No site mappings supplied")
    changed = 0
    files = (await db.execute(
        select(ReportFile).where(ReportFile.report_id == report.id))).scalars().all()
    for rfile in files:
        overrides = dict(rfile.site_overrides or {})
        for company_id, name_norm, value in validated:
            if rfile.company_id == company_id:
                overrides[name_norm] = value
        if overrides != (rfile.site_overrides or {}):
            rfile.site_overrides = overrides
            changed += 1
    await db.commit()
    return {"files_updated": changed, "items": len(validated)}
