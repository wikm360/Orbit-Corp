"""Parsed business entities (insurance policies, cheques, duplicate parties) materialized into the ai schema.

The company's Rahkaran data keeps insurance policies and cheques only inside free-text voucher descriptions
(the structured FollowUpNumber/FollowUpDate columns are never filled). Regexes written per-question by the LLM
are therefore nondeterministic; this module parses them ONCE per refresh with a deterministic Python parser and
writes:

  ai.insurance_policy_lines_mat / ai.insurance_policies   one row per ledger line mentioning a policy / rollup per policy number
  ai.checks_mat / ai.checks                               one row per cheque-bearing line on the notes SLs; is_overdue is anchored to TODAY in the view
  ai.party_duplicates_mat / ai.party_duplicates           suspected duplicate person/company tafsili titles (token-swap + fuzzy match)

Definitions confirmed by the accountant (form 1405/08/21, key questions 1-4):
  * expired policy = effective coverage end (max across the policy's rows) <= last valid voucher date  ->  ai.insurance_policies.is_expired
  * overdue cheque = due date <= the day the question runs                                             ->  ai.checks.is_overdue (GETDATE() in the view)
  * سنواتی balance   = per counterparty+SL balance carried from fiscal years before the current one    ->  ai.aged_party_balances (pure SQL view, 36_aged_party_balances.sql)
  * temporary vouchers (state 1) count as valid                                                        ->  is_valid_for_reports = 1 (unchanged)

Run: applied by apply.py after the SQL files and before descriptions.py. Standalone: `python entities.py`
(toggles READ_ONLY like apply.py). Env: RAHKARAN_SA_PASSWORD (+ RAHKARAN_HOST, RAHKARAN_PORT, RAHKARAN_DB).
"""
import re
import sys
from collections import defaultdict

# ---------------------------------------------------------------- text normalization -------------------------------------------

# Persian/Arabic digits -> ASCII, Arabic letters -> Persian. Applied before parsing so regexes see one alphabet.
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_CHARS = str.maketrans({"ي": "ی", "ك": "ک", "ة": "ه", "أ": "ا", "إ": "ا", "ٱ": "ا", "ۊ": "ی"})
_ZWSP = dict.fromkeys(map(ord, "\u200b\u200c\u200e\u200f\ufeff"), None)


def normalize_text(text: str) -> str:
    """Unify alphabets/digits, drop invisible marks, collapse whitespace (a parsing copy - the original is never stored)."""
    if not text:
        return ""
    t = text.translate(_DIGITS).translate(_CHARS).translate(_ZWSP)
    return re.sub(r"\s+", " ", t).strip()


_JDATE_ZPAD = re.compile(r"\b(1[2-5]\d{2}|[0-9]\d)/(0?[1-9]|1[0-2])/(0?[1-9]|[12]\d|3[01])\b")


def _zpad(m: re.Match) -> str:
    yy = int(m.group(1))
    year = yy if yy >= 100 else (1300 + yy if yy >= 70 else 1400 + yy)  # old descriptions use 2-digit years (93/05/13)
    return f"{year:04d}/{int(m.group(2)):02d}/{int(m.group(3)):02d}"


def zpad_dates(text: str) -> str:
    """Normalize loose dates (1405/6/5, 93/05/13) to zero-padded 4-digit-year (1405/06/05, 1393/05/13)."""
    return _JDATE_ZPAD.sub(_zpad, text) if text else text


# ---------------------------------------------------------------- insurance ----------------------------------------------------

# 3..8 slash-separated numeric segments: policy numbers (1405/31/9013/9013/3013387, 4110/474010/96/000043, 93/05/14-era short ones excluded as dates).
_NUM_RUN = re.compile(r"(?<![\d/-])(\d{2,6}(?:/\d{1,8}){2,7})(?![\d/-])")
# a single plain number (old short policy numbers like «به شماره 169») - only accepted with a «شماره» anchor
_NUM_SINGLE = re.compile(r"(?<![\d/-])(\d{2,8})(?![\d/-])")
_PLAIN_DATE = re.compile(r"^(?:1[2-5]\d{2}|[0-9]\d)/(?:0?[1-9]|1[0-2])/(?:0?[1-9]|[12]\d|3[01])$")
_Y = r"(?:1[2-5]\d{2}|[0-9]\d)"
_COVERAGE = re.compile(rf"از\s+(?:تاریخ\s+|مورخه?\s+)?({_Y}/\d{{1,2}}/\d{{1,2}})\s*تا\s*(?:تاریخ\s+|مورخه?\s+)?({_Y}/\d{{1,2}}/\d{{1,2}})")
_ISSUE_KW = re.compile(rf"(?:به\s*تاریخ|مورخه?|در\s*مورخ|تاریخ\s*صدور)\s*({_Y}/\d{{1,2}}/\d{{1,2}})")

_POLICY_TYPE = [
    ("شخص ثالث", re.compile(r"شخص\s*ثالث")),
    ("مسئولیت مدنی", re.compile(r"مسئولیت\s*مدنی")),
    ("بدنه", re.compile(r"بدنه")),
    ("آتش سوزی", re.compile(r"آتش\s*سوزی|اتش\s*سوزی")),
    ("حمل کالا", re.compile(r"حمل\s*کالا|باربری")),
    ("تمام خطر نصب", re.compile(r"تمام\s*خطر\s*نصب")),
    ("تمام خطر", re.compile(r"تمام\s*خطر")),
    ("مهندسی", re.compile(r"بیمه\s*نامه\s*مهندسی")),
    ("حوادث گروهی", re.compile(r"حوادث\s*گروهی|گروهی\s*حوادث")),
    ("عمر", re.compile(r"بیمه\s*عمر")),
]
# A «بیمه X» match is the insurer only when X is not a policy-kind / document word.
_INSURER_STOP = {"نامه", "بدنه", "شخص", "مسئولیت", "ماشین", "اتومبیل", "اثبات", "بابت", "از", "تا", "شامل", "حوادث",
                 "عمر", "بدنی", "سرنشین", "حمل", "آتش", "تمام", "مهندسی", "صنایع", "دارایی", "تعمیرات", "و", "کار",
                 "قرارداد", "صورت", "وضعیت", "حسابرسی", "حق", "صندوق", "گهر", "این", "شرکت", "پروژه", "طرح",
                 "عمرانی", "غیرعمرانی", "مالیات", "سهم"}
_INSURER_KNOWN = ["ایران", "نوین", "آسیا", "اسیا", "دانا", "سامان", "پاسارگاد", "معلم", "رازی", "کوثر", "آرمان",
                  "امید", "البرز", "پارسیان", "کارآفرین", "تعاون", "سینا", "خاورمیانه", "اتکایی", "سرمد", "تأمین"]
# A number is NOT a policy when this sits right before it (contracts, progress certificates, permits).
_NOT_POLICY_BEFORE = ("قرارداد", "صورت وضعیت", "پروانه", "اسفالت معابر", "شرح")
_VEHICLE_STOP = ("به شماره موتور", "شماره موتور", "به شماره شاسی", "شماره شاسی", "به شماره پلاک", "شماره پلاک",
                 "به شماره انتظامی", "شماره انتظامی", "پلاک انتظامی", "به پلاک", "کد سازمانی", "به تاریخ",
                 "از تاریخ", "در مورخ", "مورخه", "مورخ", "تاریخ صدور", "تا ", "از ", "مربوط", "نمایندگی",
                 "شعبه", "بیمه ", "شرکت ")
_VEHICLE_TRAIL = ("از", "تا", "مربوط", "به", "برای", "در", "و")


def _policy_candidates(text: str) -> list[tuple[int, int, str]]:
    """(start, score, number). score 2 = a «شماره» anchor within 30 chars before, 1 = «بیمه نامه» nearby only.
    A number right after «قرارداد/صورت وضعیت» is a contract, not a policy; a bare date is never one. Single plain
    numbers (old short policies) are considered only with the strong «شماره بیمه نامه … شماره» context."""
    out = []
    for m in _NUM_RUN.finditer(text):
        no = m.group(1)
        if _PLAIN_DATE.fullmatch(no):
            continue
        before = text[max(0, m.start() - 30):m.start()]
        if any(word in before for word in _NOT_POLICY_BEFORE):
            continue
        score = 2 if "شماره" in before else (1 if "بیمه نامه" in before else 0)
        out.append((m.start(), score, no))
    if not any(score >= 2 for _, score, _ in out) and "بیمه نامه" in text:
        for m in _NUM_SINGLE.finditer(text):
            no = m.group(1)
            before = text[max(0, m.start() - 30):m.start()]
            if "شماره" not in before or any(word in before for word in _NOT_POLICY_BEFORE):
                continue
            out.append((m.start(), 2, no))
    return out


def parse_insurance(line_desc: str, voucher_desc: str = "") -> dict | None:
    """Extract one insurance policy from a description pair. Returns None when neither mentions a policy number
    or a coverage range. Attributing the row's amounts is only safe for `source == "line"` (a voucher header like
    «بابت 4 فقره بیمه شخص ثالث» describes several policies; its per-line rows carry their own policy)."""
    for source, text in (("line", normalize_text(line_desc)), ("voucher", normalize_text(voucher_desc))):
        if not text or "بیمه" not in text:
            continue
        ranges = [(zpad_dates(s), zpad_dates(e)) for s, e in _COVERAGE.findall(text)]
        candidates = [c for c in _policy_candidates(text) if c[1] >= 2]
        if not candidates and not ranges:
            continue
        policy_no, pos = None, 0
        if candidates:
            best = max(candidates, key=lambda c: (c[1], -c[0]))
            policy_no = best[2]
            pos = max((c[0] for c in candidates if c[2] == policy_no), default=0)
        effective_end = max((e for _, e in ranges), default=None)
        coverage_start = min((s for s, _ in ranges), default=None)
        issue = None
        m = _ISSUE_KW.search(text)  # the first «به تاریخ/مورخه» date is the issue date (range dates follow از/تا keywords)
        if m:
            issue = zpad_dates(m.group(1))
        ptype = next((label for label, rx in _POLICY_TYPE if rx.search(text)), None)
        insurer = None
        for known in _INSURER_KNOWN:
            if re.search(rf"بیمه\s+{known}\b", text):
                insurer = f"بیمه {known}"
                break
        if insurer is None:
            m = re.search(r"بیمه\s+([\u0600-\u06FF]{2,20})", text)
            if m and m.group(1) not in _INSURER_STOP:
                insurer = f"بیمه {m.group(1)}"
        vehicle = None
        if policy_no:
            # the vehicle/plate phrase sits between the policy number and the next anchor keyword
            after = text[pos + len(policy_no):pos + len(policy_no) + 130]
            cut = len(after)
            for anchor in _VEHICLE_STOP:
                i = after.find(anchor)
                if 0 <= i < cut:
                    cut = i
            vehicle = after[:cut].strip(" -.،,:؛()") or None
            if vehicle:
                # drop dangling closing phrase / trailing stopwords left by the anchor cut
                vehicle = re.sub(r"\)[^()]*$", "", vehicle).strip(" -.،,:؛()")
                if vehicle.count("(") > vehicle.count(")"):
                    vehicle = vehicle[:vehicle.rfind("(")].strip(" -.،,:؛()") or None
                if vehicle:
                    words = vehicle.split()
                    while len(words) > 1 and words[-1] in _VEHICLE_TRAIL:
                        words.pop()
                    vehicle = " ".join(words) or None
            if vehicle and len(vehicle) < 4:
                vehicle = None
        return {
            "policy_no": policy_no,
            "policy_type": ptype,
            "insurer": insurer,
            "vehicle": vehicle,
            "issue_date_j": issue,
            "coverage_start_j": coverage_start,
            "coverage_end_j": ranges[0][1] if ranges else None,
            "effective_end_j": effective_end,
            "coverage_count": len(ranges),
            "source": source,
            "parse_status": ("ok" if policy_no and ranges else ("no_date" if policy_no else "no_policy_no")),
        }
    return None


# ---------------------------------------------------------------- cheques ------------------------------------------------------

# SL accounts that carry cheques (اسناد دریافتنی/پرداختنی). The انتظامی 91/92 accounts hold guarantees, not cheques.
CHECK_SLS = ("111303", "211004", "211259")
CHECK_DIRECTION = {"111303": "دریافتی", "211004": "پرداختنی", "211259": "پرداختنی"}

_CHECK_NO = re.compile(r"چک(?:\s*(?:به\s*)?شماره)?\s+(\d{2,8}(?:[/-]\d{1,8}){0,3})(?![\d/-])")
_DUE_KW = re.compile(rf"(?:سررسید|سرسید|سر رسی)\s*(?:تاریخ)?\s*[:=]?\s*({_Y}/\d{{1,2}}/\d{{1,2}})")
_FIRST_DATE = re.compile(rf"({_Y}/\d{{1,2}}/\d{{1,2}})")


def _word(word: str) -> re.Pattern:
    """Persian word with boundaries (so «صادر» does not match inside «صادرات»)."""
    return re.compile(rf"(?<![\u0600-\u06FF]){word}(?![\u0600-\u06FF])")


_ACTIONS = [("ابطال", "ابطال"), ("الغا", "ابطال"), ("عودت", "عودت"), ("وصول", "وصول"), ("تحویل", "تحویل"),
            ("دریافت", "دریافت"), ("برداشت", "برداشت"), ("صادر", "صدور")]
# «از بانک X» and bare «بانک X» (the شبا phrase puts the bank name far from «از»)
_BANK = re.compile(r"(?:از\s+)?(بانک|صندوق)\s+([\u0600-\u06FF][\u0600-\u06FF\s]{1,30}?)(?=\s+شعبه|\s+به\s+نام|\s+در\s+وجه|\s+بابت|\s+به\s+اداره|\s+به\s+آقای|\s+به\s+خانم|\s+به\s+تاریخ|\s+مورخ|\s+سررسید|\s+سرسید|،|\.|\(|$)")
_HOLDER = re.compile(r"(?:به\s*نام|در\s*وجه|به\s*اداره|به\s*آقای|به\s*خانم)\s+([\u0600-\u06FF][\u0600-\u06FF\s()]{2,60}?)(?=\s+بابت|\s+شعبه|\s+بانک|\s+طبق|\s+به\s+شرکت|\s+در\s+بانک|\s+جهت|\s+برای|\.|،|\(|$)")


def parse_check(text_raw: str) -> dict | None:
    """Extract the primary cheque of a description (later mentions are usually عودت/جایگزین references)."""
    text = zpad_dates(normalize_text(text_raw))
    m = _CHECK_NO.search(text)
    if not m:
        return None
    check_no = m.group(1).strip("/")
    dm = _FIRST_DATE.search(text[m.end():m.end() + 30])
    date_on_text = dm.group(1) if dm else None
    due = None
    due_kw = _DUE_KW.search(text)
    if due_kw:
        due = due_kw.group(1)
    action = None
    best_pos = len(text)
    for word, label in _ACTIONS:
        am = _word(word).search(text)
        if am and am.start() < best_pos:
            action, best_pos = label, am.start()
    status = "برگشتی" if (_word("آل").search(text) or _word("برگشتی").search(text)) else None
    bank = holder = None
    bm = _BANK.search(text)
    if bm:
        bank = f"{bm.group(1)} {bm.group(2).strip()}"
    hm = _HOLDER.search(text)
    if hm:
        holder = hm.group(1).strip(" -.،:()") or None
    return {
        "check_no": check_no,
        "bank_name": bank,
        "holder_name": holder,
        "action": action,
        "date_on_text_j": date_on_text,
        "due_date_j": due,
        "due_date_source": ("سررسید" if due else ("تاریخ چک" if date_on_text else None)),
        "status_keyword": status,
        "extra_check_count": max(0, len(_CHECK_NO.findall(text)) - 1),
        "parse_status": "ok" if (date_on_text or due) else "no_date",
    }


# ---------------------------------------------------------------- party names --------------------------------------------------

_NAME_TITLES = ("جناب آقای ", "سرکار خانم ", "حاج ", "آقای ", "خانم ", "جناب ", "شرکت ", "موسسه ", "مؤسسه ",
                "گروه صنعتی ", "گروه ", "بنگاه ")
_PUNCT = re.compile(r"[()،,؛;:.«»\"'\-_/\\]+")
_WS = re.compile(r"\s+")


def normalize_party_name(name: str) -> str:
    """Canonical person/company label: unify alphabets, drop titles/punctuation/ZWNJ, collapse spaces."""
    t = normalize_text(name or "")
    t = _PUNCT.sub(" ", t).lower()
    changed = True
    while changed and t:
        changed = False
        for title in _NAME_TITLES:
            if t.startswith(title):
                t = t[len(title):]
                changed = True
    return _WS.sub(" ", t).strip()


def party_name_key(name: str) -> str:
    """Token-sort key: «محمد شفیعی» and «شفیعی محمد» collide (the accountant's duplicate case)."""
    return " ".join(sorted(w for w in normalize_party_name(name).split() if w))


def entity_kind(dl_type_id: int) -> str:
    return {1: "person", 2: "company"}.get(dl_type_id, "other")


def _levenshtein(a: str, b: str, max_dist: int) -> int:
    """Bounded edit distance (early exit when even the best diagonal exceeds the band)."""
    if abs(len(a) - len(b)) > max_dist:
        return max_dist + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        best = i
        for j, cb in enumerate(b, 1):
            v = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            cur.append(v)
            best = min(best, v)
        if best > max_dist:
            return max_dist + 1
        prev = cur
    return prev[-1]


def _fuzzy_threshold(key: str) -> int:
    n = len(key.replace(" ", ""))
    if n >= 12:
        return 2
    if n >= 6:
        return 1
    return 0


def find_duplicate_groups(items: list[dict]) -> list[list[dict]]:
    """items: [{dl_code, name_key, ...}] of person/company tafsilis. Returns groups (len >= 2) of suspected
    duplicates. Exact token-sort collisions form clusters («شفیعی محمد» = «محمد شفیعی»); fuzzy pairs (bounded
    edit distance) are reported PAIRWISE, never chained: «حامد/حمید سلطانی نژاد» is a candidate pair while
    «احمد سلطانی نژاد» (a different person) must not be pulled in transitively. Pruned by a shared-3gram index."""
    by_key: dict[str, list[dict]] = defaultdict(list)
    for it in items:
        by_key[it["name_key"]].append(it)
    keys = [k for k in by_key if len(k.replace(" ", "")) >= 4]

    # 1) exact token-sort collisions («شفیعی محمد» vs «محمد شفیعی»)
    groups = [members for members in by_key.values() if len(members) > 1]
    exact_keys = {g[0]["name_key"] for g in groups}

    # 2) fuzzy candidate PAIRS (strongest first), one group per pair, no transitive closure
    grams: dict[str, list[str]] = defaultdict(list)
    for k in keys:
        packed = k.replace(" ", "")
        for i in range(len(packed) - 2):
            grams[packed[i:i + 3]].append(k)
    pairs: list[tuple[int, str, str]] = []
    seen: set[tuple[str, str]] = set()
    for bucket in grams.values():
        if len(bucket) > 60:  # too common to be discriminative
            continue
        for i in range(len(bucket)):
            for j in range(i + 1, len(bucket)):
                a, b = bucket[i], bucket[j]
                if a == b or (a, b) in seen:
                    continue
                seen.add((a, b))
                limit = max(_fuzzy_threshold(a), _fuzzy_threshold(b))
                if limit:
                    dist = _levenshtein(a.replace(" ", ""), b.replace(" ", ""), limit)
                    if dist <= limit:
                        pairs.append((dist, a, b))
    consumed: set[str] = set(exact_keys)
    for dist, a, b in sorted(pairs):
        if a in consumed or b in consumed:
            continue
        consumed.update((a, b))
        groups.append(by_key[a] + by_key[b])
    return groups


# ---------------------------------------------------------------- materialization ----------------------------------------------

_INS_LINE_SELECT = """
SELECT l.line_id, l.voucher_id, l.voucher_number, l.voucher_date, l.jalali_date, l.fiscal_year,
       l.sl_code, RTRIM(l.sl_title) AS sl_title, l.counterparty_dl_code, RTRIM(l.counterparty_name) AS counterparty_name,
       ISNULL(l.debit, 0) AS debit, ISNULL(l.credit, 0) AS credit,
       ISNULL(l.line_description, '') AS line_description, ISNULL(l.voucher_description, '') AS voucher_description
FROM ai.ledger_lines l
WHERE l.is_valid_for_reports = 1
  AND (l.line_description LIKE N'%بیمه نامه%' OR l.line_description LIKE N'%بیمه‌نامه%'
       OR l.voucher_description LIKE N'%بیمه نامه%' OR l.voucher_description LIKE N'%بیمه‌نامه%'
       OR l.sl_title LIKE N'%بیمه%')
"""

_CHECK_LINE_SELECT = """
SELECT l.line_id, l.voucher_id, l.voucher_number, l.voucher_date, l.jalali_date, l.fiscal_year,
       l.sl_code, RTRIM(l.sl_title) AS sl_title, l.counterparty_dl_code, RTRIM(l.counterparty_name) AS counterparty_name,
       ISNULL(l.debit, 0) AS debit, ISNULL(l.credit, 0) AS credit,
       ISNULL(l.line_description, '') + ' ' + ISNULL(l.voucher_description, '') AS text_all
FROM ai.ledger_lines l
WHERE l.is_valid_for_reports = 1 AND l.sl_code IN ('111303', '211004', '211259')
"""

_DL_SELECT = """
SELECT d.dl_code, RTRIM(d.dl_title) AS dl_title, d.dl_type_id, d.dl_type, d.party_id
FROM ai.dl_accounts d WHERE d.dl_type_id IN (1, 2)
"""

_DL_STATS_SELECT = """
SELECT l.counterparty_dl_code, COUNT(DISTINCT l.voucher_id) AS voucher_count,
       MIN(l.voucher_date) AS first_activity_date, MAX(l.voucher_date) AS last_activity_date,
       SUM(l.debit) AS total_debit, SUM(l.credit) AS total_credit, SUM(l.net_debit) AS balance_net_debit
FROM ai.ledger_lines l
WHERE l.is_valid_for_reports = 1 AND l.counterparty_dl_code IS NOT NULL
GROUP BY l.counterparty_dl_code
"""

_INS_TABLE_DDL = """
IF OBJECT_ID('ai.insurance_policy_lines_mat', 'U') IS NOT NULL DROP TABLE ai.insurance_policy_lines_mat;
CREATE TABLE ai.insurance_policy_lines_mat (
    line_id bigint NOT NULL PRIMARY KEY,
    voucher_id int NOT NULL, voucher_number int, voucher_date date, jalali_date varchar(10), fiscal_year int,
    sl_code varchar(10), sl_title nvarchar(200), counterparty_dl_code varchar(10), counterparty_name nvarchar(200),
    policy_no nvarchar(60), policy_type nvarchar(40), insurer nvarchar(40), vehicle nvarchar(150),
    issue_date_j varchar(10), coverage_start_j varchar(10), coverage_end_j varchar(10), effective_end_j varchar(10),
    coverage_count int, premium_amount decimal(19, 4), vat_amount decimal(19, 4), other_amount decimal(19, 4),
    description_source varchar(7), parse_status varchar(12), description_text nvarchar(400)
)"""

_CHECKS_TABLE_DDL = """
IF OBJECT_ID('ai.checks_mat', 'U') IS NOT NULL DROP TABLE ai.checks_mat;
CREATE TABLE ai.checks_mat (
    line_id bigint NOT NULL PRIMARY KEY,
    voucher_id int NOT NULL, voucher_number int, voucher_date date, jalali_date varchar(10), fiscal_year int,
    direction nvarchar(10), sl_code varchar(10), sl_title nvarchar(200),
    counterparty_dl_code varchar(10), counterparty_name nvarchar(200),
    check_no nvarchar(40), bank_name nvarchar(60), holder_name nvarchar(100), action nvarchar(20),
    debit decimal(19, 4), credit decimal(19, 4),
    date_on_text_j varchar(10), due_date_j varchar(10), due_date_source nvarchar(20), due_date_g date,
    line_amount decimal(19, 4), amount_side nvarchar(20), status_keyword nvarchar(20),
    extra_check_count int, parse_status varchar(12), description_text nvarchar(400)
)"""

_DUP_TABLE_DDL = """
IF OBJECT_ID('ai.party_duplicates_mat', 'U') IS NOT NULL DROP TABLE ai.party_duplicates_mat;
CREATE TABLE ai.party_duplicates_mat (
    dl_code varchar(10) NOT NULL PRIMARY KEY,
    dl_title nvarchar(200), name_key nvarchar(200), entity_kind varchar(10), dl_type nvarchar(50), party_id int,
    group_id int, group_size int, match_type varchar(12), match_score decimal(4, 3),
    voucher_count int, first_activity_date date, last_activity_date date,
    total_debit decimal(19, 4), total_credit decimal(19, 4), balance_net_debit decimal(19, 4)
)"""

_ROLLUP_DDL = """
IF OBJECT_ID('ai.insurance_policies_mat', 'U') IS NOT NULL DROP TABLE ai.insurance_policies_mat;
SELECT * INTO ai.insurance_policies_mat FROM (
    SELECT p.policy_no, MAX(p.policy_type) AS policy_type, MAX(p.insurer) AS insurer, MAX(p.vehicle) AS vehicle,
           MIN(p.issue_date_j) AS issue_date_j, MIN(p.coverage_start_j) AS coverage_start_j,
           MAX(p.effective_end_j) AS effective_coverage_end_j, COUNT_BIG(*) AS line_count,
           SUM(p.premium_amount) AS premium_total, SUM(p.vat_amount) AS vat_total,
           MIN(p.voucher_date) AS first_voucher_date, MAX(p.voucher_date) AS last_voucher_date,
           COUNT(DISTINCT p.voucher_id) AS voucher_count
    FROM ai.insurance_policy_lines_mat p WHERE p.policy_no IS NOT NULL
    GROUP BY p.policy_no
) q"""

_INDEX_DDL = """
CREATE INDEX ix_ins_lines_policy ON ai.insurance_policy_lines_mat (policy_no);
CREATE INDEX ix_checks_due ON ai.checks_mat (due_date_g);
CREATE INDEX ix_checks_no ON ai.checks_mat (check_no);
CREATE INDEX ix_pd_group ON ai.party_duplicates_mat (group_id);
"""

# accountant's confirmed definition of an expired policy: effective coverage end <= the last valid voucher date
_DATA_CUTOFF = "(SELECT MAX(CAST(voucher_date AS date)) FROM ai.vouchers WHERE is_valid_for_reports = 1 AND is_regular = 1)"

_VIEWS = [f"""
CREATE OR ALTER VIEW ai.insurance_policies AS
SELECT p.*, CAST(c.gregorian_date AS date) AS effective_coverage_end_g,
       CASE WHEN p.effective_coverage_end_j IS NULL OR c.gregorian_date IS NULL THEN NULL
            WHEN c.gregorian_date <= {_DATA_CUTOFF} THEN 1 ELSE 0 END AS is_expired
FROM ai.insurance_policies_mat p
LEFT JOIN ai.calendar c ON c.jalali_date = p.effective_coverage_end_j
""", """
CREATE OR ALTER VIEW ai.insurance_policy_lines AS
SELECT p.*, CAST(c.gregorian_date AS date) AS coverage_end_g
FROM ai.insurance_policy_lines_mat p
LEFT JOIN ai.calendar c ON c.jalali_date = p.coverage_end_j
""", """
CREATE OR ALTER VIEW ai.checks AS
SELECT k.*, CONVERT(varchar(10), k.due_date_g, 23) AS due_date,
       CASE WHEN k.due_date_g IS NOT NULL AND k.due_date_g <= CAST(GETDATE() AS date) THEN 1 ELSE 0 END AS is_overdue,
       CASE WHEN k.due_date_g IS NOT NULL THEN DATEDIFF(day, CAST(GETDATE() AS date), k.due_date_g) ELSE NULL END AS days_until_due
FROM ai.checks_mat k
""", """
CREATE OR ALTER VIEW ai.party_duplicates AS
SELECT d.* FROM ai.party_duplicates_mat d
"""]

_INS_COLS = ["line_id", "voucher_id", "voucher_number", "voucher_date", "jalali_date", "fiscal_year", "sl_code",
             "sl_title", "counterparty_dl_code", "counterparty_name", "policy_no", "policy_type", "insurer",
             "vehicle", "issue_date_j", "coverage_start_j", "coverage_end_j", "effective_end_j", "coverage_count",
             "premium_amount", "vat_amount", "other_amount", "description_source", "parse_status", "description_text"]
_CHECKS_COLS = ["line_id", "voucher_id", "voucher_number", "voucher_date", "jalali_date", "fiscal_year", "direction",
                "sl_code", "sl_title", "counterparty_dl_code", "counterparty_name", "check_no", "bank_name",
                "holder_name", "action", "debit", "credit", "date_on_text_j", "due_date_j", "due_date_source", "due_date_g",
                "line_amount", "amount_side", "status_keyword", "extra_check_count", "parse_status", "description_text"]
_DUP_COLS = ["dl_code", "dl_title", "name_key", "entity_kind", "dl_type", "party_id", "group_id", "group_size",
             "match_type", "match_score", "voucher_count", "first_activity_date", "last_activity_date",
             "total_debit", "total_credit", "balance_net_debit"]


def _f(v) -> float:
    return float(v) if v is not None else 0.0


def _calendar_map(conn, jalali_dates: set[str]) -> dict[str, str]:
    """jalali -> ISO gregorian using the database's own calendar (no error-prone conversion in Python)."""
    out: dict[str, str] = {}
    dates = sorted(d for d in jalali_dates if d)
    cur = conn.cursor(as_dict=True)
    for i in range(0, len(dates), 400):
        chunk = dates[i:i + 400]
        lst = ",".join(f"N'{d}'" for d in chunk)
        cur.execute(f"SELECT jalali_date, CONVERT(varchar(10), gregorian_date, 23) AS g FROM ai.calendar WHERE jalali_date IN ({lst})")
        for r in cur.fetchall():
            out[r["jalali_date"]] = r["g"]
    return out


def _insert(cur, table: str, columns: list[str], rows: list[tuple]) -> int:
    for i in range(0, len(rows), 500):
        cur.executemany(f"INSERT INTO {table} ({','.join(columns)}) VALUES ({','.join('%s' for _ in columns)})",
                        rows[i:i + 500])
    return len(rows)


def materialize(conn) -> dict:
    """Full rebuild (drop + create + fill) of the parsed-entity tables and views. Runs inside apply.py while the
    database is writable; the live database is READ_ONLY between refreshes, so a physical copy is exactly as fresh
    as the restore. Returns counts for the refresh log."""
    cur = conn.cursor(as_dict=True)
    stats: dict[str, object] = {}
    cur.execute("SELECT CONVERT(varchar(10), MAX(voucher_date), 23) AS cutoff FROM ai.vouchers WHERE is_valid_for_reports = 1 AND is_regular = 1")
    stats["data_cutoff"] = cur.fetchone()["cutoff"]

    # ---- insurance policies (parse once, deterministic) ----
    cur.execute(_INS_LINE_SELECT)
    ins_rows, jal_needed = [], set()
    for r in cur.fetchall():
        p = parse_insurance(r["line_description"], r["voucher_description"])
        if not p:
            continue
        sl_title = r["sl_title"] or ""
        net = _f(r["debit"]) - _f(r["credit"])
        if "بیمه" in sl_title and "سپرده" not in sl_title:
            premium, vat, other = net, 0.0, 0.0
        elif "ارزش افزوده" in sl_title:
            premium, vat, other = 0.0, net, 0.0
        else:
            premium, vat, other = 0.0, 0.0, net
        ins_rows.append((p, r, premium, vat, other))
        for k in ("issue_date_j", "coverage_start_j", "coverage_end_j", "effective_end_j"):
            if p.get(k):
                jal_needed.add(p[k])
    cal = _calendar_map(conn, jal_needed)
    rows = []
    for p, r, premium, vat, other in ins_rows:
        rows.append((
            int(r["line_id"]), int(r["voucher_id"]), r["voucher_number"], r["voucher_date"], r["jalali_date"],
            r["fiscal_year"], r["sl_code"], r["sl_title"], r["counterparty_dl_code"], r["counterparty_name"],
            p["policy_no"], p["policy_type"], p["insurer"], p["vehicle"], p["issue_date_j"], p["coverage_start_j"],
            p["coverage_end_j"], p["effective_end_j"], p["coverage_count"], premium, vat, other, p["source"],
            p["parse_status"], (r["line_description"] or r["voucher_description"] or "")[:400],
        ))
    cur.execute(_INS_TABLE_DDL)
    _insert(cur, "ai.insurance_policy_lines_mat", _INS_COLS, rows)
    stats["insurance_policy_lines"] = len(rows)
    cur.execute("SELECT COUNT_BIG(*) AS n FROM (SELECT policy_no FROM ai.insurance_policy_lines_mat WHERE policy_no IS NOT NULL GROUP BY policy_no) q")
    stats["insurance_policies"] = cur.fetchone()["n"]
    cur.execute("SELECT COUNT_BIG(*) AS n FROM (SELECT policy_no FROM ai.insurance_policy_lines_mat WHERE policy_no IS NOT NULL AND effective_end_j IS NOT NULL GROUP BY policy_no) q")
    stats["insurance_with_end_date"] = cur.fetchone()["n"]

    # ---- cheques on the notes accounts ----
    cur.execute(_CHECK_LINE_SELECT)
    rows, jal_needed = [], set()
    for r in cur.fetchall():
        p = parse_check(r["text_all"])
        if not p:
            continue
        # ملاک سررسید (تعریف تأییدشده حسابدار): تاریخ صریح «سررسید»، در نبودش تاریخ چک ذکرشده در شرح
        due_j = p["due_date_j"] or p["date_on_text_j"]
        if due_j:
            jal_needed.add(due_j)
        debit, credit = _f(r["debit"]), _f(r["credit"])
        amount = debit if debit else credit
        if r["sl_code"] == "111303":
            side = "دریافت" if debit else "وصول/عودت"
        else:
            side = "صدور" if credit else "برداشت/وصول"
        rows.append((
            int(r["line_id"]), int(r["voucher_id"]), r["voucher_number"], r["voucher_date"], r["jalali_date"],
            r["fiscal_year"], CHECK_DIRECTION.get(r["sl_code"], ""), r["sl_code"], r["sl_title"],
            r["counterparty_dl_code"], r["counterparty_name"], p["check_no"], p["bank_name"], p["holder_name"],
            p["action"], debit, credit, p["date_on_text_j"], due_j, p["due_date_source"], None,
            amount, side, p["status_keyword"], p["extra_check_count"], p["parse_status"], (r["text_all"] or "")[:400],
        ))
    cal2 = _calendar_map(conn, jal_needed)
    rows = [row[:18] + (cal2.get(row[16]) if row[16] else None,) + row[19:] for row in rows]
    cur.execute(_CHECKS_TABLE_DDL)
    _insert(cur, "ai.checks_mat", _CHECKS_COLS, rows)
    stats["checks"] = len(rows)
    stats["checks_with_due"] = sum(1 for r in rows if r[17])

    # ---- duplicate person/company tafsilis ----
    cur.execute(_DL_SELECT)
    dls = cur.fetchall()
    cur.execute(_DL_STATS_SELECT)
    stats_dl = {r["counterparty_dl_code"]: r for r in cur.fetchall()}
    items = []
    for r in dls:
        key = party_name_key(r["dl_title"])
        if len(key.replace(" ", "")) >= 4:
            items.append({"dl_code": r["dl_code"], "name_key": key, "row": r})
    groups = find_duplicate_groups(items)
    cur.execute(_DUP_TABLE_DDL)
    drows = []
    for gid, group in enumerate(groups, 1):
        anchor = min(group, key=lambda g: g["dl_code"])
        anchor_key = anchor["name_key"]
        anchor_packed, anchor_len = anchor_key.replace(" ", ""), len(anchor_key.replace(" ", ""))
        for it in group:
            r = it["row"]
            st = stats_dl.get(r["dl_code"])
            if it["name_key"] == anchor_key:
                match_type = "exact" if normalize_party_name(anchor["row"]["dl_title"]) == normalize_party_name(r["dl_title"]) else "token_swap"
                score = 1.0
            else:
                match_type = "fuzzy"
                dist = _levenshtein(it["name_key"].replace(" ", ""), anchor_packed, anchor_len)
                score = max(0.0, 1.0 - dist / max(anchor_len, 1))
            drows.append((
                r["dl_code"], r["dl_title"], it["name_key"], entity_kind(r["dl_type_id"]), r["dl_type"], r["party_id"],
                gid, len(group), match_type, round(score, 3),
                st["voucher_count"] if st else 0, st["first_activity_date"] if st else None,
                st["last_activity_date"] if st else None, st["total_debit"] if st else 0,
                st["total_credit"] if st else 0, st["balance_net_debit"] if st else 0,
            ))
    _insert(cur, "ai.party_duplicates_mat", _DUP_COLS, drows)
    stats["duplicate_groups"] = len(groups)
    stats["duplicate_members"] = len(drows)

    cur.execute(_ROLLUP_DDL)
    cur.execute(_INDEX_DDL)
    for view_sql in _VIEWS:
        cur.execute(view_sql)
    return stats


def main() -> int:
    """Standalone run (same toggling as apply.py: READ_ONLY is lifted for the duration)."""
    import os
    import pymssql

    host = os.environ.get("RAHKARAN_HOST", "127.0.0.1")
    port = int(os.environ.get("RAHKARAN_PORT", "14330"))
    db = os.environ.get("RAHKARAN_DB", "MehvarGostar")
    master = pymssql.connect(host, user="sa", password=os.environ["RAHKARAN_SA_PASSWORD"], database="master", port=port,
                             charset="UTF-8", login_timeout=30, autocommit=True)
    mcur = master.cursor()
    mcur.execute("SELECT is_read_only FROM sys.databases WHERE name = %s", (db,))
    was_ro = bool(mcur.fetchone()[0])
    if was_ro:
        mcur.execute(f"ALTER DATABASE [{db}] SET READ_WRITE WITH ROLLBACK IMMEDIATE")
    try:
        conn = pymssql.connect(host, user="sa", password=os.environ["RAHKARAN_SA_PASSWORD"], database=db, port=port,
                               charset="UTF-8", login_timeout=30, timeout=600, autocommit=True)
        try:
            print("materialized:", materialize(conn))
        finally:
            conn.close()
    finally:
        if was_ro:
            mcur.execute(f"ALTER DATABASE [{db}] SET READ_ONLY WITH ROLLBACK IMMEDIATE")
        master.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
