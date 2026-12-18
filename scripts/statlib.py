"""statlib.py - dependency-free statistics toolkit for the DADA skill.

Pure Python standard library implementation. No numpy/scipy/pandas required.
Every public function returns plain dict/list/number types that are JSON-safe.

Design goals:
  * Deterministic and reproducible (no randomness anywhere).
  * Honest: functions return 'assumptions' and 'warnings' alongside p-values.
  * Explicit: never silently drop/transform data; callers get row-level evidence.

Author: DADA skill (agent-6aefb2fd)
"""

from __future__ import annotations

import math
from collections import Counter

__all__ = [
    "num", "mean", "median", "stdev", "variance", "quantile", "describe",
    "detect_missing", "find_duplicates", "detect_outliers_iqr",
    "pearson", "spearman", "mann_whitney_u", "welch_t_test",
    "student_t_test", "one_way_anova", "kruskal_wallis", "chi_square_independence",
    "shapiro_like_normality", "levene_test", "holm_bonferroni", "linear_regression",
]


# --------------------------------------------------------------------------- #
# Numeric helpers
# --------------------------------------------------------------------------- #

_MISSING_TOKENS = {
    "", "na", "n/a", "nan", "null", "none", "nil", "-", "--", "?", "missing",
    "unknown", "缺", "缺失", "空", "#n/a",
}


def num(value):
    """Convert a cell to float or return None. Robust to units/percent/commas."""
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return None if (isinstance(value, float) and math.isnan(value)) else float(value)
    s = str(value).strip()
    if s.lower() in _MISSING_TOKENS:
        return None
    s = s.replace(",", "")
    pct = s.endswith("%")
    if pct:
        s = s[:-1].strip()
    try:
        v = float(s)
    except (TypeError, ValueError):
        return None
    return v / 100.0 if pct else v


def _clean(values):
    return [v for v in (num(x) for x in values) if v is not None]


# --------------------------------------------------------------------------- #
# Descriptive statistics
# --------------------------------------------------------------------------- #

def mean(xs):
    xs = _clean(xs)
    return sum(xs) / len(xs) if xs else None


def variance(xs, ddof=1):
    xs = _clean(xs)
    n = len(xs)
    if n - ddof <= 0:
        return None
    m = sum(xs) / n
    return sum((x - m) ** 2 for x in xs) / (n - ddof)


def stdev(xs, ddof=1):
    v = variance(xs, ddof)
    return math.sqrt(v) if v is not None and v >= 0 else None


def median(xs):
    xs = sorted(_clean(xs))
    n = len(xs)
    if not n:
        return None
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2.0


def quantile(xs, q):
    """Linear-interpolation quantile (type 7, matching numpy/pandas default)."""
    xs = sorted(_clean(xs))
    n = len(xs)
    if not n:
        return None
    if n == 1:
        return xs[0]
    pos = (n - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return xs[int(pos)]
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def describe(xs):
    """Full descriptive summary with explicit n and missing count."""
    raw = list(xs)
    clean = _clean(raw)
    n = len(clean)
    d = {
        "n_total": len(raw),
        "n_valid": n,
        "n_missing": len(raw) - n,
        "mean": None, "stdev": None, "variance": None, "min": None,
        "q1": None, "median": None, "q3": None, "max": None, "iqr": None,
        "sum": None, "cv": None,
    }
    if not clean:
        d["warnings"] = ["no valid numeric values"]
        return d
    d.update({
        "mean": sum(clean) / n,
        "stdev": stdev(clean),
        "variance": variance(clean),
        "min": min(clean),
        "q1": quantile(clean, 0.25),
        "median": median(clean),
        "q3": quantile(clean, 0.75),
        "max": max(clean),
        "sum": sum(clean),
    })
    d["iqr"] = d["q3"] - d["q1"]
    if d["mean"] not in (None, 0) and d["stdev"] is not None:
        d["cv"] = abs(d["stdev"] / d["mean"])
    return d


# --------------------------------------------------------------------------- #
# Data quality: missing / duplicates / outliers
# --------------------------------------------------------------------------- #

def detect_missing(rows, columns):
    """Return per-column missing counts and list of affected row indices (1-based data rows)."""
    report = {}
    for col in columns:
        missing_rows = []
        for i, row in enumerate(rows, start=1):
            v = row.get(col) if isinstance(row, dict) else row[columns.index(col)]
            if num(v) is None and (v is None or str(v).strip().lower() in _MISSING_TOKENS):
                missing_rows.append(i)
        report[col] = {
            "n_missing": len(missing_rows),
            "row_indices": missing_rows,
            "pct_missing": round(100.0 * len(missing_rows) / len(rows), 4) if rows else 0.0,
        }
    return report


def find_duplicates(rows, key_columns=None):
    """Find exact or key-based duplicate rows. Returns groups with row indices."""
    groups = {}
    for i, row in enumerate(rows, start=1):
        if key_columns:
            key = tuple(str(row.get(c, "")) for c in key_columns)
        else:
            key = tuple(str(v) for v in (row.values() if isinstance(row, dict) else row))
        groups.setdefault(key, []).append(i)
    dup = {k: v for k, v in groups.items() if len(v) > 1}
    return {
        "n_duplicate_groups": len(dup),
        "n_extra_rows": sum(len(v) - 1 for v in dup.values()),
        "groups": [{"key": list(k), "row_indices": v} for k, v in dup.items()],
    }


def detect_outliers_iqr(xs, k=1.5):
    """Tukey IQR rule. Returns thresholds and 1-based positions within `xs`."""
    q1, q3 = quantile(xs, 0.25), quantile(xs, 0.75)
    if q1 is None or q3 is None:
        return {"available": False, "reason": "no valid numeric values"}
    iqr = q3 - q1
    lo, hi = q1 - k * iqr, q3 + k * iqr
    flags = []
    for idx, v in enumerate(xs, start=1):
        x = num(v)
        if x is not None and (x < lo or x > hi):
            flags.append({"index": idx, "value": x,
                          "side": "low" if x < lo else "high"})
    return {
        "available": True, "rule": f"IQR: x < Q1-{k}*IQR or x > Q3+{k}*IQR",
        "q1": q1, "q3": q3, "iqr": iqr, "lower_fence": lo, "upper_fence": hi,
        "n_outliers": len(flags), "outliers": flags,
    }


# --------------------------------------------------------------------------- #
# Incomplete beta / gamma (for exact-ish p-values, Numerical Recipes style)
# --------------------------------------------------------------------------- #

def _betacf(a, b, x):
    MAXIT, EPS, FPMIN = 200, 3.0e-14, 1.0e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < FPMIN:
        d = FPMIN
    d = 1.0 / d
    h = d
    for m in range(1, MAXIT + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < EPS:
            break
    return h


def _betai(a, b, x):
    """Regularized incomplete beta I_x(a,b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lbeta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
    front = math.exp(lbeta + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def _gammq(a, x):
    """Regularized upper incomplete gamma Q(a,x) = 1 - P(a,x)."""
    if x < 0 or a <= 0:
        return float("nan")
    if x == 0:
        return 1.0
    if x < a + 1.0:
        # series for P(a,x)
        ap, s, delta = a, 1.0 / a, 1.0 / a
        for n in range(1, 500):
            ap += 1.0
            delta *= x / ap
            s += delta
            if abs(delta) < abs(s) * 1e-14:
                break
        p = s * math.exp(-x + a * math.log(x) - math.lgamma(a))
        return 1.0 - p
    # continued fraction for Q(a,x)
    FPMIN = 1e-300
    b = x + 1.0 - a
    c = 1.0 / FPMIN
    d = 1.0 / b if abs(b) > FPMIN else 1.0 / FPMIN
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < FPMIN:
            d = FPMIN
        c = b + an / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def _p_t_two_sided(t, df):
    if df <= 0:
        return float("nan")
    return _betai(df / 2.0, 0.5, df / (df + t * t))


def _p_f_right(f, df1, df2):
    if f <= 0 or df1 <= 0 or df2 <= 0:
        return 1.0
    return _betai(df2 / 2.0, df1 / 2.0, df2 / (df2 + df1 * f))


def _p_chi2_right(x, df):
    if x <= 0:
        return 1.0
    return _gammq(df / 2.0, x / 2.0)


# --------------------------------------------------------------------------- #
# Association
# --------------------------------------------------------------------------- #

def pearson(xs, ys):
    pairs = [(num(a), num(b)) for a, b in zip(xs, ys)]
    pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
    n = len(pairs)
    if n < 2:
        return {"available": False, "reason": "fewer than 2 paired observations", "n": n}
    mx = sum(a for a, _ in pairs) / n
    my = sum(b for _, b in pairs) / n
    sxy = sum((a - mx) * (b - my) for a, b in pairs)
    sxx = sum((a - mx) ** 2 for a, _ in pairs)
    syy = sum((b - my) ** 2 for _, b in pairs)
    if sxx == 0 or syy == 0:
        return {"available": False, "reason": "zero variance in one variable", "n": n}
    r = sxy / math.sqrt(sxx * syy)
    r = max(-1.0, min(1.0, r))
    df = n - 2
    if abs(r) >= 1.0:
        p = 0.0
    else:
        p = _p_t_two_sided(r * math.sqrt(df / (1 - r * r)), df)
    return {
        "available": True, "method": "Pearson product-moment correlation",
        "n": n, "r": r, "df": df, "p_value": p,
        "assumptions": ["paired continuous observations", "approximate bivariate normality for exact p"],
        "warnings": [] if n >= 30 else ["small sample (n<30): interpret p with caution"],
    }


def _rankdata(xs):
    """Average ranks with tie handling."""
    idx = sorted(range(len(xs)), key=lambda i: xs[i])
    ranks = [0.0] * len(xs)
    i = 0
    while i < len(idx):
        j = i
        while j + 1 < len(idx) and xs[idx[j + 1]] == xs[idx[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[idx[k]] = avg
        i = j + 1
    return ranks


def spearman(xs, ys):
    pairs = [(num(a), num(b)) for a, b in zip(xs, ys)]
    pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
    n = len(pairs)
    if n < 2:
        return {"available": False, "reason": "fewer than 2 paired observations", "n": n}
    rx = _rankdata([a for a, _ in pairs])
    ry = _rankdata([b for _, b in pairs])
    res = pearson(rx, ry)
    if res.get("available"):
        res["method"] = "Spearman rank correlation"
        res["rho"] = res.pop("r")
    return res


# --------------------------------------------------------------------------- #
# Group comparisons
# --------------------------------------------------------------------------- #

def _group_summary(groups):
    out = {}
    for name, vals in groups.items():
        clean = _clean(vals)
        out[str(name)] = {
            "n": len(clean), "mean": mean(clean), "stdev": stdev(clean),
            "median": median(clean), "values": clean,
        }
    return out


def welch_t_test(a, b):
    """Welch's unequal-variance t-test (does not assume equal variances)."""
    a, b = _clean(a), _clean(b)
    n1, n2 = len(a), len(b)
    if n1 < 2 or n2 < 2:
        return {"available": False, "reason": "need >=2 observations per group", "n1": n1, "n2": n2}
    m1, m2 = sum(a) / n1, sum(b) / n2
    v1, v2 = variance(a), variance(b)
    se2 = v1 / n1 + v2 / n2
    if se2 == 0:
        return {"available": False, "reason": "zero within-group variance", "n1": n1, "n2": n2}
    t = (m1 - m2) / math.sqrt(se2)
    df = se2 ** 2 / ((v1 / n1) ** 2 / (n1 - 1) + (v2 / n2) ** 2 / (n2 - 1))
    return {
        "available": True, "method": "Welch two-sample t-test (unequal variances)",
        "n1": n1, "n2": n2, "mean1": m1, "mean2": m2,
        "mean_difference": m1 - m2, "t_statistic": t, "df": df,
        "p_value": _p_t_two_sided(t, df),
        "group_summary": _group_summary({"group1": a, "group2": b}),
        "assumptions": ["independent observations", "approximate normality within groups"],
        "warnings": ["Welch does not require equal variances"],
    }


def student_t_test(a, b):
    """Pooled-variance Student t-test (assumes equal variances)."""
    a, b = _clean(a), _clean(b)
    n1, n2 = len(a), len(b)
    if n1 < 2 or n2 < 2:
        return {"available": False, "reason": "need >=2 observations per group"}
    m1, m2 = sum(a) / n1, sum(b) / n2
    v1, v2 = variance(a), variance(b)
    df = n1 + n2 - 2
    sp2 = ((n1 - 1) * v1 + (n2 - 1) * v2) / df
    se2 = sp2 * (1 / n1 + 1 / n2)
    if se2 == 0:
        return {"available": False, "reason": "zero pooled variance"}
    t = (m1 - m2) / math.sqrt(se2)
    return {
        "available": True, "method": "Student two-sample t-test (pooled variance)",
        "n1": n1, "n2": n2, "mean1": m1, "mean2": m2,
        "mean_difference": m1 - m2, "t_statistic": t, "df": df,
        "p_value": _p_t_two_sided(t, df),
        "group_summary": _group_summary({"group1": a, "group2": b}),
        "assumptions": ["independence", "normality", "equal variances (check with Levene)"],
        "warnings": [],
    }


def mann_whitney_u(a, b):
    """Mann-Whitney U with normal approximation and tie correction (two-sided)."""
    a, b = _clean(a), _clean(b)
    n1, n2 = len(a), len(b)
    if n1 < 1 or n2 < 1:
        return {"available": False, "reason": "empty group"}
    combined = a + b
    ranks = _rankdata(combined)
    r1 = sum(ranks[:n1])
    u1 = r1 - n1 * (n1 + 1) / 2.0
    u2 = n1 * n2 - u1
    u = min(u1, u2)
    mu = n1 * n2 / 2.0
    counts = Counter(combined)
    tie_term = sum(t ** 3 - t for t in counts.values())
    n = n1 + n2
    var = (n1 * n2 / 12.0) * ((n + 1) - tie_term / (n * (n - 1))) if n > 1 else 0.0
    if var <= 0:
        return {"available": False, "reason": "zero rank variance (all values identical)"}
    z = (u - mu) / math.sqrt(var)
    p = math.erfc(abs(z) / math.sqrt(2.0))
    return {
        "available": True, "method": "Mann-Whitney U (normal approx, tie-corrected)",
        "n1": n1, "n2": n2, "u_statistic": u, "z": z, "p_value": p,
        "assumptions": ["independent observations", "ordinal/continuous outcome"],
        "warnings": ["normal approximation unreliable if either group n<8"],
    }


def one_way_anova(groups):
    """One-way ANOVA F-test. groups: dict[label] -> list of values."""
    gs = {k: _clean(v) for k, v in groups.items()}
    gs = {k: v for k, v in gs.items() if v}
    k = len(gs)
    n = sum(len(v) for v in gs.values())
    if k < 2 or n <= k:
        return {"available": False, "reason": "need >=2 groups and n>k",
                "group_summary": _group_summary(gs)}
    grand = sum(sum(v) for v in gs.values()) / n
    ssb = sum(len(v) * (mean(v) - grand) ** 2 for v in gs.values())
    ssw = sum(sum((x - mean(v)) ** 2 for x in v) for v in gs.values())
    dfb, dfw = k - 1, n - k
    if dfw <= 0 or ssw == 0:
        return {"available": False, "reason": "zero within-group variance",
                "group_summary": _group_summary(gs)}
    f = (ssb / dfb) / (ssw / dfw)
    return {
        "available": True, "method": "One-way ANOVA (F-test)",
        "k_groups": k, "n_total": n, "f_statistic": f,
        "df_between": dfb, "df_within": dfw, "p_value": _p_f_right(f, dfb, dfw),
        "group_summary": _group_summary(gs),
        "assumptions": ["independence", "normality within groups", "homogeneity of variances (check Levene)"],
        "warnings": [],
    }


def kruskal_wallis(groups):
    """Kruskal-Wallis H test with tie correction."""
    gs = {k: _clean(v) for k, v in groups.items()}
    gs = {k: v for k, v in gs.items() if v}
    k = len(gs)
    n = sum(len(v) for v in gs.values())
    if k < 2 or n <= k:
        return {"available": False, "reason": "need >=2 groups and n>k",
                "group_summary": _group_summary(gs)}
    allv = [x for v in gs.values() for x in v]
    ranks = _rankdata(allv)
    counts = Counter(allv)
    tie_term = sum(t ** 3 - t for t in counts.values())
    h = 0.0
    pos = 0
    for v in gs.values():
        rsum = sum(ranks[pos:pos + len(v)])
        pos += len(v)
        h += rsum ** 2 / len(v)
    h = 12.0 / (n * (n + 1)) * h - 3 * (n + 1)
    denom = 1 - tie_term / (n ** 3 - n) if n > 1 else 1
    if denom > 0:
        h /= denom
    return {
        "available": True, "method": "Kruskal-Wallis H test (tie-corrected)",
        "k_groups": k, "n_total": n, "h_statistic": h, "df": k - 1,
        "p_value": _p_chi2_right(h, k - 1), "group_summary": _group_summary(gs),
        "assumptions": ["independence", "ordinal/continuous outcome"],
        "warnings": ["chi-square approximation unreliable with small groups"],
    }


def chi_square_independence(table):
    """Pearson chi-square test of independence. table: list of rows (list of counts)."""
    rows = [[float(x) for x in r] for r in table]
    if len(rows) < 2 or any(len(r) < 2 for r in rows):
        return {"available": False, "reason": "need at least a 2x2 table"}
    width = len(rows[0])
    if any(len(r) != width for r in rows):
        return {"available": False, "reason": "ragged contingency table"}
    total = sum(sum(r) for r in rows)
    if total == 0:
        return {"available": False, "reason": "all-zero table"}
    row_totals = [sum(r) for r in rows]
    col_totals = [sum(rows[i][j] for i in range(len(rows))) for j in range(width)]
    chi2 = 0.0
    min_expected = float("inf")
    for i in range(len(rows)):
        for j in range(width):
            e = row_totals[i] * col_totals[j] / total
            min_expected = min(min_expected, e)
            if e > 0:
                chi2 += (rows[i][j] - e) ** 2 / e
    df = (len(rows) - 1) * (width - 1)
    warnings = []
    if min_expected < 5:
        warnings.append("expected count <5: chi-square approximation may be unreliable")
    return {
        "available": True, "method": "Pearson chi-square test of independence",
        "chi2_statistic": chi2, "df": df, "p_value": _p_chi2_right(chi2, df),
        "min_expected_count": min_expected, "total_n": total,
        "assumptions": ["independent categorical observations", "expected counts >=5 preferred"],
        "warnings": warnings,
    }


# --------------------------------------------------------------------------- #
# Assumption checks
# --------------------------------------------------------------------------- #

def shapiro_like_normality(xs):
    """Distribution-free normality screen via skew/kurtosis (D'Agostino-style K^2).

    We avoid claiming an exact Shapiro-Wilk p (needs special coefficients).
    Returns a conservative screen with effect sizes and a flag.
    """
    clean = _clean(xs)
    n = len(clean)
    if n < 8:
        return {"available": False, "reason": "need n>=8", "n": n}
    m = sum(clean) / n
    v = variance(clean)
    if not v or v <= 0:
        return {"available": False, "reason": "zero variance", "n": n}
    sd = math.sqrt(v)
    g1 = sum((x - m) ** 3 for x in clean) / n / sd ** 3
    g2 = sum((x - m) ** 4 for x in clean) / n / sd ** 4 - 3.0
    # Approximate standard errors (moment-based).
    se_g1 = math.sqrt(6.0 / n)
    se_g2 = math.sqrt(24.0 / n)
    z1, z2 = g1 / se_g1, g2 / se_g2
    k2 = z1 * z1 + z2 * z2
    p = _p_chi2_right(k2, 2)
    flag = "non_normal" if p < 0.05 else "compatible_with_normal"
    return {
        "available": True, "method": "moment-based normality screen (skew/kurtosis, K^2 approx)",
        "n": n, "skewness": g1, "excess_kurtosis": g2, "k2": k2,
        "p_value": p, "flag": flag,
        "assumptions": ["independent observations"],
        "warnings": ["screening aid only; use a QQ plot + domain knowledge for final call"],
    }


def levene_test(groups, center="median"):
    """Levene's test for equality of variances (Brown-Forsythe if center=median)."""
    gs = {k: _clean(v) for k, v in groups.items()}
    gs = {k: v for k, v in gs.items() if v}
    k = len(gs)
    n = sum(len(v) for v in gs.values())
    if k < 2 or n <= k:
        return {"available": False, "reason": "need >=2 groups and n>k"}
    centers = {}
    for name, v in gs.items():
        if center == "median":
            centers[name] = median(v)
        elif center == "mean":
            centers[name] = mean(v)
        else:
            raise ValueError("center must be 'median' or 'mean'")
    z = {name: [abs(x - centers[name]) for x in v] for name, v in gs.items()}
    zm = mean([x for v in z.values() for x in v])
    ssb = sum(len(v) * (mean(v) - zm) ** 2 for v in z.values())
    ssw = sum(sum((x - mean(v)) ** 2 for x in v) for v in z.values())
    dfb, dfw = k - 1, n - k
    if dfw <= 0 or ssw == 0:
        return {"available": False, "reason": "zero within-group variance of absolute deviations"}
    f = (ssb / dfb) / (ssw / dfw)
    return {
        "available": True,
        "method": "Levene test (Brown-Forsythe, median-centered)" if center == "median" else "Levene test (mean-centered)",
        "f_statistic": f, "df_between": dfb, "df_within": dfw,
        "p_value": _p_f_right(f, dfb, dfw),
        "interpretation": "variances differ" if _p_f_right(f, dfb, dfw) < 0.05 else "no evidence variances differ",
        "assumptions": ["independent observations"],
        "warnings": [],
    }


def holm_bonferroni(p_values, alpha=0.05):
    """Holm-Bonferroni step-down multiple-comparison correction."""
    items = sorted((float(p), i) for i, p in enumerate(p_values))
    m = len(items)
    out = [None] * m
    running = 0.0
    for rank, (p, orig) in enumerate(items):
        adj = (m - rank) * p
        running = max(running, adj)
        out[orig] = {
            "p_value": p,
            "p_adjusted": min(1.0, running),
            "significant": (min(1.0, running) < alpha),
        }
    return {"method": "Holm-Bonferroni step-down", "alpha": alpha, "results": out}


def linear_regression(xs, ys):
    """Simple OLS y = a + b*x with standard errors and significance."""
    pairs = [(num(a), num(b)) for a, b in zip(xs, ys)]
    pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
    n = len(pairs)
    if n < 3:
        return {"available": False, "reason": "need >=3 paired observations", "n": n}
    mx = sum(a for a, _ in pairs) / n
    my = sum(b for _, b in pairs) / n
    sxx = sum((a - mx) ** 2 for a, _ in pairs)
    if sxx == 0:
        return {"available": False, "reason": "zero variance in predictor", "n": n}
    sxy = sum((a - mx) * (b - my) for a, b in pairs)
    b = sxy / sxx
    a = my - b * mx
    ss_res = sum((y - (a + b * x)) ** 2 for x, y in pairs)
    ss_tot = sum((y - my) ** 2 for _, y in pairs)
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else None
    df = n - 2
    se_b = math.sqrt((ss_res / df) / sxx) if df > 0 else None
    t = b / se_b if se_b and se_b > 0 else None
    return {
        "available": True, "method": "Simple linear regression (OLS)",
        "n": n, "intercept": a, "slope": b, "r_squared": r2,
        "residual_std": math.sqrt(ss_res / df) if df > 0 else None,
        "slope_se": se_b, "slope_t": t,
        "slope_p_value": _p_t_two_sided(t, df) if t is not None else None,
        "assumptions": ["linearity", "independent errors", "homoscedasticity", "normal errors for exact p"],
        "warnings": ["inspect residual plot before trusting p-values"],
    }
