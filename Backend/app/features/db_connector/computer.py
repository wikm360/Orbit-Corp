"""Deterministic computation over stored accounting results (phase 4 of the answer-quality plan).

The model can already re-run SQL, but derived answers (totals per group, ratios, joins between two
results) cost a new LLM generation and a new SQL Server round-trip. This module computes them in
Python over the rows already stored in `db_query_results` - fully deterministic, no SQL generation,
exact Rial arithmetic (values are coerced to Decimal, never summed as floats).

The model writes small expressions (filter / derive / aggregates / join-diff keys) that are parsed
with the SAME sqlglot T-SQL parser used by the SQL validator and checked against a whitelist of
nodes, so an expression can never smuggle syntax past this layer.
"""

import re
from decimal import Decimal, InvalidOperation

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from app.features.db_connector.inspector import page_text


class ComputeError(ValueError):
    """The request is not computable; the message is written for the model (actionable, short)."""


# ------------------------------------------------------------------ expressions -------------------------------------------

_ARITH = (exp.Add, exp.Sub, exp.Mul, exp.Div)
_COMPARISONS = (exp.EQ, exp.NEQ, exp.GT, exp.GTE, exp.LT, exp.LTE)
_SCALAR_FUNCS = {"ABS", "ROUND", "COALESCE", "ISNULL"}  # row-level functions (by name, T-SQL)
_AGG_NODES = (exp.Sum, exp.Count, exp.Avg, exp.Min, exp.Max)
_MAX_GROUP_KEYS = 6
_MAX_ITEMS = 12


def _parse_expr(text: str, *, what: str) -> exp.Expression:
    if not text or not text.strip():
        raise ComputeError(f"{what} expression is empty.")
    if len(text) > 1000:
        raise ComputeError(f"{what} expression is too long (max 1000 chars).")
    try:
        tree = sqlglot.parse_one(text, read="tsql")
    except SqlglotError as exc:
        raise ComputeError(f"{what} expression does not parse as T-SQL: {str(exc).splitlines()[0][:200]}") from exc
    if tree is None:
        raise ComputeError(f"{what} expression is empty.")
    return tree


def _children(node: exp.Expression) -> list[exp.Expression]:
    kids = []
    for attr in ("this", "expression"):
        value = getattr(node, attr, None)
        if isinstance(value, exp.Expression):
            kids.append(value)
    for value in getattr(node, "expressions", None) or []:
        if isinstance(value, exp.Expression):
            kids.append(value)
    return kids


def _check_expr(node: exp.Expression, columns: set[str], *, inside_agg: bool = False, agg_output: bool = False) -> None:
    """Whitelist walk: columns of this result, literals, arithmetic/comparison/logic, LIKE, IS NULL,
    a few scalar functions, and aggregate functions (only inside an `aggregates` item, never nested).
    `agg_output` marks an aggregates item (bare columns are meaningless there); `inside_agg` marks
    walking within an aggregate's argument."""
    if isinstance(node, exp.Column):
        if node.table:
            raise ComputeError(f"Column '{node.sql()}' must not be qualified - this result has a single table; use '{node.name}'.")
        if node.name not in columns:
            raise ComputeError(f"Unknown column '{node.name}'. Columns of this result: {', '.join(sorted(columns))}")
        if agg_output and not inside_agg:
            raise ComputeError("A bare column in an aggregates item is not allowed - aggregate it (sum/avg/min/max/count) or use group_by.")
        return
    if isinstance(node, (exp.Literal, exp.National, exp.Boolean, exp.Null, exp.Paren, exp.Neg, exp.Not,
                         *_ARITH, *_COMPARISONS, exp.And, exp.Or, exp.Is, exp.Like,
                         exp.Abs, exp.Round, exp.Coalesce, exp.Nullif)):
        for child in _children(node):
            _check_expr(child, columns, inside_agg=inside_agg, agg_output=agg_output)
        return
    if isinstance(node, exp.Alias):
        raise ComputeError("Alias 'AS' is only allowed directly in an `aggregates` item, not nested inside it.")
    if isinstance(node, exp.Count):
        if isinstance(node.this, exp.Star):
            return
        inner = node.this.this if isinstance(node.this, exp.Distinct) else node.this
        _check_expr(inner, columns, inside_agg=True, agg_output=agg_output)
        return
    if isinstance(node, _AGG_NODES):
        if inside_agg:
            raise ComputeError("Nested aggregates are not allowed.")
        if not agg_output:
            raise ComputeError("Aggregates are only allowed in `aggregates` items, not in filter or derive.")
        _check_expr(node.this, columns, inside_agg=True, agg_output=agg_output)
        return
    if isinstance(node, exp.Anonymous) and str(node.this).upper() in _SCALAR_FUNCS:
        for child in _children(node):
            _check_expr(child, columns, inside_agg=inside_agg, agg_output=agg_output)
        return
    raise ComputeError(
        f"'{node.sql()[:80]}' is not supported here. Allowed: column names, numbers/strings, + - * /, comparisons, "
        "AND/OR/NOT, LIKE, IS [NOT] NULL, ABS/ROUND/COALESCE/ISNULL/NULLIF and sum/count/avg/min/max(column)."
    )


def _to_num(value) -> Decimal | None:
    """Numeric coercion at the Decimal boundary: ints stay exact, floats go through their literal form
    (JSON rows of Rial amounts are ints in practice), text/bool are not numeric."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        try:
            return Decimal(str(value))
        except InvalidOperation:
            return None
    return None


def _number(value):
    """Decimal -> the JSON-safe number the executor would have produced (int when integral)."""
    if value is None:
        return None
    if isinstance(value, int):
        return value
    return int(value) if value == value.to_integral_value() else float(value)


def _like_regex(pattern: str):
    # Translate SQL LIKE to regex per character: % -> .* , _ -> . , everything else escaped.
    translated = "".join(".*" if ch == "%" else "." if ch == "_" else re.escape(ch) for ch in pattern)
    return re.compile(f"^{translated}$", re.IGNORECASE)


def eval_expr(node: exp.Expression, row: dict):
    """Row-level evaluation with SQL-ish semantics: NULL propagates through arithmetic (None),
    comparisons/LIKE with NULL are False, division by zero yields NULL."""
    if isinstance(node, exp.Paren):
        return eval_expr(node.this, row)
    if isinstance(node, exp.Neg):
        value = _to_num(eval_expr(node.this, row))
        return -value if value is not None else None
    if isinstance(node, exp.Not):
        return not bool(eval_expr(node.this, row))
    if isinstance(node, exp.And):
        return bool(eval_expr(node.this, row)) and bool(eval_expr(node.expression, row))
    if isinstance(node, exp.Or):
        return bool(eval_expr(node.this, row)) or bool(eval_expr(node.expression, row))
    if isinstance(node, exp.Is):
        return eval_expr(node.this, row) is None  # IS NULL (IS NOT NULL arrives wrapped in Not)
    if isinstance(node, exp.Literal):
        return node.this if node.is_string else Decimal(node.this)
    if isinstance(node, exp.National):
        return node.this.this if isinstance(node.this, exp.Literal) else str(node.this)
    if isinstance(node, exp.Boolean):
        return bool(node.this)
    if isinstance(node, exp.Null):
        return None
    if isinstance(node, exp.Column):
        return row.get(node.name)
    if isinstance(node, _COMPARISONS):
        left, right = eval_expr(node.this, row), eval_expr(node.expression, row)
        if left is None or right is None:
            return False
        a, b = _to_num(left), _to_num(right)
        if a is not None and b is not None:
            left, right = a, b
        else:
            left, right = str(left), str(right)
        if isinstance(node, exp.EQ):
            return left == right
        if isinstance(node, exp.NEQ):
            return left != right
        if isinstance(node, exp.GT):
            return left > right
        if isinstance(node, exp.GTE):
            return left >= right
        if isinstance(node, exp.LT):
            return left < right
        return left <= right
    if isinstance(node, exp.Like):
        value, pattern = eval_expr(node.this, row), eval_expr(node.expression, row)
        if value is None or pattern is None:
            return False
        return _like_regex(str(pattern)).match(str(value)) is not None
    if isinstance(node, _ARITH):
        a, b = _to_num(eval_expr(node.this, row)), _to_num(eval_expr(node.expression, row))
        if a is None or b is None:
            return None
        if isinstance(node, exp.Add):
            return a + b
        if isinstance(node, exp.Sub):
            return a - b
        if isinstance(node, exp.Mul):
            return a * b
        return a / b if b != 0 else None
    if isinstance(node, exp.Anonymous) and str(node.this).upper() == "ISNULL":
        value = eval_expr(node.expressions[0], row)
        return value if value is not None else eval_expr(node.expressions[1], row)
    if isinstance(node, exp.Coalesce):
        for child in node.expressions:
            value = eval_expr(child, row)
            if value is not None:
                return value
        return None
    if isinstance(node, exp.Abs):
        value = _to_num(eval_expr(node.this, row))
        return abs(value) if value is not None else None
    if isinstance(node, exp.Round):
        value = _to_num(eval_expr(node.this, row))
        if value is None:
            return None
        scale_node = _round_scale_node(node)
        scale = int(eval_expr(scale_node, row)) if scale_node is not None else 0
        return value.quantize(Decimal(1).scaleb(-scale))
    if isinstance(node, exp.Nullif):
        value = eval_expr(node.this, row)
        other = eval_expr(node.expression, row)
        return None if value == other else value
    raise ComputeError(f"Unsupported expression node '{node.sql()[:60]}'.")


def eval_agg_expr(node: exp.Expression, rows: list[dict]):
    """Evaluation over a group of rows: aggregates produce scalars, combinable with + - * / and ROUND."""
    if isinstance(node, exp.Paren):
        return eval_agg_expr(node.this, rows)
    if isinstance(node, exp.Neg):
        value = _to_num(eval_agg_expr(node.this, rows))
        return -value if value is not None else None
    if isinstance(node, _ARITH):
        a, b = _to_num(eval_agg_expr(node.this, rows)), _to_num(eval_agg_expr(node.expression, rows))
        if a is None or b is None:
            return None
        if isinstance(node, exp.Add):
            return a + b
        if isinstance(node, exp.Sub):
            return a - b
        if isinstance(node, exp.Mul):
            return a * b
        return a / b if b != 0 else None
    if isinstance(node, exp.Literal):
        return Decimal(node.this)
    if isinstance(node, exp.Null):
        return None
    if isinstance(node, exp.Round):
        value = _to_num(eval_agg_expr(node.this, rows))
        if value is None:
            return None
        scale_node = _round_scale_node(node)
        scale = int(eval_agg_expr(scale_node, rows)) if scale_node is not None else 0
        return value.quantize(Decimal(1).scaleb(-scale))
    if isinstance(node, exp.Nullif):
        value = eval_agg_expr(node.this, rows)
        return None if value == eval_agg_expr(node.expression, rows) else value
    if isinstance(node, exp.Count):
        if isinstance(node.this, exp.Star):
            return len(rows)
        values = [row.get(node.this.name) for row in rows]
        if isinstance(node.this, exp.Distinct):
            return len({str(v) for v in values if v is not None})
        return sum(1 for v in values if v is not None)
    if isinstance(node, (exp.Sum, exp.Avg, exp.Min, exp.Max)):
        if not isinstance(node.this, exp.Column):
            raise ComputeError("Only sum/count/avg/min/max(column) over a single column is supported.")
        values = [row.get(node.this.name) for row in rows]
        nums = [n for v in values if (n := _to_num(v)) is not None]
        pool = nums if nums else [v for v in values if v is not None]  # min/max also work on text columns
        if isinstance(node, exp.Sum):
            return sum(nums) if nums else None
        if isinstance(node, exp.Avg):
            return sum(nums) / len(nums) if nums else None
        if not pool:
            return None
        return min(pool) if isinstance(node, exp.Min) else max(pool)
    raise ComputeError(f"Unsupported aggregate '{node.sql()[:60]}'.")


def _round_scale_node(node: exp.Expression) -> exp.Expression | None:
    """ROUND(x, s)'s scale: sqlglot stores it in the `decimals` arg (older shapes used expression/expressions)."""
    candidates = [getattr(node, "expression", None), node.args.get("decimals"), *(getattr(node, "expressions", None) or [])]
    return next((c for c in candidates if isinstance(c, exp.Expression)), None)


# ------------------------------------------------------------------ operations --------------------------------------------

def _agg_alias(tree: exp.Expression) -> str:
    if isinstance(tree, exp.Count) and isinstance(tree.this, exp.Star):
        return "count"
    if isinstance(tree, _AGG_NODES):
        prefix = {exp.Sum: "sum", exp.Count: "count", exp.Avg: "avg", exp.Min: "min", exp.Max: "max"}[type(tree)]
        if isinstance(tree.this, exp.Column):
            return f"{prefix}_{tree.this.name}{'_distinct' if isinstance(tree.this, exp.Distinct) else ''}"
        return prefix
    if isinstance(tree, _ARITH):
        op = {exp.Add: "plus", exp.Sub: "minus", exp.Mul: "times", exp.Div: "div"}[type(tree)]
        return f"{_agg_alias(tree.this)}_{op}_{_agg_alias(tree.expression)}"
    if isinstance(tree, exp.Column):
        return tree.name
    return "value"


def _parse_derive_item(text: str) -> tuple[str, exp.Expression]:
    """derive items MUST be `name = expression` (row-level values only - no aggregates)."""
    if not text or not text.strip():
        raise ComputeError("derive item is empty.")
    alias, sep, expr = text.partition("=")
    if not sep or not alias.strip() or not expr.strip():
        raise ComputeError(f"derive items must be 'name = expression' (got '{text.strip()[:60]}').")
    alias = alias.strip().strip("[]\"")
    if len(alias) > 60:
        raise ComputeError("derive name is too long (max 60 chars).")
    tree = _parse_expr(expr, what="derive")
    return alias, tree


def _parse_aggregate_item(text: str) -> tuple[str, exp.Expression]:
    """aggregates items are `expression [AS alias]`; the expression must contain an aggregate."""
    if not text or not text.strip():
        raise ComputeError("aggregates item is empty.")
    tree = _parse_expr(text, what="aggregates")
    alias = None
    if isinstance(tree, exp.Alias):
        alias, tree = tree.alias.strip().strip("[]\""), tree.this
    if not any(tree.find(node_type) for node_type in _AGG_NODES):
        raise ComputeError(f"aggregates item '{text.strip()[:60]}' has no sum/count/avg/min/max - use derive for row-level expressions.")
    return alias or _agg_alias(tree), tree


def compute(
    *,
    columns: list[str],
    rows: list[list],
    filter_expr: str | None = None,
    derive: list[str] | None = None,
    group_by: list[str] | None = None,
    aggregates: list[str] | None = None,
) -> tuple[list[str], list[list], str]:
    """filter -> derive -> group/aggregate over a stored result. Returns (columns, rows, spec). Raises ComputeError."""
    known = set(columns)
    idx = {name: i for i, name in enumerate(columns)}
    dict_rows = [{name: r[i] if i < len(r) else None for name, i in idx.items()} for r in rows]
    spec_parts: list[str] = []

    if filter_expr:
        tree = _parse_expr(filter_expr, what="filter")
        _check_expr(tree, known)
        if not isinstance(tree, (exp.And, exp.Or, exp.Not, exp.Is, exp.Like, *_COMPARISONS, exp.Paren, exp.Boolean)):
            raise ComputeError("filter must be a boolean expression (e.g. net_debit > 0 AND counterparty_name LIKE N'%ملت%').")
        dict_rows = [r for r in dict_rows if bool(eval_expr(tree, r))]
        spec_parts.append(f"filter: {filter_expr.strip()}")

    derived: list[tuple[str, exp.Expression]] = []
    for item in derive or []:
        if len(derived) >= _MAX_ITEMS:
            raise ComputeError(f"Too many derive items (max {_MAX_ITEMS}).")
        alias, tree = _parse_derive_item(item)
        _check_expr(tree, known)
        derived.append((alias, tree))
        known.add(alias)
    if derived:
        for r in dict_rows:
            for alias, tree in derived:
                r[alias] = eval_expr(tree, r)
        spec_parts.append("derive: " + ", ".join(f"{a} = {t.sql()}" for a, t in derived))

    if group_by or aggregates:
        if group_by and len(group_by) > _MAX_GROUP_KEYS:
            raise ComputeError(f"Too many group_by columns (max {_MAX_GROUP_KEYS}).")
        for name in group_by or []:
            if name not in known:
                raise ComputeError(f"Unknown group_by column '{name}'. Columns: {', '.join(sorted(known))}")
        agg_trees: list[tuple[str, exp.Expression]] = []
        for item in aggregates or []:
            if len(agg_trees) >= _MAX_ITEMS:
                raise ComputeError(f"Too many aggregates (max {_MAX_ITEMS}).")
            alias, tree = _parse_aggregate_item(item)
            _check_expr(tree, known, agg_output=True)
            agg_trees.append((alias, tree))
        if not agg_trees and not group_by:
            raise ComputeError("aggregates is required when group_by is not given.")
        if not group_by:
            out_columns = [alias for alias, _ in agg_trees]
            out_rows = [{alias: _number(eval_agg_expr(tree, dict_rows)) for alias, tree in agg_trees}]
            spec_parts.append("aggregates over all rows: " + ", ".join(f"{a} = {t.sql()}" for a, t in agg_trees))
        else:
            groups: dict[tuple, list[dict]] = {}
            for r in dict_rows:
                groups.setdefault(tuple(r[name] for name in group_by), []).append(r)
            out_columns = list(group_by) + [alias for alias, _ in agg_trees]
            out_rows = []
            for key in sorted(groups, key=lambda k: tuple((v is None, str(v)) for v in k)):
                base = dict(zip(group_by, key))
                for alias, tree in agg_trees:
                    base[alias] = _number(eval_agg_expr(tree, groups[key]))
                out_rows.append(base)
            spec_parts.append(
                "group_by: [" + ", ".join(group_by) + "]"
                + ("; aggregates: " + ", ".join(f"{a} = {t.sql()}" for a, t in agg_trees) if agg_trees else " (distinct rows)")
            )
    else:
        out_columns = list(dict.fromkeys(columns + [a for a, _ in derived]))
        out_rows = [{name: r.get(name) for name in out_columns} for r in dict_rows]

    return out_columns, [[r[c] for c in out_columns] for r in out_rows], "; ".join(spec_parts)


def join(
    *,
    columns_a: list[str], rows_a: list[list],
    columns_b: list[str], rows_b: list[list],
    on: list[str], take: list[str] | None, how: str,
) -> tuple[list[str], list[list], str]:
    """Inner/left join of the second result onto the first, matched on equal values of `on` columns."""
    if how not in ("inner", "left"):
        raise ComputeError("join_type must be 'inner' or 'left'.")
    if not on:
        raise ComputeError("join needs at least one `on` column.")
    missing = [c for c in on if c not in columns_a] + [c for c in on if c not in columns_b]
    if missing:
        raise ComputeError(f"join `on` columns not found: {missing}. A: {columns_a}; B: {columns_b}")
    take = take if take else [c for c in columns_b if c not in on]
    renamed = {}
    for c in take:
        if c not in columns_b:
            raise ComputeError(f"Column '{c}' is not in the second result ({columns_b}).")
        if c in columns_a and c not in on:
            renamed[c] = f"{c}_b"
    ia, ib = [columns_a.index(c) for c in on], [columns_b.index(c) for c in on]
    it = [columns_b.index(c) for c in take]
    index_b: dict[tuple, list] = {}
    for r in rows_b:
        index_b.setdefault(tuple(r[i] for i in ib), []).append(r)
    out_columns = list(columns_a) + [renamed.get(c, c) for c in take]
    out_rows, matched = [], 0
    for r in rows_a:
        hits = index_b.get(tuple(r[i] for i in ia), [])
        if hits:
            matched += 1
            for hit in hits:
                out_rows.append(list(r) + [hit[i] for i in it])
        elif how == "left":
            out_rows.append(list(r) + [None] * len(take))
    spec = f"join ({how}) with second result on [{', '.join(on)}] taking [{', '.join(take)}]; matched {matched}/{len(rows_a)} rows"
    return out_columns, out_rows, spec


def diff(
    *,
    columns_a: list[str], rows_a: list[list],
    columns_b: list[str], rows_b: list[list],
    on: list[str], columns: list[str] | None, columns_second: list[str] | None,
) -> tuple[list[str], list[list], str]:
    """Matched by key: value_a, value_b and value_diff (a - b, exact Decimal) per compared column pair.
    `columns`/`columns_second` name the compared columns in each result (default: common names, keys excluded)."""
    if not on:
        raise ComputeError("diff needs at least one `on` column.")
    for c in on:
        if c not in columns_a or c not in columns_b:
            raise ComputeError(f"diff `on` column '{c}' must exist in both results. A: {columns_a}; B: {columns_b}")
    compare = columns if columns else [c for c in columns_a if c in columns_b and c not in on]
    compare_b = columns_second if columns_second else compare
    if len(compare_b) != len(compare):
        raise ComputeError("columns and columns_second must have the same length (aligned pairs).")
    for c in compare:
        if c not in columns_a:
            raise ComputeError(f"diff column '{c}' is not in the first result. Columns: {columns_a}")
    for c in compare_b:
        if c not in columns_b:
            raise ComputeError(f"diff column '{c}' is not in the second result. Columns: {columns_b}")
    if not compare:
        raise ComputeError("No columns to diff; pass `columns` (and optionally `columns_second`) explicitly.")
    ia, ib = [columns_a.index(c) for c in on], [columns_b.index(c) for c in on]
    ic_a = [i for i in range(len(columns_a)) if i not in set(ia)]
    ic_b = [columns_b.index(c) for c in compare_b]
    index_b = {tuple(r[i] for i in ib): r for r in rows_b}
    out_columns = list(on) + [columns_a[i] for i in ic_a] + [f"{c}_b" for c in compare] + [f"{c}_diff" for c in compare]
    out_rows, matched = [], 0
    only_b = len(index_b)
    for r in rows_a:
        key = tuple(r[i] for i in ia)
        base = [r[i] for i in ia] + [r[i] for i in ic_a]
        other = index_b.pop(key, None)
        if other is None:
            out_rows.append(base + [None] * (2 * len(compare)))
            continue
        matched += 1
        only_b -= 1
        row = base + [other[i] for i in ic_b]
        for c, i_b in zip(compare, ic_b):
            a, b = _to_num(r[columns_a.index(c)]), _to_num(other[i_b])
            row.append(_number(a - b) if a is not None and b is not None else None)
        out_rows.append(row)
    spec = (
        f"diff vs second result on [{', '.join(on)}] for columns [{', '.join(compare)} vs {', '.join(compare_b)}]: "
        f"{matched} keys matched; {only_b} keys exist only in the second result; keys only in the first keep NULL for _b/_diff"
    )
    return out_columns, out_rows, spec


# ------------------------------------------------------------------ presentation ------------------------------------------

def result_text(spec: str, columns: list[str], rows: list[list], *, rows_to_model: int, source_ids: list[str]) -> str:
    """Model-facing text: what was computed, a slice of the table, and how to use the new result."""
    header = (
        "نتیجهٔ محاسبه‌شده روی ردیف‌های ذخیره‌شدهٔ نتیجهٔ قبلی (بدون کوئری جدید - قطعی):\n"
        f"عملیات: {spec}\n"
        f"منبع: result_id {', '.join(source_ids)}\n"
    )
    body, _matched = page_text(columns, rows, 0, rows_to_model, None, None)
    return (
        header + "\n" + body
        + "\n\nاین نتیجه به‌عنوان کارت جدول جدید (با query_id بالا) به کاربر هم نمایش داده می‌شود و ستون‌های مبلغش جمع دقیق دارد؛ "
        "اگر آخرین نتیجهٔ این نوبت باشد خودکار پاسخ نهایی است (present_accounting_result لازم نیست) و برای تعداد/جمع از {{rN.row_count}} / {{rN.sum.ستون}} استفاده کنی. "
        "اعداد را عیناً از همین خروجی نقل کن."
    )
