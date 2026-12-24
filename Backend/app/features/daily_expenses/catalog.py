"""Expense-moein catalog seed + the deterministic part of expense classification.

The 1117xx family («کار در جریان ساخت») carries ~all project costs booked from vendor invoices (measured on the
real ledger: 2 507 of 2 7xx debit lines of person-credit vouchers in 1405). The list below is that family as it
exists in the real chart, with the word the accountants use for it in descriptions («خوراکی»، «مصرفی»، «حمل»…) and
what level 5 holds on its debit line (`person` = the payee, `equipment` = a machine cost-center — v1 leaves those
for the user, flagged). Payroll / depreciation / bank-fee moeins of the family are seeded DISABLED: they are never
a vendor invoice, so the model must not be offered them.
"""

from dataclasses import dataclass

from app.core.text_normalization import norm_key


@dataclass(frozen=True)
class MoeinSeed:
    code: str
    title: str
    label: str
    l5_kind: str = "person"
    enabled: bool = True


# (code, real title, description word, level-5 kind, enabled)
SEED: tuple[MoeinSeed, ...] = (
    MoeinSeed("111720", "خوراک و پذیرایی", "خوراکی"),
    MoeinSeed("111751", "لوازم و مواد مصرفی", "مصرفی"),
    MoeinSeed("111756", "حمل و نقل و انبارداری", "حمل"),
    MoeinSeed("111721", "ایاب و ذهاب", "ایاب و ذهاب"),
    MoeinSeed("111722", "پوشاک و لوازم ایمنی", "لوازم ایمنی"),
    MoeinSeed("111723", "بهداشت، درمان، آموزشی و ورزشی رفاهی", "درمان"),
    MoeinSeed("111731", "کمک‌های غیرنقدی", "کمک غیرنقدی"),
    MoeinSeed("111732", "هزینه آموزش", "آموزش"),
    MoeinSeed("111734", "هزینه ورزش", "ورزش"),
    MoeinSeed("111750", "حق‌الزحمه پیمانکاران", "حق‌الزحمه"),
    MoeinSeed("111752", "اجاره ماشین‌آلات و تجهیزات", "اجاره ماشین آلات"),
    MoeinSeed("111753", "اجاره وسایط نقلیه", "اجاره خودرو"),
    MoeinSeed("111757", "مواد مصرفی ناریه", "مواد ناریه"),
    MoeinSeed("111758", "بیمه و مالیات و عوارض", "بیمه و عوارض"),
    MoeinSeed("111759", "هزینه اجاره محل و مهمانسرا", "اجاره محل"),
    MoeinSeed("111760", "بیمه قراردادهای طرح‌های عمرانی", "بیمه قرارداد"),
    MoeinSeed("111761", "آب و برق و گاز مصرفی", "آب و برق و گاز"),
    MoeinSeed("111762", "چاپ و آگهی و تکثیر", "چاپ"),
    MoeinSeed("111763", "هزینه پست و تلگراف و تلفن و اینترنت", "تلفن و اینترنت"),
    MoeinSeed("111764", "هزینه نرم‌افزارهای مهندسی و صنعتی", "نرم‌افزار"),
    MoeinSeed("111765", "هزینه‌های آزمایشگاهی", "آزمایشگاه"),
    MoeinSeed("111770", "مواد و مصالح (شن و ماسه)", "مصالح شن و ماسه"),
    MoeinSeed("111771", "مواد و مصالح (سیمان)", "مصالح سیمان"),
    MoeinSeed("111772", "مواد و مصالح (میلگرد و آهن‌آلات)", "مصالح آهن آلات"),
    MoeinSeed("111773", "مواد و مصالح (قیر 60*70)", "مصالح قیر"),
    MoeinSeed("111774", "مواد و مصالح (قیر ام سی دو)", "مصالح قیر"),
    MoeinSeed("111775", "مواد و مصالح (آسفالت)", "مصالح آسفالت"),
    MoeinSeed("111776", "مواد و مصالح (بیس)", "مصالح بیس"),
    MoeinSeed("111777", "مواد و مصالح (بتن)", "مصالح بتن"),
    MoeinSeed("111778", "مواد و مصالح (سایر)", "مصالح"),
    MoeinSeed("111783", "تعمیر و نگهداری ساختمان", "تعمیر ساختمان"),
    MoeinSeed("111784", "تعمیر و نگهداری لوازم اداری و اثاثیه", "تعمیر لوازم اداری"),
    MoeinSeed("111785", "حق‌المشاوره و کارشناسی", "مشاوره"),
    # level 5 = a machine (41/42/43xxxx) on these — the equipment is not resolved in v1 (flagged, left empty).
    MoeinSeed("111780", "تعمیر و نگهداری ماشین‌آلات سنگین", "قطعات ماشین آلات", "equipment"),
    MoeinSeed("111781", "تعمیر و نگهداری وسایط نقلیه سبک", "قطعات خودرو", "equipment"),
    MoeinSeed("111755", "هزینه سوخت", "سوخت", "equipment"),
    MoeinSeed("111782", "تعمیر و نگهداری تاسیسات و کارخانجات", "تعمیر تاسیسات", "equipment"),
    MoeinSeed("111787", "بیمه‌نامه ماشین‌آلات", "بیمه ماشین آلات", "equipment"),
    # Never a vendor invoice (payroll, depreciation, bank fees…) — kept disabled so the classifier can't pick them.
    MoeinSeed("111704", "حقوق و مزایای شغل", "حقوق", enabled=False),
    MoeinSeed("111705", "اضافه کاری و نوبت کاری", "اضافه کاری", enabled=False),
    MoeinSeed("111706", "فوق‌العاده ماموریت و هزینه سفر", "ماموریت", enabled=False),
    MoeinSeed("111707", "بیمه سهم کارفرما", "بیمه کارفرما", enabled=False),
    MoeinSeed("111708", "عیدی و پاداش سالیانه", "عیدی", enabled=False),
    MoeinSeed("111710", "مزایای پایان خدمت، مرخصی و سنوات", "سنوات", enabled=False),
    MoeinSeed("111712", "هزینه تنزیل", "تنزیل", enabled=False),
    MoeinSeed("111724", "کمک‌هزینه و هدایا", "هدیه", enabled=False),
    MoeinSeed("111725", "هزینه‌های بانکی", "هزینه بانکی", enabled=False),
    MoeinSeed("111727", "بیمه عمر و حوادث", "بیمه عمر", enabled=False),
    MoeinSeed("111790", "هزینه استهلاک ساختمان", "استهلاک", enabled=False),
    MoeinSeed("111791", "هزینه استهلاک وسائط نقلیه", "استهلاک", enabled=False),
    MoeinSeed("111792", "هزینه استهلاک ماشین‌آلات و تجهیزات", "استهلاک", enabled=False),
    MoeinSeed("111793", "هزینه استهلاک اثاثه و لوازم اداری", "استهلاک", enabled=False),
    MoeinSeed("111794", "هزینه استهلاک ابزارآلات", "استهلاک", enabled=False),
    MoeinSeed("111795", "استهلاک کارخانجات و تاسیسات", "استهلاک", enabled=False),
)


def keyword_norm(text: str | None) -> str:
    return norm_key(text or "")
