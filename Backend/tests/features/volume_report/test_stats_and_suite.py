"""Unit tests for Analytics Suite statistical primitives (`stats.py`) and `/volume-reports/suite/overview` API."""

import math
import uuid

import pytest

from app.core.config import get_settings
from app.features.volume_report.analytics_suite import stats
from app.features.volume_report.router import router as vr_router
from app.main import app


def test_descriptive_and_iqr_and_mad():
    assert stats.percentile([], 50) is None
    assert stats.median([10, 2, 8, 4, 6]) == 6.0
    assert stats.median([None, 1, 3, float("nan")]) == 2.0
    q1, q3, span = stats.iqr([1, 2, 3, 4, 5, 6, 7, 8, 9])
    assert q1 == 3.0 and q3 == 7.0 and span == 4.0
    assert stats.mad([1, 1, 2, 2, 4, 6, 9]) == 1.0
    mu, sd = stats.mean_std([2, 4, 4, 4, 5, 5, 7, 9], sample=False)
    assert math.isclose(mu, 5.0) and math.isclose(sd, 2.0)
    assert stats.mean_std([5.0], sample=True) == (5.0, None)


def test_modified_z_scores_detects_extreme_outlier_even_when_mad_is_zero():
    scores = stats.modified_z_scores([15_000_000, 15_000_000, 15_000_000, 15_000_000, 80_000_000, None])
    assert scores[5] is None
    assert scores[0] == 0.0
    assert scores[4] is not None and scores[4] > 3.0  # extreme rate outlier still flagged via meanAD fallback

    normal = stats.modified_z_scores([10, 11, 10, 12, 11, 90])
    assert normal[5] is not None and normal[5] > 10.0
    assert stats.modified_z_scores([10, 20]) == [None, None]  # < 3 observations


def test_forecast_metrics_wape_mape_mpe_rmse_and_theils_u():
    forecasts = [120, 110, 130, 140]
    actuals = [100, 100, 100, 100]
    assert math.isclose(stats.mpe(forecasts, actuals), 25.0)
    assert math.isclose(stats.mape(forecasts, actuals), 25.0)
    assert math.isclose(stats.wape(forecasts, actuals), 25.0)
    assert stats.rmse(forecasts, actuals) is not None and stats.rmse(forecasts, actuals) > 25.0

    # WAPE stays sane when a tiny project has a huge percentage error
    assert math.isclose(stats.wape([1000, 10], [1000, 1]), (9 / 1001) * 100.0, rel_tol=1e-6)

    # Theil's U < 1 when forecast beats naive persistence, > 1 when worse
    good_u = stats.theils_u([100, 120, 140, 160], [100, 118, 142, 159])
    bad_u = stats.theils_u([100, 200, 50, 300], [100, 105, 110, 115])
    assert good_u is not None and good_u < 0.2
    assert bad_u is not None and bad_u > 5.0


def test_herfindahl_hhi_and_pearson_correlation_with_p_value():
    assert math.isclose(stats.herfindahl_hhi([100]), 1.0)  # monopoly
    assert math.isclose(stats.herfindahl_hhi([25, 25, 25, 25]), 0.25)  # equal split
    assert stats.herfindahl_hhi([0, None]) is None

    # Strong positive correlation (n=10) → r ≈ 1, p < 0.001
    xs = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    ys = [2.1, 3.9, 6.2, 8.0, 9.8, 12.1, 14.0, 15.9, 18.2, 20.0]
    r, p, n = stats.pearson_corr(xs, ys)
    assert n == 10 and r is not None and r > 0.99 and p is not None and p < 1e-6

    # Uncorrelated symmetric pattern → r ≈ 0, p high
    r0, p0, n0 = stats.pearson_corr([-2, -1, 0, 1, 2], [4, 1, 0, 1, 4])
    assert n0 == 5 and r0 is not None and abs(r0) < 1e-9 and p0 is not None and p0 > 0.99


def test_deterministic_correlated_normal_sampling():
    seed = stats.deterministic_seed("proj-1", "rep-1")
    a = stats.normal_pair_sample(1500, 0.8, 0.15, 1.05, 0.10, rho=0.65, seed=seed)
    b = stats.normal_pair_sample(1500, 0.8, 0.15, 1.05, 0.10, rho=0.65, seed=seed)
    assert a == b  # exact repeatability
    r, p, n = stats.pearson_corr([x for x, _ in a], [y for _, y in a])
    assert n == 1500 and r is not None and 0.55 < r < 0.75 and p is not None and p < 1e-10


@pytest.mark.asyncio
async def test_suite_overview_endpoint_and_access_control(client):
    if not any(getattr(r, "path", "").startswith(f"{get_settings().api_prefix}/volume-reports") for r in app.routes):
        app.include_router(vr_router, prefix=get_settings().api_prefix)

    async def reg(email):
        res = (await client.post("/api/v1/auth/register", json={"email": email, "password": "supersecret"})).json()
        return {"Authorization": f"Bearer {res['access_token']}"}, res["user"]["id"]

    admin, _ = await reg("suite-owner@example.com")
    leader, leader_id = await reg("suite-leader@example.com")
    outsider, _ = await reg("suite-outsider@example.com")
    team_id = (await client.post("/api/v1/teams", json={"name": "suite-t"}, headers=admin)).json()["id"]
    await client.post(f"/api/v1/teams/{team_id}/members", json={"user_id": leader_id, "role": "leader"}, headers=admin)
    project_id = (await client.post(f"/api/v1/teams/{team_id}/projects", json={"name": "suite-p"}, headers=leader)).json()["id"]

    # Access control: outsider 403, missing project 404
    assert (await client.get(f"/api/v1/volume-reports/suite/overview?project_id={project_id}", headers=outsider)).status_code == 403
    assert (await client.get(f"/api/v1/volume-reports/suite/overview?project_id={uuid.uuid4()}", headers=leader)).status_code == 404

    res = await client.get(f"/api/v1/volume-reports/suite/overview?project_id={project_id}", headers=leader)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["project_id"] == project_id
    assert body["selected_report"] is None
    assert len(body["modules"]) == 7
    assert {m["key"] for m in body["modules"]} == {"audit", "evm-risk", "revenue", "fleet", "costs", "forecasting", "portfolio"}
