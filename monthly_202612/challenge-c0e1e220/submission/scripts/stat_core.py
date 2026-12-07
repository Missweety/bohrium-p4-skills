#!/usr/bin/env python3
"""stat_core.py - stdlib statistical core (no scipy/numpy required).

Distribution functions (Student t, F, chi-square) via regularized incomplete beta and
gamma, plus Welch t, Mann-Whitney U (tie-corrected normal approximation), one-way ANOVA,
Kruskal-Wallis, Hedges g and rank-biserial effect sizes. Deterministic across machines:
the same input always yields the same digits, with no optional dependency drift.
Normality is screened by skewness + n (documented approximation), not Shapiro-Wilk.
"""
import math


def mean(xs):
    return sum(xs) / len(xs)


def sd(xs):
    return math.sqrt(sum((x - mean(xs)) ** 2 for x in xs) / (len(xs) - 1)) if len(xs) > 1 else 0.0


def skew(xs):
    n = len(xs)
    if n < 3:
        return 0.0
    m, s = mean(xs), sd(xs)
    if s == 0:
        return 0.0
    return sum(((x - m) / s) ** 3 for x in xs) * n / ((n - 1) * (n - 2))


def _betacf(a, b, x):
    qab, qap, qam = a + b, a + 1, a - 1
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        c = 1.0 + aa / (c if abs(c) > 1e-300 else 1e-300)
        d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        c = 1.0 + aa / (c if abs(c) > 1e-300 else 1e-300)
        d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    return h


def betainc(a, b, x):
    """Regularized incomplete beta I_x(a,b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
                     + a * math.log(x) + b * math.log(1 - x))
    if x < (a + 1) / (a + b + 2):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1 - x) / b


def gammaincc(a, x):
    """Upper regularized incomplete gamma Q(a,x)."""
    if x <= 0:
        return 1.0
    gln = math.lgamma(a)
    if x < a + 1:
        ap, s, d = a, 1.0 / a, 1.0 / a
        for _ in range(500):
            ap += 1
            d *= x / ap
            s += d
            if abs(d) < abs(s) * 1e-15:
                break
        return 1.0 - s * math.exp(-x + a * math.log(x) - gln)
    b, c, d = x + 1 - a, 1e300, 1.0 / (x + 1 - a)
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        c = b + an / (c if abs(c) > 1e-300 else 1e-300)
        d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    return math.exp(-x + a * math.log(x) - gln) * h


def t_two_sided_p(t, df):
    if df <= 0:
        return float("nan")
    return betainc(df / 2.0, 0.5, df / (df + t * t))


def f_p(F, d1, d2):
    return betainc(d2 / 2.0, d1 / 2.0, d2 / (d2 + d1 * F)) if F > 0 else 1.0


def chi2_p(x, df):
    return gammaincc(df / 2.0, x / 2.0)


TCRIT = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306,
         9: 2.262, 10: 2.228, 11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131,
         16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086, 25: 2.060, 30: 2.042}


def t_crit(df):
    if df in TCRIT:
        return TCRIT[df]
    if df > 30:
        return 1.96
    keys = [k for k in TCRIT if k <= df]
    return TCRIT[max(keys)] if keys else TCRIT[1]


def welch(a, b):
    n1, n2 = len(a), len(b)
    m1, m2, s1, s2 = mean(a), mean(b), sd(a), sd(b)
    se2 = s1 ** 2 / n1 + s2 ** 2 / n2
    if se2 == 0:
        return {"test": "Welch t", "valid": False, "reason": "组内方差为 0，标准误为 0，检验不可定义"}
    t = (m1 - m2) / math.sqrt(se2)
    df = se2 ** 2 / ((s1 ** 2 / n1) ** 2 / (n1 - 1) + (s2 ** 2 / n2) ** 2 / (n2 - 1))
    tc = t_crit(df)
    return {"test": "Welch t", "valid": True, "statistic": t, "df": df, "p": t_two_sided_p(t, df),
            "diff": m1 - m2, "diff_ci": (m1 - m2 - tc * math.sqrt(se2), m1 - m2 + tc * math.sqrt(se2)),
            "se_diff": math.sqrt(se2)}


def _ranks(vals):
    order = sorted(range(len(vals)), key=lambda i: vals[i])
    r = [0.0] * len(vals)
    tie_sum = 0.0
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and vals[order[j + 1]] == vals[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1
        for k in range(i, j + 1):
            r[order[k]] = avg
        t = j - i + 1
        if t > 1:
            tie_sum += t ** 3 - t
        i = j + 1
    return r, tie_sum


def mann_whitney(a, b):
    n1, n2 = len(a), len(b)
    ranks, tie_sum = _ranks(list(a) + list(b))
    r1 = sum(ranks[:n1])
    u1 = r1 - n1 * (n1 + 1) / 2.0
    mu = n1 * n2 / 2.0
    N = n1 + n2
    var = n1 * n2 / 12.0 * ((N + 1) - tie_sum / (N * (N - 1)))
    if var <= 0:
        return {"test": "Mann-Whitney U", "valid": False, "reason": "全部取值相同，秩方差为 0"}
    z = (u1 - mu - 0.5 * (1 if u1 > mu else -1)) / math.sqrt(var)
    p = math.erfc(abs(z) / math.sqrt(2))
    return {"test": "Mann-Whitney U", "valid": True, "statistic": u1, "z": z, "p": p,
            "effect": 2 * u1 / (n1 * n2) - 1,
            "effect_name": "rank-biserial r (= 2U/(n1n2) - 1，正值表示组 A 秩更高)"}


def anova(groups):
    k = len(groups)
    N = sum(len(g) for g in groups)
    grand = mean([x for g in groups for x in g])
    ssb = sum(len(g) * (mean(g) - grand) ** 2 for g in groups)
    ssw = sum(sum((x - mean(g)) ** 2 for x in g) for g in groups)
    d1, d2 = k - 1, N - k
    if ssw == 0:
        return {"test": "one-way ANOVA", "valid": False, "reason": "组内平方和为 0，F 不可定义"}
    F = (ssb / d1) / (ssw / d2)
    return {"test": "one-way ANOVA", "valid": True, "statistic": F, "df": (d1, d2),
            "p": f_p(F, d1, d2), "eta2": ssb / (ssb + ssw),
            "omega2": (ssb - d1 * ssw / d2) / (ssb + ssw + ssw / d2)}


def kruskal(groups):
    k = len(groups)
    allv = [x for g in groups for x in g]
    N = len(allv)
    ranks, tie_sum = _ranks(allv)
    idx, h_sum = 0, 0.0
    for g in groups:
        rsum = sum(ranks[idx:idx + len(g)])
        h_sum += rsum ** 2 / len(g)
        idx += len(g)
    H = 12.0 / (N * (N + 1)) * h_sum - 3 * (N + 1)
    corr = 1 - tie_sum / (N ** 3 - N) if N > 1 else 1
    if corr > 0:
        H /= corr
    return {"test": "Kruskal-Wallis", "valid": True, "statistic": H, "df": k - 1,
            "p": chi2_p(H, k - 1), "epsilon2": (H - k + 1) / (N - k) if N > k else None}


def hedges_g(a, b):
    n1, n2 = len(a), len(b)
    sp = math.sqrt(((n1 - 1) * sd(a) ** 2 + (n2 - 1) * sd(b) ** 2) / (n1 + n2 - 2))
    if sp == 0:
        return None
    d = (mean(a) - mean(b)) / sp
    g = d * (1 - 3.0 / (4 * (n1 + n2) - 9))
    se = math.sqrt((n1 + n2) / (n1 * n2) + d * d / (2 * (n1 + n2)))
    return {"g": g, "ci": (g - 1.96 * se, g + 1.96 * se),
            "name": "Hedges g（组 A − 组 B，正值表示 A 更大；0.2/0.5/0.8 为小/中/大）",
            "se": se}
