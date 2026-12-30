"""Reply chains: letter numbers quoted in a text are matched against the numbers of ALL letters in Farzin (free).

A structured number ("CHGL-EX-05-1572", "ص/1405/800") matches on its segments in any order (right-to-left text flips
them). A bare number ("46846") is accepted only when exactly one letter of the preceding 18 months carries it, and is
marked "low" confidence. Contract numbers are not letter references.
"""

import re
from datetime import date, timedelta

from common import clean, load, save, sql_json

REF = re.compile(r"(?:شماره|نامه)\s*[:：]?\s*([A-Za-z0-9آ-ی.]{0,14}(?:[/\-][A-Za-z0-9آ-ی.]{1,14}){1,4}|\d{3,7})")
CONTRACT = re.compile(r"قرارداد|م\s*ت\s*ن")


def tidy(text: str) -> str:
    return re.sub(r"\s*([/\-])\s*", r"\1", clean(text))


def key(number: str) -> str:
    number = tidy(number).strip(" .()").upper()
    if CONTRACT.search(number):
        return ""
    if number.isdigit():
        return number if 3 <= len(number) <= 7 else ""
    parts = [p for p in re.split(r"[/\-\s]+", number) if p]
    return "/".join(sorted(parts)) if sum(map(len, parts)) >= 6 and any(c.isdigit() for c in number) else ""


def main():
    letters, labels, docs = load("letters.json"), load("labels.json"), load("docs.json")
    every = sql_json("""select 538 etc, EntityCode code, coalesce(nullif(ExportEntityNumber,''), EntityNumber) n, null o,
        coalesce(nullif(DocSubject,''), subject) s, convert(char(10), coalesce(ExportDate, CreationDate), 23) d from Entity_public_letter
        union all select 539, EntityCode, ImportEntityNumber, ImportOriginNO, DocSubject, convert(char(10), ImportDate, 23)
        from Entity_public_import""")
    index = {}
    for row in every:
        for number in (row.get("n"), row.get("o")):
            if number and (k := key(number)):
                index.setdefault(k, {})[f"{row['etc']}-{row['code']}"] = (clean(row.get("s")), row.get("d") or "")
    links, quoted = [], 0
    sample = {x["id"] for x in letters}
    for letter in letters:
        text = letter["body"] or "\n".join(
            p["text"] for d in docs if d["letter"] == letter["id"] and d["kind"] == 5 for p in d["pages"])
        refs = {r for r in (labels.get(letter["id"], {}).get("refs") or []) if isinstance(r, str)} | set(REF.findall(tidy(text)))
        own = {key(letter.get("number") or ""), key(letter.get("origin_no") or "")}
        keys = {k: r for r in refs if (k := key(r)) and k not in own}
        quoted += len(keys)
        earliest = str(date.fromisoformat(letter["date"]) - timedelta(days=550))
        for k, raw in keys.items():
            targets = {i: v for i, v in index.get(k, {}).items()
                       if i != letter["id"] and v[1] <= letter["date"] and (not k.isdigit() or v[1] >= earliest)}
            if len(targets) == 1:
                (target, (subject, _)), = targets.items()
                links.append({"from": letter["id"], "to": target, "ref": raw, "to_subject": subject,
                              "confidence": "low" if k.isdigit() else "high", "in_sample": target in sample})
    save("links.json", links)
    linked = {l["from"] for l in links}
    cue = [l for l in letters if re.search("پیرو|بازگشت|عطف", l["body"])]
    print("quoted refs", quoted, "links", len(links), "low", sum(l["confidence"] == "low" for l in links),
          "letters linked", len(linked), "| letters saying پیرو/بازگشت/عطف", len(cue), "of which linked",
          sum(l["id"] in linked for l in cue))


main()
