"""Builds the human review workbook (eval/correspondence_pilot/review.xlsx)."""

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from common import OUT, load

letters, docs, labels = load("letters.json"), load("docs.json"), load("labels.json")
links, search = load("links.json"), load("search.json")
by_id = {l["id"]: l for l in letters}
book = Workbook()


def sheet(title, header, rows, widths, verdict_columns=()):
    ws = book.create_sheet(title)
    ws.sheet_view.rightToLeft = True
    ws.append(header)
    for row in rows:
        ws.append([str(c)[:30000] if isinstance(c, str) else c for c in row])
    for index, width in enumerate(widths):
        ws.column_dimensions[ws.cell(1, index + 1).column_letter].width = width
    for cell in ws[1]:
        cell.font, cell.fill = Font(bold=True), PatternFill("solid", fgColor="DDEBF7")
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            if isinstance(cell.value, str) and cell.value.startswith("="):
                cell.data_type = "s"
    ws.freeze_panes, ws.auto_filter.ref = "B2", ws.dimensions
    if verdict_columns and rows:
        rule = DataValidation(type="list", formula1='"درست,غلط"', allow_blank=True)
        ws.add_data_validation(rule)
        for column in verdict_columns:
            rule.add(f"{column}2:{column}{len(rows) + 1}")


def text_of(letter):
    scans = "\n".join(p["text"] for d in docs if d["letter"] == letter["id"] and d["kind"] == 5 for p in d["pages"])
    return (letter["body"] or scans)[:1200]


rows = []
for l in letters:
    v = labels.get(l["id"], {})
    conf = v.get("confidence") or {}
    rows.append([l["number"], l["date"], "وارده" if l["etc"] == 539 else "تولید شرکت", l["subject"],
                 v.get("topic", ""), None, v.get("type", ""), None, v.get("status", ""), None, v.get("risk", ""), None,
                 v.get("party", ""), v.get("party_type", ""), v.get("summary", ""), v.get("deadline", ""), v.get("amount", ""),
                 min((x for x in conf.values() if isinstance(x, (int, float))), default=""), text_of(l)])
sheet("نامه‌ها", ["شماره", "تاریخ (میلادی)", "جهت", "موضوع", "دسته", "دسته؟", "نوع", "نوع؟", "وضعیت", "وضعیت؟", "ریسک", "ریسک؟",
                  "طرف", "نوع طرف", "خلاصه", "مهلت", "مبلغ", "کمترین اطمینان", "ابتدای متن"], rows,
      [14, 12, 10, 40, 22, 8, 16, 8, 18, 8, 14, 8, 24, 16, 50, 14, 16, 10, 80], ("F", "H", "J", "L"))
sheet("زنجیره", ["از نامه", "موضوع", "شماره‌ی ارجاع‌شده", "به نامه", "درست؟", "داخل نمونه", "اطمینان"],
      [[by_id[x["from"]]["number"], by_id[x["from"]]["subject"], x["ref"], x["to_subject"], None,
        "بله" if x["in_sample"] else "خیر", "کم" if x["confidence"] == "low" else "بالا"] for x in links], [16, 55, 26, 55, 8, 10, 8], ("E",))
sheet("جست‌وجو", ["پرسش", "رتبه", "شماره", "موضوع", "امتیاز", "مرتبط؟"],
      [[r["question"], r["rank"], r["number"], r["subject"], r["score"], None] for r in search], [40, 6, 16, 70, 8, 10])
sheet("پیوست‌ها", ["شماره‌ی نامه", "نوع", "پسوند", "وضعیت", "صفحه", "OCR شده", "متن استخراج‌شده"],
      [[by_id[d["letter"]]["number"], "اسکن" if d["kind"] == 5 else "ضمیمه", d.get("ext", ""), d["status"], len(d["pages"]),
        sum(1 for p in d["pages"] if p.get("ocr")), "\n".join(p["text"] for p in d["pages"])[:1500]] for d in docs
       if d["letter"] in by_id], [14, 8, 8, 12, 6, 8, 100])
del book["Sheet"]
book.save(OUT / "review.xlsx")
print("written", OUT / "review.xlsx")
