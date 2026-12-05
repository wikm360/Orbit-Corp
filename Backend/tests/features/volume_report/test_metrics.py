"""Central metrics engine tests (فاز ۱): traffic lights, decorate_evm, forecast accuracy. No DB, no files."""

from app.features.volume_report import metrics


def test_traffic_light_bands_and_missing():
    light = metrics.traffic_light
    assert light("0.67", 0.9, 1.1) == "red"
    assert light("0.95", 0.9, 1.1) == "yellow"
    assert light("1.08", 0.9, 1.1) == "yellow"  # 0.9 ≤ x < 1.1 is the yellow band (همان باند سند مدیریتی)
    assert light("1.15", 0.9, 1.1) == "green"
    assert light(1.1, 0.9, 1.1) == "green"  # at the yellow edge it is green
    assert light(None, 0.9, 1.1) is None  # missing is not red
    assert light(float("nan"), 0.9, 1.1) is None


def test_margin_state():
    assert metrics.margin_state("-5") == "red"
    assert metrics.margin_state("0") == "green"
    assert metrics.margin_state("12.5") == "green"
    assert metrics.margin_state(None) is None


def test_decorate_evm_adds_statuses_and_margin_at_all_levels():
    evm = {"actual": {
        "holding": {"pv": "100", "ev": "80", "ev_net": "70", "ac": "90", "spi": "0.80", "cpi": "0.78", "projects": 2},
        "companies": [{
            "company_id": "c1", "company": "الف",
            "total": {"spi": "1.20", "cpi": None, "ev": "60", "ac": "50"},
            "projects": [
                {"project": "پ1", "spi": "0.50", "cpi": "1.50", "ev": "60", "ac": "50"},
                {"project": "پ2", "spi": None, "cpi": None, "ev": None, "ac": None},
            ],
        }],
    }}
    out = metrics.decorate_evm(evm, {"cpi_red_below": 0.9, "cpi_yellow_below": 1.1})
    holding = out["actual"]["holding"]
    assert holding["spi_status"] == "red" and holding["cpi_status"] == "red"
    assert holding["margin"] == "-10.00" and holding["margin_state"] == "red"
    company = out["actual"]["companies"][0]
    assert company["total"]["spi_status"] == "green"
    assert company["total"]["cpi_status"] is None  # cpi missing → no colour, never a red light
    first, second = company["projects"]
    assert first["spi_status"] == "red" and first["cpi_status"] == "green"
    assert first["margin"] == "10.00" and first["margin_state"] == "green"
    assert second["spi_status"] is None and second["margin"] is None


def test_forecast_errors_signed_percent():
    pairs = [
        {"company_id": "c1", "project": "پ", "period_end": "2026-11-15", "forecast": "120", "actual": "100"},
        {"company_id": "c1", "project": "پ", "period_end": "2026-11-22", "forecast": "80", "actual": "100"},
        {"company_id": "c1", "project": "پ", "period_end": "2026-11-29", "forecast": "50", "actual": "0"},
    ]
    errors = metrics.forecast_errors(pairs)
    assert errors[0]["error_pct"] == 20.0  # forecast above actual → خوش‌بین
    assert errors[1]["error_pct"] == -20.0  # forecast below actual → بدبین
    assert errors[2]["error_pct"] is None  # actual 0: no percentage instead of an explosion


def test_forecast_accuracy_bias_mae_and_streak():
    errors = [{"error_pct": 5}, {"error_pct": 25}, {"error_pct": 34}, {"error_pct": 20}]
    accuracy = metrics.forecast_accuracy(errors, alert_pct=15, streak_weeks=3)
    assert accuracy["bias_pct"] == 21.0
    assert accuracy["mae_pct"] == 21.0
    assert accuracy["weeks"] == 4 and accuracy["weeks_measured"] == 4
    assert accuracy["alert_streak_weeks"] == 3 and accuracy["alert_streak_kind"] == "optimistic"

    mixed = [{"error_pct": 25}, {"error_pct": -30}, {"error_pct": 25}]
    flipped = metrics.forecast_accuracy(mixed, alert_pct=15, streak_weeks=3)
    assert flipped["alert_streak_weeks"] is None and flipped["alert_streak_kind"] is None  # sign flip breaks it
    assert flipped["bias_pct"] == 6.7

    quiet = [{"error_pct": 5}, {"error_pct": 10}, {"error_pct": 5}]
    assert metrics.forecast_accuracy(quiet, alert_pct=15, streak_weeks=3)["alert_streak_weeks"] is None

    with_missing = [{"error_pct": None}, {"error_pct": 20}]
    assert metrics.forecast_accuracy(with_missing, alert_pct=15, streak_weeks=3)["alert_streak_weeks"] is None


def test_window_periods_keeps_the_last_n_distinct():
    periods = ["2026-11-01", "2026-11-08", "2026-11-15", "2026-11-22"]
    assert metrics.window_periods(periods, 2) == {"2026-11-15", "2026-11-22"}
    assert len(metrics.window_periods(periods, 8)) == 4
