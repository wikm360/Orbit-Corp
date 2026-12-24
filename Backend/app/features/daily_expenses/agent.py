"""Layer 2 — a BOUNDED verification agent for the names the deterministic rungs could not settle.

When a spoken payee/project is still unresolved after alias → list → fuzzy → skeleton → evidence, the model may look
things up in Rahkaran with three READ-ONLY tools and then decide:
    search_people(query)  · person_profile(code) · search_projects(query)
Hard limits (same philosophy as the rest of the module — the model proposes, the code disposes):
  * it can only choose a code that one of its own tool calls returned (validated here; an invented code is discarded);
  * ≤ `DE_AGENT_MAX_ROUNDS` tool rounds per item, ≤ `DE_AGENT_MAX_ITEMS` items per batch, bounded concurrency, a wall-clock
    cap on every model call, all metered to the batch creator;
  * a pick is APPLIED (flagged `agent_match` / `project_agent`, never `confirmed`) only when the model is `high` AND an intact
    word the speaker actually said (≥4 letters) is a whole word of the chosen title — otherwise it is stored as a
    suggestion the user accepts with one click;
  * tools return ≤ 10 rows, names only inside job events / the DB, never in logs.
"""

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any

from app.core.config import get_settings
from app.core.text_normalization import norm_key

from . import extraction, skeleton
from .extraction import _json_object
from .matching import Emit, UnresolvedPayee, _apply_person

SYSTEM_PROMPT = """تو یک کارشناس راستی‌آزمایی در سیستم حسابداری هستی. کاربر نامی را (شخص یا پروژه) با صدا گفته و تشخیص گفتار آن را
خراب کرده (حرف جاافتاده، کلمه‌ی تکه‌تکه، املای اشتباه). تنها کار تو: پیدا کردن همان شخص/پروژه‌ی واقعی در حسابداری با ابزارها.
در هر نوبت فقط یک JSON بده (بدون هیچ متن دیگر):
  {"action": "search_people", "query": "..."}      جستجوی شخص/شرکت؛ از مطمئن‌ترین (سالم‌ترین) کلمه‌های گفته‌شده استفاده کن
  {"action": "person_profile", "code": "..."}      مشخصات یک شخص که قبلاً در نتیجه‌ی جستجو آمده: تنخواه‌دار؟ معین‌ها و پروژه‌های معمول
  {"action": "search_projects", "query": "..."}    جستجوی پروژه/مرکز هزینه
  {"action": "final", "code": "<کد یا null>", "confidence": "high|medium|low", "reason": "<یک جمله>"}
قواعد: چند جستجوی مختلف (کلمه‌ی دیگر، املای دیگر) مجاز است. کد final فقط باید یکی از کدهایی باشد که ابزار برگردانده؛ هرگز کدی از خودت
نساز. اگر هیچ نامزدی واضحاً همان نیست، code=null و confidence=low بده. فقط وقتی confidence=high بده که تلفظ گفته‌شده با عنوان
واقعاً هم‌خوان است (مثلاً «ضء د نی» ≈ «ضیاءالدینی») و نامزد دیگری هم‌اندازه محتمل نیست. تنخواه‌دار بودن یک شخص، به‌تنهایی دلیل کافی نیست."""


@dataclass
class AgentTask:
    kind: str  # person | project
    spoken: str
    context: str = ""


@dataclass
class AgentResult:
    code: str | None = None
    title: str | None = None
    confidence: str = "low"
    reason: str = ""
    rounds: int = 0


@dataclass
class Toolbox:
    """The agent's read-only view of Rahkaran (in-memory lists already fetched for the analysis + the bulk readers)."""

    people: list[tuple[str, str]]  # (dl code, title)
    holders: set[str]
    projects: list[tuple[str, str]]  # (66xxxx code, title)
    reader: Any
    moein_titles: dict[str, str] = field(default_factory=dict)
    seen_people: dict[str, str] = field(default_factory=dict)
    seen_projects: dict[str, str] = field(default_factory=dict)
    _asked: set = field(default_factory=set)

    async def call(self, action: str, args: dict) -> dict:
        key = (action, norm_key(str(args.get("query") or args.get("code") or "")))
        repeated = key in self._asked
        self._asked.add(key)
        output = await self._call(action, args)
        if repeated:
            output["note"] = "این درخواست قبلاً انجام شده بود و نتیجه‌ی تازه‌ای ندارد؛ کلمه‌ی دیگری جستجو کن یا final بده"
        return output

    async def _call(self, action: str, args: dict) -> dict:
        if action == "search_people":
            hits = skeleton.search(str(args.get("query") or ""), self.people, prefer=self.holders, limit=10)
            self.seen_people.update({h.code: h.title for h in hits})
            return {"results": [{"code": h.code, "title": h.title, "petty_cash_holder": h.code in self.holders} for h in hits]}
        if action == "search_projects":
            hits = skeleton.search(str(args.get("query") or ""), self.projects, limit=8, min_score=2, fuzzy=True)
            self.seen_projects.update({h.code: h.title for h in hits})
            return {"results": [{"code": h.code, "title": h.title} for h in hits]}
        if action == "person_profile":
            code = str(args.get("code") or "").strip()
            if code not in self.seen_people:
                return {"error": "این کد در نتیجه‌ی جستجوهای قبلی نبود؛ اول search_people بزن"}
            moeins = (await self.reader.person_expense_moeins([code])).get(code, {})
            projects = (await self.reader.recent_projects([code])).get(code, [])
            return {
                "title": self.seen_people[code],
                "petty_cash_holder": code in self.holders,
                "usual_expense_moeins": [{"code": c, "title": self.moein_titles.get(c, ""), "count": n} for c, n in moeins.most_common(3)],
                "recent_projects": [{"code": c, "title": t, "count": n} for c, t, n in projects[:3]],
            }
        return {"error": f"ابزار ناشناخته: {action}"}


def _compact(result: dict, limit: int = 3000) -> str:
    return json.dumps(result, ensure_ascii=False)[:limit]


async def run_task(task: AgentTask, toolbox: Toolbox, emit: Emit, *, max_rounds: int, timeout: int) -> AgentResult:
    provider = extraction.get_expense_llm_provider()
    kind_fa = "شخص" if task.kind == "person" else "پروژه"
    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"نوع: {kind_fa}\nنام گفته‌شده (با خطای تشخیص گفتار): «{task.spoken}»\nزمینه: {task.context or '—'}"},
    ]
    result = AgentResult()
    for round_no in range(1, max_rounds + 2):  # the last round is the forced «final»
        if round_no == max_rounds + 1:
            messages.append({"role": "user", "content": "سقف نوبت ابزار تمام شد؛ همین حالا action=final بده."})
        try:
            reply = await asyncio.wait_for(provider.complete(messages, response_format={"type": "json_object"}), timeout=timeout)
            step = _json_object(reply.get("content") or "")
        except Exception as exc:  # noqa: BLE001 - a failed agent step is just "no answer", never a failed analysis
            await emit("warn", f"agent «{task.spoken}»: پاسخ مدل نامعتبر/بدون زمان ({type(exc).__name__})")
            return result
        action = str(step.get("action") or "")
        result.rounds = round_no
        if action == "final":
            code = str(step.get("code") or "").strip() or None
            seen = toolbox.seen_people if task.kind == "person" else toolbox.seen_projects
            if code and code not in seen:
                await emit("warn", f"agent «{task.spoken}»: کدِ پیشنهادی در نتیجه‌ی ابزارها نبود و رد شد")
                code = None
            result.code, result.title = code, (seen.get(code) if code else None)
            result.confidence = str(step.get("confidence") or "low").lower()
            result.reason = str(step.get("reason") or "")[:300]
            return result
        if round_no == max_rounds + 1:
            return result
        output = await toolbox.call(action, step)
        await emit("info", f"agent «{task.spoken}»: {action}({str(step.get('query') or step.get('code') or '')[:40]}) → "
                           f"{len(output.get('results', [])) if 'results' in output else 'پروفایل'}")
        messages.append({"role": "assistant", "content": json.dumps(step, ensure_ascii=False)})
        messages.append({"role": "user", "content": "نتیجه‌ی ابزار: " + _compact(output)})
    return result


def _intact_word_agrees(spoken: str, title: str) -> bool:
    """A word the speaker actually said (≥4 letters, whole word) appears in the title — the guard against a confident hallucination."""
    title_words = set(norm_key(title).split())
    return any(len(w) >= 4 and w in title_words for w in norm_key(spoken).split())


def auto_applicable(result: AgentResult, spoken: str) -> bool:
    return bool(result.code and result.title and result.confidence == "high" and _intact_word_agrees(spoken, result.title))


def unresolved_projects(entries: list[Any]) -> dict[str, list[Any]]:
    """Spoken project names that stayed unresolved (distinct, with the entries that carry them)."""
    groups: dict[str, list[Any]] = {}
    for e in entries:
        if e.project_norm and not e.project_code and not e.suggested_project_code:
            groups.setdefault(e.project_norm, []).append(e)
    return groups


async def run_agent(
    payees: list[UnresolvedPayee], entries: list[Any], toolbox: Toolbox, emit: Emit
) -> dict[str, int]:
    """Runs the work-list (payees first), applies each decision per the policy above, returns counters for the job log."""
    settings = get_settings()
    projects = unresolved_projects(entries)
    work: list[tuple[str, str, list[Any], AgentTask]] = []
    for u in payees:
        first = u.group[0]
        context = " | ".join(x for x in (
            f"جمله: {first.source_text}" if first.source_text else "",
            f"پروژه: {first.project_name}" if first.project_name else "",
            f"نوع هزینه: {first.category_text}" if first.category_text else "",
        ) if x)
        work.append(("person", u.norm, u.group, AgentTask("person", u.raw, context)))
    for norm, group in projects.items():
        names = ", ".join(sorted({e.payee_name for e in group if e.payee_name}))[:120]
        work.append(("project", norm, group, AgentTask("project", group[0].project_name or norm, f"شخص: {names}" if names else "")))
    skipped = max(0, len(work) - settings.de_agent_max_items)
    work = work[: settings.de_agent_max_items]
    if skipped:
        await emit("warn", f"agent: سقف {settings.de_agent_max_items} مورد در هر سند؛ {skipped} مورد دیگر بررسی نشد")

    gate = asyncio.Semaphore(settings.de_agent_concurrency)

    async def one(item):
        async with gate:
            return await run_task(item[3], toolbox, emit, max_rounds=settings.de_agent_max_rounds,
                                  timeout=settings.de_llm_timeout_seconds)

    results = await asyncio.gather(*(one(item) for item in work))
    counts = {"applied": 0, "suggested": 0, "none": 0}
    for (kind, _norm, group, task), result in zip(work, results):
        if not result.code:
            counts["none"] += 1
            await emit("warn", f"agent «{task.spoken}»: نامزد قطعی پیدا نشد ({result.reason or 'بدون پاسخ'})")
            continue
        apply = auto_applicable(result, task.spoken)
        counts["applied" if apply else "suggested"] += 1
        note = f"{result.reason} [{result.confidence}]"
        if kind == "person":
            if apply:
                _apply_person(group, result.code, result.title or "", "agent", False, ["agent_match"])
            else:
                for e in group:
                    e.suggested_level4_code, e.suggested_name = result.code, result.title
                    e.flags = sorted(set(e.flags or []) | {"agent_suggestion"})
        else:
            for e in group:
                if apply:
                    e.project_code = result.code
                    e.flags = sorted((set(e.flags or []) - {"project_no_code", "project_ambiguous", "project_suggested"}) | {"project_agent"})
                else:
                    e.suggested_project_code, e.suggested_project_name = result.code, result.title
                    e.flags = sorted(set(e.flags or []) | {"project_agent_suggestion"})
        await emit("info", f"agent «{task.spoken}» → {result.code} ({'اعمال شد، تأیید شما لازم است' if apply else 'پیشنهاد'}): {note}",
                   {"kind": kind, "code": result.code, "rounds": result.rounds})
    return counts
