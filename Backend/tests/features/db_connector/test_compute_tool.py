"""Phase-4 tests: deterministic computation over stored results (compute_accounting_result).

No SQL Server, no LLM: the pure `computer` functions run on fixture rows, and the tool test stubs
`load_inspectable_result` while persisting through the real Postgres (log + result rows with TTL).
"""

import json
import uuid

import pytest

from app.core.config import get_settings
from app.core.dependencies import UserContext
from app.features.agent.tools.registry import build_default_registry
from app.features.auth.models import User, UserRole
from app.features.chat.models import Conversation, ConversationType
from app.features.db_connector import computer
from app.features.db_connector.computer import ComputeError, compute, diff, join


COLUMNS = ["contract_name", "debit", "credit", "party"]
ROWS = [
    ["پروژه الف", 1000, 200, "x"],
    ["پروژه الف", 500, 0, "y"],
    ["پروژه ب", 300, 100, "x"],
    ["پروژه ج", None, 50, "z"],
]


# ---------------------------------------------------------------- compute -------------------------------------------------

def test_group_and_aggregates_exact_ints():
    columns, rows, spec = compute(
        columns=COLUMNS, rows=ROWS, filter_expr="debit IS NOT NULL AND debit > 0",
        group_by=["contract_name"],
        aggregates=["sum(debit) AS total_debit", "sum(credit)", "count(*) AS n", "sum(debit) - sum(credit) AS net"],
    )
    assert columns == ["contract_name", "total_debit", "sum_credit", "n", "net"]
    assert rows == [["پروژه الف", 1500, 200, 2, 1300], ["پروژه ب", 300, 100, 1, 200]]
    assert "filter: debit IS NOT NULL AND debit > 0" in spec and "group_by: [contract_name]" in spec


def test_totals_without_group_by_and_distinct_with():
    _, rows, _ = compute(columns=COLUMNS, rows=ROWS, aggregates=["count(*) AS n", "sum(debit) AS total"])
    assert rows == [[4, 1800]]
    _, distinct, _ = compute(columns=COLUMNS, rows=ROWS, group_by=["party"])
    assert distinct == [["x"], ["y"], ["z"]]


def test_ratio_and_round_in_aggregates():
    _, rows, _ = compute(columns=COLUMNS, rows=ROWS, group_by=["contract_name"],
                         aggregates=["sum(debit) / nullif(sum(credit), 0) AS ratio", "round(sum(debit)/1000.0, 1) AS bd"])
    assert rows[0] == ["پروژه الف", 7.5, 1.5]
    assert rows[1] == ["پروژه ب", 3.0, 0.3]
    assert rows[2] == ["پروژه ج", None, None]  # nullif zero guard -> NULL, never an exception


def test_filter_and_derive_row_level():
    columns, rows, _ = compute(columns=COLUMNS, rows=ROWS, filter_expr="credit > 0", derive=["net = debit - credit"])
    assert columns[-1] == "net"
    assert rows[0][-1] == 800 and rows[2][-1] is None  # NULL propagates like SQL


def test_rial_sums_stay_exact():
    big = [["a", 67_301_397_588], ["b", 12_345_678_901]]
    _, rows, _ = compute(columns=["k", "amt"], rows=big, aggregates=["sum(amt) AS s"])
    assert rows[0][0] == 79_647_076_489  # no float artifacts


def test_like_filter_persian_and_case_insensitive():
    _, rows, _ = compute(columns=COLUMNS, rows=ROWS, filter_expr="contract_name LIKE N'%الف%'")
    assert len(rows) == 2
    _, rows2, _ = compute(columns=COLUMNS, rows=ROWS, filter_expr="contract_name LIKE N'%الف%'")
    assert len(rows2) == 2


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(derive=["x = sum(debit)"]),  # aggregates never in derive
        dict(filter_expr="debit +"),  # syntax
        dict(filter_expr="nope > 1"),
        dict(filter_expr="t.debit > 1"),  # qualified column
        dict(aggregates=["debit"]),  # bare column
        dict(aggregates=["debit + 1"]),  # no aggregate
        dict(derive=["debit - credit"]),  # derive needs a name
        dict(aggregates=["sum(sum(debit))"]),  # nesting
        dict(filter_expr="debit + 1"),  # filter must be boolean
    ],
)
def test_invalid_requests_raise_actionable_errors(kwargs):
    with pytest.raises(ComputeError):
        compute(columns=COLUMNS, rows=ROWS, **kwargs)


def test_join_and_diff():
    a_cols, a_rows = ["code", "amount"], [["p1", 100], ["p2", 200]]
    b_cols, b_rows = ["code", "paid"], [["p1", 90], ["p3", 5]]
    columns, joined, spec = join(columns_a=a_cols, rows_a=a_rows, columns_b=b_cols, rows_b=b_rows,
                                 on=["code"], take=None, how="inner")
    assert joined == [["p1", 100, 90]] and "matched 1/2" in spec
    _, left, _ = join(columns_a=a_cols, rows_a=a_rows, columns_b=b_cols, rows_b=b_rows, on=["code"], take=None, how="left")
    assert left == [["p1", 100, 90], ["p2", 200, None]]
    columns, diffs, spec = diff(columns_a=a_cols, rows_a=a_rows, columns_b=b_cols, rows_b=b_rows,
                                on=["code"], columns=["amount"], columns_second=["paid"])
    assert diffs[0] == ["p1", 100, 90, 10] and diffs[1][2] is None and "1 keys matched" in spec


# ---------------------------------------------------------------- registry / permissions ----------------------------------

@pytest.mark.asyncio
async def test_compute_tool_gated_like_other_accounting_tools(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "rahkaran_db_enabled", True)
    reg = build_default_registry()
    assert "compute_accounting_result" in [t.name for t in reg._tools.values()]
    monkeypatch.setattr(settings, "rahkaran_db_enabled", False)
    assert "compute_accounting_result" not in [t.name for t in build_default_registry()._tools.values()]

    monkeypatch.setattr(settings, "rahkaran_db_enabled", True)
    reg = build_default_registry()
    personal = Conversation(id=uuid.uuid4(), type=ConversationType.PERSONAL, created_by=uuid.uuid4(), title="t")
    group = Conversation(id=uuid.uuid4(), type=ConversationType.PROJECT_GROUP, project_id=uuid.uuid4(), title="g")

    def user(access=False):
        return User(id=uuid.uuid4(), email=f"{uuid.uuid4()}@example.com", hashed_password="pw",
                    role=UserRole.USER, accounting_access=access)

    offered = lambda u, conv: "compute_accounting_result" in [t["function"]["name"] for t in reg.to_openai_tools(UserContext(user=u), conv)]
    assert offered(user(True), personal) and not offered(user(False), personal) and not offered(user(True), group)
    denied = await reg.dispatch("compute_accounting_result", json.dumps({"result_id": str(uuid.uuid4())}),
                                db=None, context=UserContext(user=user(False)), conversation=personal)
    assert denied.text.startswith("Permission Denied")


# ---------------------------------------------------------------- end-to-end over stored rows -----------------------------

@pytest.mark.asyncio
async def test_compute_tool_produces_new_stored_result(db_session, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "rahkaran_db_enabled", True)

    source_id = str(uuid.uuid4())
    columns = ["project_name", "amount"]
    rows = [["پروژه الف", 1_500_000_000], ["پروژه الف", 500_000_000], ["پروژه ب", 300_000_000]]

    async def fake_load(db, *, context, result_id):
        assert result_id in {source_id}
        return columns, rows, None

    monkeypatch.setattr("app.features.agent.tools.accounting_tools.inspector.load_inspectable_result", fake_load)

    user = User(id=uuid.uuid4(), email=f"{uuid.uuid4()}@example.com", hashed_password="pw",
                role=UserRole.USER, accounting_access=True)
    db_session.add(user)
    conv = Conversation(id=uuid.uuid4(), type=ConversationType.PERSONAL, created_by=user.id, title="t")
    db_session.add(conv)
    await db_session.commit()

    reg = build_default_registry()
    result = await reg.dispatch(
        "compute_accounting_result",
        json.dumps({"result_id": source_id, "group_by": ["project_name"], "aggregates": ["sum(amount)", "count(*) AS n"]}),
        db=db_session, context=UserContext(user=user), conversation=conv,
    )
    assert "خطا" not in result.text[:100]
    assert len(result.artifacts) == 1
    artifact = result.artifacts[0]
    assert artifact["type"] == "sql_result"
    assert artifact["derived_from"] == [source_id]
    assert artifact["column_sums"] == {"sum_amount": 2_300_000_000}
    assert artifact["row_count"] == 2 and artifact["total_exact"] is True
    # The derived result is persisted like a query result: inspectable, pageable, markable as final.
    from sqlalchemy import select

    from app.features.db_connector.models import DbQueryLog, DbQueryResult

    log = (await db_session.execute(select(DbQueryLog).where(DbQueryLog.id == uuid.UUID(artifact["query_id"])))).scalar_one()
    assert log.sql_text is None and log.status.value == "ok" and "compute_accounting_result" in log.question
    stored = (await db_session.execute(select(DbQueryResult).where(DbQueryResult.query_log_id == log.id))).scalar_one()
    assert list(stored.columns) == ["project_name", "sum_amount", "n"]
    assert [list(r) for r in stored.rows] == [["پروژه الف", 2_000_000_000, 2], ["پروژه ب", 300_000_000, 1]]
    assert stored.total_rows == 2
    assert "2,000,000,000" in result.text and "پروژه الف" in result.text
