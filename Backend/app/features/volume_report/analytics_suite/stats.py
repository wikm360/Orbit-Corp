"""Pure statistical and probabilistic primitives for Orbit Analytics Suite (no SciPy/NumPy dependency).

Every function is deterministic, None/NaN-safe, and returns None (never 0) when insufficient data is provided.
Used by forensic audit (phase 2), fleet benchmarking (phase 2), Monte Carlo EVM & SPC (phase 3), revenue outlier
detection (phase 3), unit economics & forecasting (phase 4), and portfolio correlation (phase 5).
"""

import hashlib
import math
import random
from collections.abc import Iterable, Sequence

_MAD_CONSISTENCY = 0.6744897501960817  # Φ⁻¹(0.75) for robust Modified Z-Score


def _clean(values: Iterable[float | int | None]) -> list[float]:
    out: list[float] = []
    for v in values:
        if v is None or isinstance(v, bool):
            continue
        f = float(v)
        if math.isfinite(f):
            out.append(f)
    return out


def percentile(values: Sequence[float | int | None], p: float) -> float | None:
    """Linear-interpolated percentile (0 <= p <= 100); None when empty."""
    xs = sorted(_clean(values))
    if not xs:
        return None
    if p <= 0:
        return xs[0]
    if p >= 100:
        return xs[-1]
    pos = (len(xs) - 1) * (p / 100.0)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return xs[lo]
    frac = pos - lo
    return xs[lo] * (1.0 - frac) + xs[hi] * frac


def median(values: Sequence[float | int | None]) -> float | None:
    return percentile(values, 50.0)


def mean_std(values: Sequence[float | int | None], *, sample: bool = True) -> tuple[float | None, float | None]:
    """(mean, std). Sample std requires >= 2 observations; population std works for >= 1."""
    xs = _clean(values)
    n = len(xs)
    if n == 0:
        return None, None
    mu = sum(xs) / n
    if sample and n < 2:
        return mu, None
    denom = (n - 1) if sample else n
    var = sum((x - mu) ** 2 for x in xs) / denom
    return mu, math.sqrt(max(var, 0.0))


def iqr(values: Sequence[float | int | None]) -> tuple[float | None, float | None, float | None]:
    """(q1, q3, iqr = q3 - q1); (None, None, None) when empty."""
    xs = sorted(_clean(values))
    if not xs:
        return None, None, None
    q1 = percentile(xs, 25.0)
    q3 = percentile(xs, 75.0)
    assert q1 is not None and q3 is not None
    return q1, q3, q3 - q1


def mad(values: Sequence[float | int | None]) -> float | None:
    """Median Absolute Deviation: median(|x_i - median(x)|)."""
    xs = _clean(values)
    if not xs:
        return None
    med = median(xs)
    assert med is not None
    return median([abs(x - med) for x in xs])


def modified_z_scores(values: Sequence[float | int | None]) -> list[float | None]:
    """Robust Modified Z-Score per element (aligned with input indices; None stays None).

    Formula: 0.6745 * (x - median) / MAD.
    When MAD == 0 (more than half the values are identical), falls back to mean absolute deviation (meanAD / 1.2533)
    so a single extreme outlier in a mostly-constant series is still detected instead of returning all-zeroes.
    Requires >= 3 finite values; returns [None, ...] otherwise.
    """
    finite = _clean(values)
    if len(finite) < 3:
        return [None] * len(values)
    med = median(finite)
    assert med is not None
    m = mad(finite)
    scale = (m / _MAD_CONSISTENCY) if (m is not None and m > 0.0) else None
    if scale is None:
        mean_ad = sum(abs(x - med) for x in finite) / len(finite)
        scale = (mean_ad * 1.2533141373155001) if mean_ad > 0.0 else None
    if scale is None or scale == 0.0:
        return [0.0 if (v is not None and not isinstance(v, bool) and math.isfinite(float(v))) else None for v in values]
    out: list[float | None] = []
    for v in values:
        if v is None or isinstance(v, bool):
            out.append(None)
            continue
        f = float(v)
        out.append(((f - med) / scale) if math.isfinite(f) else None)
    return out


# ---- Forecast accuracy metrics -----------------------------------------------------------------------------------

def _valid_pairs(forecasts: Sequence[float | int | None], actuals: Sequence[float | int | None]) -> list[tuple[float, float]]:
    pairs: list[tuple[float, float]] = []
    for f, a in zip(forecasts, actuals):
        if f is None or a is None or isinstance(f, bool) or isinstance(a, bool):
            continue
        ff, aa = float(f), float(a)
        if math.isfinite(ff) and math.isfinite(aa):
            pairs.append((ff, aa))
    return pairs


def mpe(forecasts: Sequence[float | int | None], actuals: Sequence[float | int | None]) -> float | None:
    """Mean Percentage Error (signed bias, %): mean((F - A) / |A| * 100); skips A == 0."""
    errs = [(f - a) / abs(a) * 100.0 for f, a in _valid_pairs(forecasts, actuals) if a != 0.0]
    return (sum(errs) / len(errs)) if errs else None


def mape(forecasts: Sequence[float | int | None], actuals: Sequence[float | int | None]) -> float | None:
    """Mean Absolute Percentage Error (%); skips A == 0."""
    errs = [abs(f - a) / abs(a) * 100.0 for f, a in _valid_pairs(forecasts, actuals) if a != 0.0]
    return (sum(errs) / len(errs)) if errs else None


def wape(forecasts: Sequence[float | int | None], actuals: Sequence[float | int | None]) -> float | None:
    """Weighted Absolute Percentage Error (%): sum(|F - A|) / sum(|A|) * 100 — immune to tiny-project distortion."""
    pairs = _valid_pairs(forecasts, actuals)
    denom = sum(abs(a) for _, a in pairs)
    if not pairs or denom == 0.0:
        return None
    return sum(abs(f - a) for f, a in pairs) / denom * 100.0


def rmse(forecasts: Sequence[float | int | None], actuals: Sequence[float | int | None]) -> float | None:
    pairs = _valid_pairs(forecasts, actuals)
    if not pairs:
        return None
    return math.sqrt(sum((f - a) ** 2 for f, a in pairs) / len(pairs))


def theils_u(forecasts: Sequence[float | int | None], actuals: Sequence[float | int | None]) -> float | None:
    """Theil's U2: RMSE(forecast) / RMSE(naive previous-period persistence) on chronologically ordered series.

    U < 1 means the forecast beats naive persistence; U == 1 ties it; U > 1 is worse than repeating last week.
    Requires >= 2 valid consecutive observations with non-zero naive RMSE.
    """
    pairs = _valid_pairs(forecasts, actuals)
    if len(pairs) < 2:
        return None
    # Compare on t = 1..n-1 against naive forecast F_naive[t] = A[t-1]
    model_mse = sum((pairs[i][0] - pairs[i][1]) ** 2 for i in range(1, len(pairs))) / (len(pairs) - 1)
    naive_mse = sum((pairs[i - 1][1] - pairs[i][1]) ** 2 for i in range(1, len(pairs))) / (len(pairs) - 1)
    if naive_mse == 0.0:
        return None
    return math.sqrt(model_mse) / math.sqrt(naive_mse)


# ---- Concentration & Correlation (with exact two-tailed Student-t p-value via regularized incomplete beta) -------

def herfindahl_hhi(values: Sequence[float | int | None]) -> float | None:
    """Normalized Herfindahl-Hirschman Index in [0, 1]: sum((x_i / sum(x))^2) over positive values.

    > 0.25 indicates high concentration (e.g., single-subcontractor dependency).
    """
    pos = [x for x in _clean(values) if x > 0.0]
    total = sum(pos)
    if not pos or total == 0.0:
        return None
    return sum((x / total) ** 2 for x in pos)


def _betacf(a: float, b: float, x: float) -> float:
    """Continued-fraction evaluation for regularized incomplete beta (Numerical Recipes / Lentz algorithm)."""
    max_iter = 200
    eps = 3.0e-12
    fpmin = 1.0e-30
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d
    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def _betainc(a: float, b: float, x: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    bt = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1.0 - x))
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def pearson_corr(
    xs: Sequence[float | int | None], ys: Sequence[float | int | None],
) -> tuple[float | None, float | None, int]:
    """(r, two_tailed_p_value, n). Needs >= 3 paired finite values with non-zero variance for both."""
    pairs = _valid_pairs(xs, ys)
    n = len(pairs)
    if n < 3:
        return None, None, n
    mx = sum(x for x, _ in pairs) / n
    my = sum(y for _, y in pairs) / n
    sxx = sum((x - mx) ** 2 for x, _ in pairs)
    syy = sum((y - my) ** 2 for _, y in pairs)
    if sxx <= 0.0 or syy <= 0.0:
        return None, None, n
    sxy = sum((x - mx) * (y - my) for x, y in pairs)
    r = max(-1.0, min(1.0, sxy / math.sqrt(sxx * syy)))
    if abs(r) >= 1.0 - 1e-12:
        return r, 0.0, n
    df = n - 2
    t2 = (r * r * df) / (1.0 - r * r)
    p = _betainc(df / 2.0, 0.5, df / (df + t2))
    return r, max(0.0, min(1.0, p)), n


# ---- Deterministic correlated sampling for Monte Carlo -----------------------------------------------------------

def deterministic_seed(*parts: object) -> int:
    digest = hashlib.sha256("|".join(str(p) for p in parts).encode()).digest()
    return int.from_bytes(digest[:8], "big")


def normal_pair_sample(
    n: int,
    mu_x: float,
    sigma_x: float,
    mu_y: float,
    sigma_y: float,
    rho: float = 0.0,
    *,
    seed: int = 42,
) -> list[tuple[float, float]]:
    """Generates `n` correlated bivariate-normal draws via Box-Muller + Cholesky with a deterministic RNG seed."""
    rng = random.Random(seed)
    r = max(-0.99, min(0.99, rho))
    s2 = math.sqrt(max(0.0, 1.0 - r * r))
    sx = max(0.0, sigma_x)
    sy = max(0.0, sigma_y)
    draws: list[tuple[float, float]] = []
    for _ in range(n):
        u1 = max(1e-12, rng.random())
        u2 = rng.random()
        mag = math.sqrt(-2.0 * math.log(u1))
        z1 = mag * math.cos(2.0 * math.pi * u2)
        z2 = mag * math.sin(2.0 * math.pi * u2)
        x = mu_x + sx * z1
        y = mu_y + sy * (r * z1 + s2 * z2)
        draws.append((x, y))
    return draws
