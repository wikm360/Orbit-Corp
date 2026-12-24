"""Layer 2: the bounded verification agent. The model may only pick codes its own tool calls returned; a pick is applied
(flagged, never confirmed) only when high-confidence AND an intact spoken word agrees with the title."""

import json
from collections import Counter
from types import SimpleNamespace as NS

from app.features.daily_expenses import agent, extraction
from app.features.daily_expenses.matching import UnresolvedPayee

PEOPLE = [
    ("204030", "محمد محسن بیگی - صادق دولت کردستانی"),
    ("205205", "محمدحسین ضیاءالدینی دشتخاکی - محمدرضا دولت کردستانی"),
    ("200201", "صادق دولت کردستانی"),
    ("203411", "ابوذر عبدی"),
]
HOLDERS = {"204030", "205205"}


class Reader:
    async def person_expense_moeins(self, codes):
        return {c: Counter({"111751": 7, "111720": 3}) for c in codes}

    async def recent_projects(self, codes):
        return {c: [("661285", "زرند-سیریز", 12)] for c in codes}


def toolbox(projects=None):
    return agent.Toolbox(people=PEOPLE, holders=HOLDERS, projects=projects or [("661285", "زرند-سیریز"), ("661279", "چنگوله")],
                         reader=Reader(), moein_titles={"111751": "لوازم و مواد مصرفی"})


class Script:
    """Scripted model: each call returns the next step (a dict → JSON); records what it was asked."""

    def __init__(self, steps):
        self.steps, self.seen = list(steps), []

    async def complete(self, messages, tools=None, tool_choice="auto", response_format=None):
        self.seen.append(messages[-1]["content"])
        step = self.steps.pop(0)
        return {"content": step if isinstance(step, str) else json.dumps(step, ensure_ascii=False), "tool_calls": [], "usage": {}}


def entry(**kw):
    base = dict(entry_no=1, payee_name="ضء د نی کردستانی", payee_norm="ضء د نی کردستانی", project_name=None, project_norm="",
                project_code=None, suggested_project_code=None, suggested_project_name=None, source_text="فاکتور خوراکی",
                category_text="خوراکی", level4_code=None, matched_name=None, match_source="unmatched", confirmed=False,
                suggested_level4_code=None, suggested_name=None, flags=["person_unmatched"])
    base.update(kw)
    return NS(**base)


async def emit(level, message, detail=None):
    emit.log.append((level, message))


emit.log = []


def use(monkeypatch, script):
    monkeypatch.setattr(extraction, "get_expense_llm_provider", lambda: script)


async def test_the_real_garbled_name_is_resolved_through_the_search_tool(monkeypatch):
    script = Script([
        {"action": "search_people", "query": "ضء د نی کردستانی"},
        {"action": "person_profile", "code": "205205"},
        {"action": "final", "code": "205205", "confidence": "high", "reason": "«ضء د نی» ≈ «ضیاءالدینی»؛ تنخواه‌دار"},
    ])
    use(monkeypatch, script)
    e = entry()
    counts = await agent.run_agent([UnresolvedPayee(e.payee_norm, e.payee_name, [e])], [e], toolbox(), emit)
    assert counts == {"applied": 1, "suggested": 0, "none": 0}
    assert (e.level4_code, e.match_source, e.confirmed) == ("205205", "agent", False)  # applied but NEVER confirmed
    assert "agent_match" in e.flags and "person_unmatched" not in e.flags
    first_result = json.loads(script.seen[1].split("نتیجه‌ی ابزار: ", 1)[1])  # seen[0] is the task itself
    assert {r["code"] for r in first_result["results"]} == {"204030", "205205", "200201"}  # the 7-of-7000 narrowing, ≤10 rows
    assert "usual_expense_moeins" in script.seen[2]  # the profile tool answered


async def test_a_code_the_tools_never_returned_is_discarded(monkeypatch):
    use(monkeypatch, Script([{"action": "search_people", "query": "کردستانی"},
                             {"action": "final", "code": "999999", "confidence": "high", "reason": "حدس"}]))
    e = entry()
    counts = await agent.run_agent([UnresolvedPayee(e.payee_norm, e.payee_name, [e])], [e], toolbox(), emit)
    assert counts["none"] == 1 and e.level4_code is None and "agent_match" not in e.flags


async def test_without_an_intact_spoken_word_or_with_medium_confidence_it_is_only_a_suggestion(monkeypatch):
    # medium confidence → suggestion
    use(monkeypatch, Script([{"action": "search_people", "query": "کردستانی"}, {"action": "final", "code": "205205", "confidence": "medium", "reason": "؟"}]))
    e = entry()
    assert (await agent.run_agent([UnresolvedPayee(e.payee_norm, e.payee_name, [e])], [e], toolbox(), emit))["suggested"] == 1
    assert e.level4_code is None and e.suggested_level4_code == "205205" and "agent_suggestion" in e.flags
    # high confidence but NO intact word of the speech is in the title (a confident hallucination) → still only a suggestion
    use(monkeypatch, Script([{"action": "search_people", "query": "دولت کردستانی"}, {"action": "final", "code": "205205", "confidence": "high", "reason": "؟"}]))
    e2 = entry(payee_name="ض ء د ن ی", payee_norm="ض ء د ن ی")
    assert (await agent.run_agent([UnresolvedPayee(e2.payee_norm, e2.payee_name, [e2])], [e2], toolbox(), emit))["suggested"] == 1
    assert e2.level4_code is None


async def test_round_budget_forces_a_final_answer(monkeypatch):
    script = Script([{"action": "search_people", "query": "کردستانی"}] * 4 + [{"action": "final", "code": None, "confidence": "low", "reason": "نامشخص"}])
    use(monkeypatch, script)
    e = entry()
    counts = await agent.run_agent([UnresolvedPayee(e.payee_norm, e.payee_name, [e])], [e], toolbox(), emit)
    assert counts["none"] == 1 and not script.steps  # exactly max_rounds tool calls + the forced final, nothing more
    assert "action=final" in script.seen[-1]


async def test_garbage_from_the_model_is_not_an_error(monkeypatch):
    use(monkeypatch, Script(["این JSON نیست"]))
    e = entry()
    counts = await agent.run_agent([UnresolvedPayee(e.payee_norm, e.payee_name, [e])], [e], toolbox(), emit)
    assert counts["none"] == 1 and e.level4_code is None


async def test_unresolved_project_is_searched_and_applied(monkeypatch):
    use(monkeypatch, Script([{"action": "search_projects", "query": "زرنسریز"},
                             {"action": "final", "code": "661285", "confidence": "high", "reason": "زرند-سیریز"}]))
    e = entry(payee_name="ابوذر عبدی", payee_norm="ابوذر عبدی", level4_code="203411", flags=["project_no_code"],
              project_name="زرنسریز زرند سیریز", project_norm="زرنسریز زرند سیریز")
    counts = await agent.run_agent([], [e], toolbox(), emit)
    assert counts["applied"] == 1 and e.project_code == "661285" and "project_agent" in e.flags and "project_no_code" not in e.flags


async def test_item_cap_is_enforced(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "de_agent_max_items", 1)
    script = Script([{"action": "final", "code": None, "confidence": "low", "reason": "-"}] * 2)
    use(monkeypatch, script)
    entries = [entry(payee_norm="الف", payee_name="الف"), entry(entry_no=2, payee_norm="ب", payee_name="ب")]
    units = [UnresolvedPayee(e.payee_norm, e.payee_name, [e]) for e in entries]
    await agent.run_agent(units, entries, toolbox(), emit)
    assert len(script.steps) == 1  # only ONE item was examined
