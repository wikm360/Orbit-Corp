"""Person / project / expense-moein resolution for the extracted invoices.

Reuses the daily-payments machinery as-is (its `rahkaran.match_person` ladder, evidence search, LLM shortlist
suggestion and `project_match` ladder) and the SAME shared memory tables (`dp_person_aliases`, `dp_project_codes`),
so everything accountants confirm in one module helps the other. Operates on any object with the `DeEntry` attributes.
Rules carried over: names never reach logs/SQL, the model only proposes (never auto-applied), project resolution is
never blocking.
"""

import re
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.text_normalization import norm_key
from app.features.daily_payments import project_match, rahkaran
from app.features.daily_payments.models import DpProjectCode
from app.features.daily_payments.service import EVIDENCE_DOMINANCE_FACTOR, EVIDENCE_MIN_TOP_HITS, seed_project_codes

from . import skeleton
from .models import DeExpenseMoein

Emit = Callable[..., Awaitable[None]]


def _drop(flags: list[str], *names: str) -> list[str]:
    return [f for f in flags if f not in names]


def _apply_person(group: list[Any], code: str, title: str, source: str, confirmed: bool, flags_add: list[str]) -> None:
    for e in group:
        e.level4_code, e.matched_name, e.match_source, e.confirmed = code, title, source, confirmed
        e.suggested_level4_code = e.suggested_name = None
        e.flags = sorted(set(_drop(list(e.flags or []), "person_unmatched")) | set(flags_add))


@dataclass
class UnresolvedPayee:
    """A spoken payee no deterministic rung could settle — the work-list of the agent (layer 2)."""

    norm: str
    raw: str
    group: list[Any]
    pool: list[rahkaran.DlCandidate] = field(default_factory=list)  # plausible accounts found on the way


async def resolve_payees(
    entries: list[Any],
    candidates: list[rahkaran.DlCandidate],
    aliases: dict[str, rahkaran.DlCandidate],
    emit: Emit,
    *,
    titles: dict[str, str] | None = None,
    tanhoh: set[str] | None = None,
    defer_llm: bool = False,
) -> list[UnresolvedPayee]:
    """Ladder per DISTINCT payee name:
    alias / exact → the model's pick from the known-holders list (validated against the real titles) → fuzzy single →
    consonant-skeleton chain (unique, or unique among petty-cash holders) → voucher evidence → model shortlist proposal.
    With `defer_llm` the last rung is skipped and the still-unresolved payees are returned for the agent instead."""
    settings = get_settings()
    titles = titles or {}
    tanhoh = tanhoh or set()
    by_title = {c.title_norm: c for c in candidates}
    groups: dict[str, list[Any]] = {}
    for e in entries:
        if not e.payee_norm:
            e.flags = sorted(set(e.flags or []) | {"payee_missing", "person_unmatched"})
            e.match_source = "unmatched"
            continue
        groups.setdefault(e.payee_norm, []).append(e)

    unresolved: list[UnresolvedPayee] = []
    llm_requests: list[tuple[list[Any], tuple[str, str, list[rahkaran.DlCandidate]]]] = []
    for norm, group in groups.items():
        raw = group[0].payee_name or norm
        outcome = rahkaran.match_person(raw, norm, candidates, aliases)
        if outcome.level4_code and outcome.source in ("alias", "exact"):
            _apply_person(group, outcome.level4_code, outcome.matched_name or "", outcome.source, True, [])
            await emit("info", f"«{raw}»: تطبیق {outcome.source} → {outcome.level4_code}")
            continue
        listed = by_title.get(norm_key(titles.get(norm, "")))
        if listed is not None:
            _apply_person(group, listed.dl_code, listed.dl_title, "list", False, ["list_match"])
            await emit("info", f"«{raw}»: مدل از فهرست تنخواه‌دارها انتخاب کرد → {listed.dl_code}؛ تأیید شما لازم است")
            continue
        if outcome.level4_code:
            _apply_person(group, outcome.level4_code, outcome.matched_name or "", outcome.source, False,
                          ["fuzzy_match"] if outcome.fuzzy else [])
            await emit("info", f"«{raw}»: تطبیق {outcome.source} ({outcome.reason or '-'}) → {outcome.level4_code}")
            continue

        chain = [c for c in candidates if skeleton.chain_match(raw, c.dl_title)]
        if len(chain) > 1 and tanhoh:
            chain = [c for c in chain if c.dl_code in tanhoh] or chain
        if len(chain) == 1:
            _apply_person(group, chain[0].dl_code, chain[0].dl_title, "skeleton", False, ["skeleton_match"])
            await emit("info", f"«{raw}»: تطبیق اسکلت حروف → {chain[0].dl_code}؛ تأیید شما لازم است")
            continue

        pool: list[tuple[rahkaran.DlCandidate, int]] = [(c, 0) for c, _reason in outcome.ambiguous]
        evidence = await rahkaran.evidence_search(raw)
        passing = [(c, h) for c, h in evidence if rahkaran.fuzzy_reason(norm, c)]
        picked: tuple[rahkaran.DlCandidate, int] | None = None
        if len(passing) == 1:
            picked = passing[0]
        elif passing:
            pool = passing
        if picked is None and pool:
            ev_map = {c.dl_code: h for c, h in evidence}
            counted = sorted(((c, ev_map.get(c.dl_code, h)) for c, h in pool), key=lambda item: -item[1])
            positive = [(c, h) for c, h in counted if h > 0]
            dominant = len(positive) > 1 and positive[0][1] >= max(EVIDENCE_MIN_TOP_HITS, EVIDENCE_DOMINANCE_FACTOR * positive[1][1])
            if len(positive) == 1 or dominant:
                picked = positive[0]
        if picked is not None:
            candidate, hits = picked
            _apply_person(group, candidate.dl_code, candidate.dl_title, "evidence", False, ["evidence_match"])
            await emit("info", f"«{raw}»: تطبیق با شواهد سند ({hits} سند) → {candidate.dl_code}؛ تأیید شما لازم است")
            continue

        for e in group:
            e.level4_code = e.matched_name = None
            e.match_source = "unmatched"
            e.confirmed = False
            e.flags = sorted(set(e.flags or []) | {"person_unmatched"})
        await emit("warn", f"«{raw}»: تطبیق خودکار نداشت")
        ranked = [c for c, _h in sorted(passing or pool, key=lambda item: -item[1])]
        shortlist = (ranked + [c for c in chain if c not in ranked]
                     + [c for c in rahkaran.fuzzy_candidates(norm, candidates) if c not in ranked and c not in chain])[:10]
        if defer_llm:
            unresolved.append(UnresolvedPayee(norm, raw, group, shortlist))
        elif settings.dp_llm_assist_enabled:
            llm_requests.append((group, (raw, norm, shortlist)))

    if llm_requests:
        answers = await rahkaran.llm_suggest_many([req for _g, req in llm_requests])
        for (group, (raw, _n, _s)), suggestion in zip(llm_requests, answers):
            if not suggestion:
                continue
            for e in group:
                e.suggested_level4_code, e.suggested_name = suggestion
                e.flags = sorted(set(e.flags or []) | {"llm_match"})
            await emit("info", f"پیشنهاد هوش برای «{raw}»: {suggestion[0]} (نیازمند تأیید شما)")
    return unresolved


# Words that say WHAT KIND of seller it is / how to address them — never part of the account's identity.
_VENDOR_NOISE = frozenset(
    "و فروشگاه مغازه فروشنده شرکت مجموعه نمایندگی خانم آقای آقا جناب حاج حاجی دکتر مهندس سرکار سید".split()
)
VENDOR_EVIDENCE_MIN_HITS = 3  # payments to the account that quote the shop's words
VENDOR_EVIDENCE_DOMINANCE = 3  # …and the winner must beat the runner-up by this factor


def vendor_tokens(text: str) -> list[str]:
    """Identity words of a spoken shop («سبزی خرد کنی، خانم نجف آبادی» → سبزی خرد کنی نجف آبادی)."""
    return [t for t in norm_key(text).split() if t not in _VENDOR_NOISE]


def cover_match(tokens: list[str], candidates: list[rahkaran.DlCandidate]) -> list[rahkaran.DlCandidate]:
    """Accounts whose title (owner name AND the shop descriptor in parentheses) contains EVERY spoken identity word.
    A spoken pair may be one written word («خرد کنی» ↔ «خردکنی») and vice-versa. ≥2 words are required, so a lone
    common word never selects an account; ties are returned together (the caller treats them as ambiguous)."""
    if len(tokens) < 2:
        return []
    found: list[rahkaran.DlCandidate] = []
    for c in candidates:
        have = c.tokens | c.bigrams
        i = covered = 0
        ok = True
        while i < len(tokens):
            if tokens[i] in have:
                i += 1
            elif i + 1 < len(tokens) and tokens[i] + tokens[i + 1] in have:
                i += 2
            else:
                ok = False
                break
            covered += 1
        if ok and covered >= 2:
            found.append(c)
    return found


async def resolve_vendors(
    entries: list[Any],
    candidates: list[rahkaran.DlCandidate],
    aliases: dict[str, rahkaran.DlCandidate],
    emit: Emit,
    *,
    reader: Any = None,
    exclude_codes: set[str] | None = None,
) -> None:
    """The shop / invoice stamp the user spoke → its Rahkaran account (level 5 of the DEBIT line, ahead of the payee).
    Ladder per DISTINCT spoken shop (no model call):
      1. confirmed alias / exact title (also the part before/after «،», without «فروشگاه»/«خانم»… words)  → applied
      2. single fuzzy title hit                                                                            → applied, flagged
      3. every identity word found in ONE title incl. its parenthetical shop descriptor                    → applied, flagged
      4. payments in the ledger that quote the shop's words («به نام X ( نمایندگی زمزم و بهنوش )»)         → applied, flagged
    Nothing found → `vendor_unmatched` (not blocking): the payee stays level 5 exactly as before. Names that are not in
    Rahkaran at all (a real case: «شرکت بهنوش ایران») must stay unmatched — a wrong account is worse than none."""
    exclude = set(exclude_codes or ())
    groups: dict[str, list[Any]] = {}
    for e in entries:
        e.vendor_code = e.vendor_matched_name = None
        e.flags = _drop(list(e.flags or []), "vendor_unmatched", "vendor_fuzzy_match", "vendor_evidence_match")
        raw = (e.vendor or "").strip()
        norm = norm_key(raw)
        if norm:
            groups.setdefault(norm, []).append(e)
    for norm, group in groups.items():
        raw = (group[0].vendor or "").strip()
        parts = [p.strip() for p in re.split(r"[،,;؛]", raw) if p.strip()]
        spoken = [raw, *(p for p in parts if p != raw)]
        variants: list[tuple[str, str]] = []
        for text in spoken:
            core = " ".join(vendor_tokens(text))
            for cand in (norm_key(text), core):
                if cand and (text, cand) not in variants:
                    variants.append((text, cand))
        outcome = rahkaran.MatchOutcome()
        for variant_raw, variant_norm in variants:
            outcome = rahkaran.match_person(variant_raw, variant_norm, candidates, aliases)
            if outcome.level4_code:
                break
        code, title, flag, how = outcome.level4_code, outcome.matched_name, ("vendor_fuzzy_match" if outcome.fuzzy else None), outcome.source
        if not code:
            tokens = vendor_tokens(raw)
            covered = cover_match(tokens, candidates)
            if len(covered) == 1:
                code, title, flag, how = covered[0].dl_code, covered[0].dl_title, "vendor_fuzzy_match", "title"
        if not code and reader is not None:
            hit = await _vendor_from_payments(reader, vendor_tokens(raw), candidates, exclude)
            if hit:
                code, title, flag, how = hit[0], hit[1], "vendor_evidence_match", "evidence"
        if code:
            for e in group:
                e.vendor_code, e.vendor_matched_name = code, title
                if flag:
                    e.flags = sorted(set(e.flags or []) | {flag})
            await emit("info", f"فروشنده «{raw}»: تطبیق {how} → {code}" + ("؛ تأیید شما لازم است" if flag else ""))
        else:
            for e in group:
                e.flags = sorted(set(e.flags or []) | {"vendor_unmatched"})
            await emit("warn", f"فروشنده «{raw}» در راهکاران پیدا نشد؛ سطح ۵ از «در وجه» می‌آید")


async def _vendor_from_payments(
    reader: Any, tokens: list[str], candidates: list[rahkaran.DlCandidate], exclude: set[str]
) -> tuple[str, str] | None:
    """Accounts that were PAID with a description quoting the shop's words. Needs ≥2 identity words and a clear winner."""
    if len(tokens) < 2:
        return None
    by_code = {c.dl_code: c for c in candidates}
    rows = await reader.vendor_payment_evidence(tokens[:3])
    ranked = sorted(((code, hits) for code, hits in rows if code in by_code and code not in exclude), key=lambda r: -r[1])
    if not ranked or ranked[0][1] < VENDOR_EVIDENCE_MIN_HITS:
        return None
    if len(ranked) > 1 and ranked[0][1] < VENDOR_EVIDENCE_DOMINANCE * ranked[1][1]:
        return None
    return ranked[0][0], by_code[ranked[0][0]].dl_title


def apply_display_names(entries: list[Any], display_by_code: dict[str, str]) -> None:
    """A petty-cash holder is written the way the accountants write them after « = » («کریمی-شهابی»), not as spoken."""
    for e in entries:
        name = display_by_code.get(e.level4_code or "")
        if name:
            e.payee_name = name


async def resolve_projects(
    session: AsyncSession,
    entries: list[Any],
    default_project_name: str | None,
    reader: rahkaran.RahkaranReader,
    emit: Emit,
) -> None:
    """Spoken project (else the batch default) → level-4 code of the debit line. Same ladder as daily payments."""
    await seed_project_codes(session)  # the shared mapping is seeded lazily by whichever module touches it first
    await session.flush()
    mapping_rows = (await session.execute(select(DpProjectCode))).scalars().all()
    project_codes = {r.project_name_norm: r.code for r in mapping_rows if r.enabled}
    existing = {r.project_name_norm for r in mapping_rows}
    names: dict[str, str] = {}
    for e in entries:
        raw = (e.project_name or default_project_name or "").strip()
        e.project_name = e.project_name or (raw or None)
        e.project_norm = norm_key(raw)
        if e.project_norm and e.project_norm not in project_codes:
            names.setdefault(e.project_norm, raw)

    outcomes: dict[str, project_match.ProjectMatch] = {}
    registered = dict(project_codes)
    centers: list[rahkaran.DlCandidate] | None = None
    for norm, raw in names.items():
        match = project_match.fuzzy_mapping_match(raw, registered)
        stage = "نگاشت ثبت‌شده"
        if match.status == "none":
            stage = "راهکاران"
            if centers is None:
                centers = await reader.project_centers()
            match = project_match.search_centers(raw, centers)
            if match.needs_activity:
                activity = await reader.project_recent_activity([c.code for c in match.candidates])
                match = project_match.apply_activity(match, activity)
        outcomes[norm] = match
        if match.resolved:
            project_codes[norm] = match.code or ""
            await emit("info", f"پروژه «{raw}»: {stage} → {match.code} «{match.title}»")
            if norm not in existing:
                session.add(DpProjectCode(project_name_norm=norm, code=match.code or "", source="auto", matched_title=(match.title or "")[:500]))
                existing.add(norm)
        else:
            await emit("warn", f"پروژه «{raw}» حل نشد ({match.status}) — سطح ۴ خالی می‌ماند")

    for e in entries:
        flags = _drop(list(e.flags or []), "project_no_code", "project_ambiguous", "project_suggested",
                      "project_fuzzy", "project_found")
        e.project_candidates = []
        if e.project_code:  # explicitly set (manual) — keep
            pass
        elif e.project_norm and e.project_norm in project_codes:
            e.project_code = project_codes[e.project_norm]
            outcome = outcomes.get(e.project_norm)
            if outcome and outcome.resolved:
                flags.append("project_found" if outcome.status == "found" else ("project_fuzzy" if outcome.score < 1.0 else ""))
        else:
            e.project_code = None
            flags.append("project_no_code")
            outcome = outcomes.get(e.project_norm)
            if outcome:
                if outcome.status == "ambiguous":
                    flags.append("project_ambiguous")
                elif outcome.status == "suggested":
                    flags.append("project_suggested")
                e.project_candidates = [c.as_dict() for c in outcome.candidates]
        e.flags = sorted({f for f in flags if f})


async def suggest_projects_from_history(entries: list[Any], reader: Any, emit: Emit) -> None:
    """No project spoken and no batch default: propose where the person has been working (never applied)."""
    need = [e for e in entries if not e.project_code and e.level4_code]
    if not need:
        return
    recent = await reader.recent_projects(sorted({e.level4_code for e in need}))
    for e in need:
        projects = recent.get(e.level4_code, [])
        if projects:
            code, title, hits = projects[0]
            e.suggested_project_code, e.suggested_project_name = code, title
            e.flags = sorted(set(e.flags or []) | {"project_suggested_from_history"})
    await emit("info", f"{sum(1 for e in need if e.suggested_project_code)} پیشنهاد پروژه از سابقه‌ی اشخاص")


async def classify_expenses(
    entries: list[Any],
    catalog: dict[str, DeExpenseMoein],
    aliases: dict[str, str],
    llm_codes: dict[int, tuple[str | None, str]],
    reader: Any,
    emit: Emit,
) -> None:
    """Expense moein per invoice: confirmed alias > model (high/medium, from the closed catalog) > the person's own
    history > weak model guess > unclassified (blocks the run: an empty moein would break the Rahkaran import)."""
    persons = sorted({e.level4_code for e in entries if e.level4_code})
    history: dict[str, Counter] = await reader.person_expense_moeins(persons) if persons else {}
    for e in entries:
        flags = _drop(list(e.flags or []), "expense_unclassified", "expense_low_confidence")
        llm_code, confidence = llm_codes.get(e.entry_no, (None, "low"))
        if llm_code and (llm_code not in catalog or not catalog[llm_code].enabled):
            llm_code = None  # the model may only pick from the closed catalog
        alias_code = aliases.get(norm_key(e.category_text or ""))
        past = [c for c, _n in history.get(e.level4_code or "", Counter()).most_common() if c in catalog and catalog[c].enabled]
        if alias_code and alias_code in catalog:
            e.expense_moein, e.expense_source = alias_code, "alias"
        elif llm_code and confidence in ("high", "medium"):
            e.expense_moein, e.expense_source = llm_code, "llm"
        elif past:
            e.expense_moein, e.expense_source = past[0], "history"
        elif llm_code:
            e.expense_moein, e.expense_source = llm_code, "llm"
            flags.append("expense_low_confidence")
        else:
            e.expense_moein, e.expense_source = None, None
            flags.append("expense_unclassified")
        e.flags = sorted(set(flags))
    classified = sum(1 for e in entries if e.expense_moein)
    await emit("info", f"دسته‌بندی هزینه: {classified} از {len(entries)} فاکتور تعیین شد")
