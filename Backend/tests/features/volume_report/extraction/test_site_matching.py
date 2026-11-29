"""The review-ahead matching ladder (pipeline.match_site / canonical_site_name): one project must stay one
site across the weekly spellings companies use — date suffixes, week phrases, partner parens, word order."""
from types import SimpleNamespace
from datetime import date

from app.features.volume_report.extraction.income_parser import canonical_site_name
from app.features.volume_report.pipeline import match_site


def _site(name_norm, kind_confirmed=False, created_at=1):
    return SimpleNamespace(name_norm=name_norm, name=name_norm, kind_confirmed=kind_confirmed, created_at=created_at)


def test_canonical_name_drops_the_weekly_decorations():
    assert canonical_site_name("حمل مواد معدنی معدن 3 گل گهر در 1405/08/25 لغایت") == "حمل مواد معدنی معدن 3 گل گهر"
    assert canonical_site_name("معابر سیرجان در هفته اول آذر") == "معابر سیرجان"
    assert canonical_site_name("معابر سیرجان در هفته اول و دوم") == "معابر سیرجان"
    assert canonical_site_name("بهسازی محور زرند -کوهبنان(گلومک)18الی 24") == "بهسازی محور زرند کوهبنان گلومک"
    assert canonical_site_name("عملیات خاکی احداث سنگ شکن جدید - کانی مس ( 1 - 10 آبان ماه )") == \
        "عملیات خاکی احداث سنگ شکن جدید کانی مس"


def test_match_ladder_exact_paren_canonical_prefix():
    keeper = _site("معدن دولومیت")
    # exact
    assert match_site([keeper], "معدن دولومیت")[0:2] == (keeper, "exact")
    # canonical: this week's spelling carries a date / week phrase, last week's site is the same project
    dated = _site("حمل مواد معدنی معدن 3 گل گهر در 1405/08/25 لغایت")
    assert match_site([keeper := _site("حمل مواد معدنی معدن 3 گل گهر")], dated.name_norm)[:2] == (keeper, "canonical")
    # prefix: the actual sheet names the mine's partner after the project name
    assert match_site([keeper := _site("معدن دولومیت")], "معدن دولومیت دایا اطلس نصر")[:2] == (keeper, "prefix")


def test_match_never_folds_two_candidates_or_unrelated_names():
    # two candidate sites are prefix-hits and neither is exact: no rule may pick one
    plain, other = _site("معدن دولومیت"), _site("معدن دولومیت دایا")
    assert match_site([plain, other], "معدن دولومیت دایا اطلس نصر")[0] is None
    assert match_site([_site("معدن دولومیت")], "باطله برداری معدن 3 گل گهر")[0] is None  # nothing in common
    # "معدن 3" is too short to prefix-swallow "باطله برداری معدن 3 گل گهر"
    assert match_site([_site("معدن 3")], "باطله برداری معدن 3 گل گهر")[0] is None


def test_period_type_of_report_does_not_affect_the_ladder():
    # the ladder is name-only; a sanity check that week phrases with a month still strip
    assert canonical_site_name("گزارش هفتگی معابر سیرجان در هفته سوم آبان 1405") == "گزارش هفتگی معابر سیرجان"
