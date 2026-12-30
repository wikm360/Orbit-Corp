"""Multi-axis labels + extraction for every pilot letter, one call per letter with a closed list of values."""

import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

import api
from common import OUT, load, save

TOPICS = ["صورت‌وضعیت و مالی", "تعدیل و مابه‌التفاوت", "ضمانت‌نامه و تضامین", "بیمه و مفاصاحساب", "قرارداد و امور حقوقی",
          "برنامه زمان‌بندی و تأخیرات", "فنی و مهندسی و نقشه", "کیفیت و آزمایشگاه", "HSE و محیط زیست", "منابع انسانی",
          "ماشین‌آلات و تجهیزات", "تدارکات، مصالح و سوخت", "پیمانکاران فرعی", "تحویل و خاتمه کار", "گزارش و صورتجلسه", "اداری و عمومی"]
TYPES = ["درخواست", "ابلاغ", "صورتجلسه", "اخطار/اعتراض", "پاسخ", "گزارش/ارسال مدارک", "اطلاع‌رسانی", "دعوت‌نامه"]
PARTIES = ["کارفرما", "مشاور", "پیمانکار فرعی/تأمین‌کننده", "بانک", "بیمه/تأمین اجتماعی", "شرکت هم‌گروه", "نهاد دولتی", "داخلی", "نامشخص"]
STATUS = ["نیاز به اقدام", "فقط جهت اطلاع", "پاسخ به نامه‌ی قبلی"]
RISK = ["عادی", "ادعا یا تأخیر", "اخطار یا جریمه", "ریسک مالی"]

PROMPT = f"""تو دبیرخانه‌ی یک شرکت پیمانکار راه‌سازی هستی. نامه‌ی زیر را دسته‌بندی کن و فقط یک JSON برگردان با این کلیدها:
"topic": یکی از {json.dumps(TOPICS, ensure_ascii=False)}
"type": یکی از {json.dumps(TYPES, ensure_ascii=False)}
"party_type": نوع طرف مقابل، یکی از {json.dumps(PARTIES, ensure_ascii=False)}
"party": نام طرف مقابل یا ""
"status": یکی از {json.dumps(STATUS, ensure_ascii=False)}
"risk": یکی از {json.dumps(RISK, ensure_ascii=False)}
"summary": خلاصه‌ی یک‌جمله‌ای فارسی
"refs": فهرست شماره‌ی نامه‌هایی که متن صریحاً به آن‌ها ارجاع داده (پیرو، بازگشت به، عطف به)، دقیقاً همان‌طور که نوشته شده
"deadline": مهلت صریحِ ذکرشده در متن یا ""
"amount": مبلغ صریح با واحد یا ""
"confidence": {{"topic": 0..1, "type": 0..1, "status": 0..1, "risk": 0..1}}
چیزی را که در متن نیست حدس نزن.

"""


def scan_text(docs, letter_id):
    return "\n".join(p["text"] for d in docs if d["letter"] == letter_id and d["kind"] == 5 for p in d["pages"] if p["text"])


def main():
    letters, docs = load("letters.json"), load("docs.json")
    done = load("labels.json") if (OUT / "labels.json").exists() else {}

    lock = threading.Lock()

    def one(letter):
        if letter["id"] in done:
            return
        text = letter["body"] or scan_text(docs, letter["id"])
        incoming = letter["etc"] == 539
        head = (f"جهت: {'وارده' if incoming else 'تولیدشده در شرکت'}\nشماره: {letter['number']}\nتاریخ: {letter['date']}\n"
                f"موضوع: {letter['subject']}\n{'فرستنده' if incoming else 'گیرنده'}: "
                f"{letter.get('sender') or letter.get('recipient') or letter.get('receivers') or ''}\n"
                f"شماره‌ی نامه‌ی مبدأ: {letter.get('origin_no', '')}\nمتن:\n{text[:3000]}")
        try:
            answer = api.chat("classify", PROMPT + head, max_tokens=600, est_in=len(PROMPT + head), json_mode=True)
            value = json.loads(answer[answer.index("{"):answer.rindex("}") + 1])
            with lock:  # save every paid answer at once: an interrupted run must not pay twice
                done[letter["id"]] = value
                save("labels.json", done)
        except api.BudgetExceeded:
            pass
        except Exception as exc:  # noqa: BLE001
            print("failed", letter["id"], type(exc).__name__)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(one, letters[:int(sys.argv[1])] if len(sys.argv) > 1 else letters))
    save("labels.json", done)
    print("labelled", len(done), "of", len(letters), f"spent {api.spent():.4f} USD")


main()
