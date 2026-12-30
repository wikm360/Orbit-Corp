"""Embeds letter + attachment text (cached) and runs a few sample questions to judge retrieval quality."""

import math

import api
from common import OUT, load, save

CHUNK, OVERLAP, MAX_CHUNKS_PER_SOURCE = 1500, 200, 4
QUESTIONS = [
    "صورتجلسه ژئوتکنیک راه چنگوله",
    "درخواست تمدید مدت قرارداد به دلیل تأخیر",
    "ضمانت‌نامه بانکی",
    "مشکلات ایمنی و HSE که مشاور یا کارفرما تذکر داده",
    "مفاصاحساب بیمه تأمین اجتماعی",
    "تأخیر در پرداخت صورت‌وضعیت",
]


def chunks(text: str) -> list[str]:
    return [text[i:i + CHUNK] for i in range(0, len(text), CHUNK - OVERLAP)][:MAX_CHUNKS_PER_SOURCE] if text.strip() else []


def main():
    letters, docs = load("letters.json"), load("docs.json")
    items = []
    for letter in letters:
        head = f"موضوع: {letter['subject']}\n"
        parts = chunks(letter["body"]) or [""]
        for doc in docs:
            if doc["letter"] == letter["id"]:
                parts += chunks("\n".join(p["text"] for p in doc["pages"] if p["text"]))
        items += [{"letter": letter["id"], "text": head + part} for part in dict.fromkeys(parts)]
    cache = load("vectors.json") if (OUT / "vectors.json").exists() else {}
    wanted = [t for t in dict.fromkeys([i["text"] for i in items] + QUESTIONS) if t not in cache]
    print("chunks", len(items), "to embed", len(wanted))
    try:
        for start in range(0, len(wanted), 32):
            batch = wanted[start:start + 32]
            cache.update(zip(batch, api.embed(batch)))
    finally:
        save("vectors.json", cache)

    def unit(v):
        n = math.sqrt(sum(x * x for x in v))
        return [x / n for x in v]

    vectors = [(i["letter"], unit(cache[i["text"]])) for i in items if i["text"] in cache]
    by_id = {l["id"]: l for l in letters}
    results = []
    for question in QUESTIONS:
        q, best = unit(cache[question]), {}
        for letter, v in vectors:
            best[letter] = max(best.get(letter, -1), sum(a * b for a, b in zip(q, v)))
        for rank, (letter, score) in enumerate(sorted(best.items(), key=lambda kv: -kv[1])[:5], 1):
            results.append({"question": question, "rank": rank, "letter": letter, "score": round(score, 3),
                            "number": by_id[letter]["number"], "subject": by_id[letter]["subject"]})
    save("search.json", results)
    for r in results:
        if r["rank"] <= 3:
            print(r["question"], "|", r["rank"], r["score"], r["subject"][:80])
    print(f"spent {api.spent():.4f} USD")


main()
