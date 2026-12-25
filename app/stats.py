# SPDX-License-Identifier: GPL-3.0-or-later
"""
Statistics. All functions are vectorised over numpy arrays.

References
- Dunning, T. (1993). Accurate methods for the statistics of surprise and
  coincidence. Computational Linguistics 19(1), 61-74.
- Rayson, P. & Garside, R. (2000). Comparing corpora using frequency profiling.
  In Proceedings of the Workshop on Comparing Corpora (ACL 2000), 1-6.
- Hardie, A. (2014). Log Ratio - an informal introduction. ESRC Centre for
  Corpus Approaches to Social Science (CASS), Lancaster University [blog post].
- Gabrielatos, C. & Marchi, A. (2012). Keyness: appropriate metrics and
  practical issues. CADS International Conference, University of Bologna.
- Kilgarriff, A. (2009). Simple maths for keywords. In Proceedings of the
  Corpus Linguistics Conference 2009, University of Liverpool.
- Wilson, A. (2013). Embracing Bayes factors for key item analysis in corpus
  linguistics. In M. Bieswanger & A. Koll-Stobbe (eds), New Approaches to the
  Study of Linguistic Variability, 3-11. Frankfurt: Peter Lang.
- Church, K. W. & Hanks, P. (1990). Word association norms, mutual
  information, and lexicography. Computational Linguistics 16(1), 22-29.
- Rychly, P. (2008). A lexicographer-friendly association score. In
  Proceedings of RASLAN 2008, 6-9.
- Church, K., Gale, W., Hanks, P. & Hindle, D. (1991). Using statistics in lexical
  analysis. In U. Zernik (ed.), Lexical Acquisition, 115-164. Hillsdale, NJ: Erlbaum.
- Daille, B. (1994). Approche mixte pour l'extraction automatique de terminologie :
  statistiques lexicales et filtres linguistiques. Doctoral thesis, Universite Paris 7.  (MI3)
- Evert, S. (2008). Corpora and collocations. In A. Ludeling & M. Kyto (eds), Corpus
  Linguistics: An International Handbook, vol. 2, 1212-1248. Berlin: Mouton de Gruyter.
- Brezina, V., McEnery, T. & Wattam, S. (2015). Collocations in context: A new perspective on
  collocation networks. International Journal of Corpus Linguistics 20(2), 139-173.
- Gries, S. Th. (2013). 50-something years of work on collocations: What is or should be next...
  International Journal of Corpus Linguistics 18(1), 137-166.   (Delta P)
- Gries, S. Th. (2008). Dispersions and adjusted frequencies in corpora.
  International Journal of Corpus Linguistics 13(4), 403-437.
- Lijffijt, J. & Gries, S. Th. (2012). Correction to Stefan Th. Gries'
  "Dispersions and adjusted frequencies in corpora". International Journal of
  Corpus Linguistics 17(1), 147-149.
- Juilland, A. & Chang-Rodríguez, E. (1964). Frequency dictionary of Spanish words. The Hague:
  Mouton.
- Brezina, V. (2018). Statistics in corpus linguistics: A practical guide. Cambridge: CUP.
"""
from __future__ import annotations

import numpy as np
from scipy.stats import chi2


def _fin(x):
    """float, or None when undefined (NaN or infinite: JSON has neither)."""
    x = float(x)
    return x if np.isfinite(x) else None


def _xlogx(x):
    x = np.asarray(x, dtype=float)
    out = np.zeros_like(x)
    m = x > 0
    out[m] = x[m] * np.log(x[m])
    return out


def _olog(o, e):
    o = np.asarray(o, dtype=float)
    e = np.asarray(e, dtype=float)
    out = np.zeros(np.broadcast(o, e).shape)
    o, e = np.broadcast_arrays(o, e)
    m = (o > 0) & (e > 0)
    out[m] = o[m] * np.log(o[m] / e[m])
    return out


# --------------------------------------------------------------------- keywords
def keyness(a, b, c, d, sm_n=1.0):
    """a, b: frequencies in focus and reference; c, d: corpus sizes.
    Log-likelihood: G² over all four cells of the 2×2 table (item / other items × focus / reference),
    as in Dunning (1993); not the two-cell shortcut 2 (a ln(a/E1) + b ln(b/E2)) of Rayson & Garside (2000)."""
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    e1 = c * (a + b) / (c + d)
    e2 = d * (a + b) / (c + d)
    ll = 2 * (_olog(a, e1) + _olog(b, e2) + _olog(c - a, c - e1) + _olog(d - b, d - e2))
    p = chi2.sf(ll, 1)
    nfa = a / c
    nfb = b / d
    sign = np.where(nfa >= nfb, 1.0, -1.0)
    # Log Ratio (Hardie 2014): zero frequencies replaced by 0.5
    lr = np.log2(np.where(a > 0, a, 0.5) / c) - np.log2(np.where(b > 0, b, 0.5) / d)
    # %DIFF (Gabrielatos & Marchi 2012): zero reference frequency -> 1e-18
    pmw_a = nfa * 1e6
    pmw_b = nfb * 1e6
    pdiff = (pmw_a - pmw_b) * 100 / np.where(pmw_b > 0, pmw_b, 1e-18)
    # Simple maths (Kilgarriff 2009), per-million normalisation
    sm = (pmw_a + sm_n) / (pmw_b + sm_n)
    # BIC approximation of the Bayes factor (Wilson 2013), df = 1
    bic = ll - np.log(c + d)
    return {
        "ll": ll * sign, "p": p, "log_ratio": lr, "pct_diff": pdiff,
        "simple_maths": sm, "bic": bic, "pmw_focus": pmw_a, "pmw_ref": pmw_b,
    }


# --------------------------------------------------------------------- collocations
def table_measures(o11, r1, c1, n, f_a, f_b, valid):
    """The other association measures of Brezina, McEnery & Wattam (2015: appendix 1) and Brezina
    (2018: ch. 3), from the 2×2 table [[o11, o12], [o21, o22]] with row sums r1 (node) and
    r2 = n - r1, column sums c1 (collocate) and c2 = n - c1, and E11 = r1 c1 / n:
    - MU = O11 / E11 (MI = log2 MU);
    - MI2 = log2(O11² / E11);
    - z = (O11 - E11) / sqrt(E11);
    - Dice = 2 O11 / (f_a + f_b), the coefficient of which logDice is 14 + log2 (Rychly 2008);
    - Log Ratio = log2((O11 / R1) / (O21 / R2)): relative frequency of the collocate in the node's
      context against elsewhere, a zero O21 replaced by 0.5 as in Hardie (2014);
    - MS (minimum sensitivity) = min(O11 / R1, O11 / C1);
    - Delta P (Gries 2013): delta_p = P(collocate | node) - P(collocate | no node) = O11/R1 - O21/R2,
      delta_p_rev = P(node | collocate) - P(node | no collocate) = O11/C1 - O12/C2.
    Measures that need the cells o12, o21 are NaN where the table is invalid (valid = False)."""
    o11 = np.asarray(o11, float)
    c1 = np.asarray(c1, float)
    r1 = np.asarray(r1, float)
    n = float(n)
    e11 = r1 * c1 / n
    o12, o21 = r1 - o11, c1 - o11
    r2, c2 = n - r1, n - c1
    with np.errstate(divide="ignore", invalid="ignore"):
        mu = o11 / e11
        mi2 = np.log2(o11 ** 2 / e11)
        z = (o11 - e11) / np.sqrt(e11)
        dice = 2 * o11 / (f_a + np.asarray(f_b, float))
        lr = np.log2((np.where(o11 > 0, o11, 0.5) / r1) / (np.where(o21 > 0, o21, 0.5) / r2))
        ms = np.minimum(o11 / r1, o11 / c1)
        dp = o11 / r1 - o21 / r2
        dp_rev = o11 / c1 - o12 / c2
    bad = ~np.asarray(valid, bool)
    for a in (lr, ms, dp, dp_rev):
        a[bad] = np.nan
    return {"mu": mu, "mi2": mi2, "z": z, "dice": dice, "log_ratio": lr, "ms": ms,
            "delta_p": dp, "delta_p_rev": dp_rev}


def association(f_ab, f_a, f_b, n):
    """Sketch Engine definitions: f_a node freq, f_b collocate freq, f_ab co-occurrences.
    T-score (Church et al. 1991), MI (Church & Hanks 1990), MI3, logDice (Rychly 2008) and the
    log-likelihood G² of the 2×2 table [[f_ab, f_a - f_ab], [f_b - f_ab, n - f_a - f_b + f_ab]]
    (Dunning 1993). As in Sketch Engine, the expected co-occurrence frequency is f_a f_b / n, without
    the factor for the window span of Evert (2008). f_ab counts window positions, so it can exceed
    f_a (a collocate seen more than once around the same node) or f_b (one collocate token in the
    windows of several nodes): the 2×2 table then has a negative cell and G² is undefined (NaN)."""
    f_ab = np.asarray(f_ab, float)
    f_b = np.asarray(f_b, float)
    f_a = float(f_a)
    n = float(n)
    with np.errstate(divide="ignore", invalid="ignore"):
        t = (f_ab - f_a * f_b / n) / np.sqrt(f_ab)
        mi = np.log2(f_ab * n / (f_a * f_b))
        mi3 = np.log2(f_ab ** 3 * n / (f_a * f_b))
        logdice = 14 + np.log2(2 * f_ab / (f_a + f_b))
    ll = 2 * (_xlogx(f_ab) + _xlogx(f_a - f_ab) + _xlogx(f_b - f_ab) + _xlogx(n)
              + _xlogx(n + f_ab - f_a - f_b) - _xlogx(f_a) - _xlogx(f_b)
              - _xlogx(n - f_a) - _xlogx(n - f_b))
    valid = (f_ab <= f_a) & (f_ab <= f_b) & (n + f_ab - f_a - f_b >= 0)
    ll = np.where(valid, ll, np.nan)
    return {"freq": f_ab, "t": t, "mi": mi, "mi3": mi3, "logdice": logdice, "ll": ll,
            **table_measures(f_ab, np.full(f_ab.shape, f_a), f_b, n, f_a, f_b, valid)}


def association_span(o11, r1, c1, n, f_a, f_b):
    """Span-based counting for surface co-occurrence (Evert 2008: sections 3-5). The sample is every
    counted token except the node's own tokens (n); r1 = sample tokens inside the union of the node's
    spans (overlapping spans counted once, spans cut at document or sentence ends); c1 = sample tokens
    of the collocate; o11 = collocate tokens inside the spans. 2×2 table [[o11, r1 - o11],
    [c1 - o11, n - r1 - c1 + o11]], E11 = r1 c1 / n. T-score, MI, MI3 and G² use this table, so G² is
    always defined; logDice is not an expected-frequency measure and keeps Rychly's (2008) definition
    with o11, the node frequency f_a and the collocate frequency f_b."""
    o11 = np.asarray(o11, float)
    c1 = np.asarray(c1, float)
    f_b = np.asarray(f_b, float)
    r1, n, f_a = float(r1), float(n), float(f_a)
    e11 = r1 * c1 / n
    with np.errstate(divide="ignore", invalid="ignore"):
        t = (o11 - e11) / np.sqrt(o11)
        mi = np.log2(o11 / e11)
        mi3 = np.log2(o11 ** 3 / e11)
        logdice = 14 + np.log2(2 * o11 / (f_a + f_b))
    e12, e21 = r1 - e11, c1 * (n - r1) / n
    e22 = (n - r1) - e21
    ll = 2 * (_olog(o11, e11) + _olog(r1 - o11, e12) + _olog(c1 - o11, e21) + _olog(n - r1 - c1 + o11, e22))
    return {"freq": o11, "t": t, "mi": mi, "mi3": mi3, "logdice": logdice, "ll": ll,
            **table_measures(o11, np.full(o11.shape, r1), c1, n, f_a, f_b, np.ones(o11.shape, bool))}


# Statistic IDs and names of the collocation parameters notation (CPN) of Brezina, McEnery & Wattam
# (2015: table 3 and appendix 1). Every key is a measure returned by association() and
# association_span(); Delta P is directional, so its name says which probability is conditioned.
CPN_STATS = {
    "freq": (1, "Freq"), "mu": (2, "MU"), "mi": (3, "MI"), "mi2": (4, "MI2"), "mi3": (5, "MI3"),
    "ll": (6, "LL"), "z": (7, "Z"), "dice": (8, "Dice"), "logdice": (9, "LogDice"), "t": (10, "T"),
    "log_ratio": (11, "Log ratio"), "ms": (12, "MS"),
    "delta_p": (13, "Delta P collocate|node"), "delta_p_rev": (13, "Delta P node|collocate"),
}


def cpn(stat, expected, min_stat, left, right, min_fb, min_fab, filters=()):
    """Collocation parameters notation (Brezina, McEnery & Wattam 2015), e.g.
    "4a-MI2(3), L5-R5, C5-NC1; function words removed": statistic ID and name, the cut-off value
    in brackets, the span, the minimum frequency of the collocate in the corpus (C) and of the
    collocation (NC), then the filters. Version "a" = the expected frequency E11 = R1 C1 / N with
    R1 = the node frequency, which is Sketch Engine counting; the span-based table of Evert (2008)
    (R1 = tokens in the node's spans) is neither "a" nor Brezina et al.'s "b" (R1 times the window
    size), so it gets no letter and is named in the filters. Freq has no version."""
    sid, name = CPN_STATS[stat]
    version = "" if stat == "freq" or expected == "span" else "a"
    cut = "no cut-off" if min_stat is None else f"{min_stat:g}"
    flt = list(filters) + (["span-based counting (Evert 2008)"] if expected == "span" else [])
    return (f"{sid}{version}-{name}({cut}), L{left}-R{right}, C{min_fb}-NC{min_fab}; "
            + (", ".join(flt) if flt else "no filter"))


# --------------------------------------------------------------------- goodness of fit
def goodness_of_fit(observed, sizes):
    """Observed hits per category vs expectation proportional to category size."""
    o = np.asarray(observed, float)
    s = np.asarray(sizes, float)
    keep = s > 0
    o, s = o[keep], s[keep]
    n = o.sum()
    k = len(o)
    if n == 0 or k < 2:
        return None
    e = n * s / s.sum()
    x2 = float(((o - e) ** 2 / e).sum())
    g = float(2 * _olog(o, e).sum())
    df = k - 1
    resid = (o - e) / np.sqrt(e)
    return {
        "n": int(n), "df": df,
        "chi2": x2, "chi2_p": float(chi2.sf(x2, df)),
        "g": g, "g_p": float(chi2.sf(g, df)),
        "cohen_w": float(np.sqrt(x2 / n)),
        "expected": e.tolist(), "residuals": resid.tolist(),
        "min_expected": float(e.min()),
    }


# --------------------------------------------------------------------- dispersion
def dispersion(hits_per_part, part_sizes):
    """Dispersion over corpus parts (here: documents). Parts of size 0 are left out.
    - DP and DPnorm (Gries 2008; Lijffijt & Gries 2012).
    - SD, CV and Juilland's D on the relative frequencies r_i = v_i / size_i of the parts, since
      the parts differ in size (Gries 2008; Brezina 2018: ch. 2): SD is the population
      standard deviation of the r_i (per million), CV = SD / mean(r_i), and
      D = 1 - CV / sqrt(n - 1) (Juilland & Chang-Rodríguez 1964), with n the number of parts:
      1 = the same relative frequency in every part, 0 = all the occurrences in one part."""
    v = np.asarray(hits_per_part, float)
    s = np.asarray(part_sizes, float)
    keep = s > 0
    v, s = v[keep], s[keep]
    total = v.sum()
    if total == 0 or len(v) < 2:
        return None
    r = v / s
    sd = r.std()
    cv = sd / r.mean()
    s = s / s.sum()
    dp = 0.5 * np.abs(v / total - s).sum()
    dpnorm = dp / (1 - s.min())
    return {"dp": float(dp), "dp_norm": float(dpnorm),
            "range": int((v > 0).sum()), "parts": int(len(v)),
            "sd": float(sd * 1e6), "cv": float(cv), "juilland_d": float(1 - cv / np.sqrt(len(v) - 1))}


def dp_sparse(item, part, count, f, sizes, parts):
    """The measures of dispersion() for many items at once, from the non-zero counts only:
    item, part, count: one entry per (item, part) where the item occurs; f: frequency of each item
    (the sum of its counts); sizes: size of every part; parts: the parts taken into account (a
    part of size 0 never is). Returns arrays dp, dp_norm, sd (per million), cv, juilland_d.
    - DP: with s_i the share of part i, sum_i |v_i/f - s_i| = 1 + sum over the parts where
      v_i > 0 of (|v_i/f - s_i| - s_i), since the parts without the item contribute s_i each and
      all the s_i sum to 1.
    - SD, CV, D: the relative frequencies r_i = v_i / size_i are 0 in the other parts, so
      mean = sum(r_i) / n and SD² = sum(r_i²) / n - mean² over the n parts."""
    sz = np.where(np.asarray(parts, bool), np.asarray(sizes, float), 0.0)
    keep = sz > 0
    n = int(keep.sum())
    s = sz / sz.sum()
    f = np.asarray(f, float)
    item = np.asarray(item)
    part = np.asarray(part)
    count = np.asarray(count, float)
    sp = s[part]
    term = np.abs(count / f[item] - sp) - sp
    dp = 0.5 * (1.0 + np.bincount(item, weights=term, minlength=len(f)))
    dp = np.clip(dp, 0.0, 1.0)
    r = count / sz[part]
    mean = np.bincount(item, weights=r, minlength=len(f)) / n
    var = np.bincount(item, weights=r * r, minlength=len(f)) / n - mean * mean
    sd = np.sqrt(np.clip(var, 0.0, None))
    with np.errstate(divide="ignore", invalid="ignore"):
        cv = sd / mean
    d = np.clip(1.0 - cv / np.sqrt(n - 1), 0.0, 1.0)
    return {"dp": dp, "dp_norm": dp / (1.0 - s[keep].min()), "sd": sd * 1e6, "cv": cv, "juilland_d": d}


# --------------------------------------------------------------------- group comparisons
# - Mann, H. B. & Whitney, D. R. (1947). On a test of whether one of two random variables is
#   stochastically larger than the other. Annals of Mathematical Statistics 18(1), 50-60.
# - Kruskal, W. H. & Wallis, W. A. (1952). Use of ranks in one-criterion variance analysis.
#   Journal of the American Statistical Association 47(260), 583-621.
# - Welch, B. L. (1947). The generalization of "Student's" problem when several different
#   population variances are involved. Biometrika 34(1-2), 28-35.
# - Kerby, D. S. (2014). The simple difference formula: An approach to teaching nonparametric
#   correlation. Comprehensive Psychology 3, 11.IT.3.1.
# - Tomczak, M. & Tomczak, E. (2014). The need to report effect size estimates revisited.
#   Trends in Sport Sciences 1(21), 19-25.   (epsilon squared for Kruskal-Wallis)
# - Lijffijt, J. et al. (2016). Significance testing of word frequencies in corpora.
#   Digital Scholarship in the Humanities 31(2), 374-397.   (bootstrap test over texts)
# - Berry, G. & Armitage, P. (1995). Mid-P confidence intervals: A brief review. Journal of the Royal
#   Statistical Society D (The Statistician) 44(4), 417-423.
from scipy import stats as _st


def describe(x):
    x = np.asarray(x, float)
    if not len(x):
        return None
    q1, med, q3 = np.percentile(x, [25, 50, 75])
    iqr = q3 - q1
    lo_w = x[x >= q1 - 1.5 * iqr].min()
    hi_w = x[x <= q3 + 1.5 * iqr].max()
    return {"n": int(len(x)), "mean": float(x.mean()), "sd": float(x.std(ddof=1)) if len(x) > 1 else 0.0,
            "median": float(med), "q1": float(q1), "q3": float(q3), "min": float(x.min()), "max": float(x.max()),
            "whisker_lo": float(lo_w), "whisker_hi": float(hi_w),
            "outliers": int(((x < lo_w) | (x > hi_w)).sum())}


def kruskal(groups):
    groups = [np.asarray(g, float) for g in groups if len(g)]
    if len(groups) < 2:
        return None
    n = sum(len(g) for g in groups)
    try:
        if np.ptp(np.concatenate(groups)) == 0:     # all values identical (recent SciPy returns nan)
            raise ValueError
        h, p = _st.kruskal(*groups)
    except ValueError:  # all values identical
        return {"h": 0.0, "df": len(groups) - 1, "p": 1.0, "epsilon2": 0.0, "n": n}
    return {"h": float(h), "df": len(groups) - 1, "p": float(p), "epsilon2": float(h / (n - 1)), "n": n}


def text_level_pair(a, b):
    """a, b: per-text relative frequencies of two groups."""
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return _text_level_pair(a, b)


def _text_level_pair(a, b):
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    n1, n2 = len(a), len(b)
    out = {}
    if n1 and n2:
        try:
            u, p = _st.mannwhitneyu(a, b, alternative="two-sided")
            # every value tied (e.g. no hit in any document): no variance, p undefined; nothing differs
            out.update(mw_u=float(u), mw_p=1.0 if np.isnan(p) else float(p), r_rb=float(2 * u / (n1 * n2) - 1))
        except ValueError:
            out.update(mw_u=None, mw_p=1.0, r_rb=0.0)
    if n1 > 1 and n2 > 1:
        with np.errstate(all="ignore"):
            t, p = _st.ttest_ind(a, b, equal_var=False)
        sp = np.sqrt(((n1 - 1) * a.var(ddof=1) + (n2 - 1) * b.var(ddof=1)) / (n1 + n2 - 2))
        out.update(welch_t=None if np.isnan(t) else float(t), welch_p=1.0 if np.isnan(p) else float(p),
                   cohen_d=float((a.mean() - b.mean()) / sp) if sp > 0 else 0.0)
    return out


def log_ratio_ci(a, b, c, d, z=1.959964):
    """Log Ratio (Hardie 2014) with a 95% CI from the Poisson approximation
    var(ln RR) = 1/a + 1/b (zero counts replaced by 0.5)."""
    a2, b2 = max(a, 0.5), max(b, 0.5)
    lr = np.log2((a2 / c) / (b2 / d))
    se = np.sqrt(1 / a2 + 1 / b2) / np.log(2)
    return float(lr), float(lr - z * se), float(lr + z * se)


def poisson_ci(k, conf=0.95):
    """Exact two-sided interval for the mean of a Poisson count k (Garwood 1936):
    [chi2_{a/2}(2k) / 2, chi2_{1-a/2}(2k + 2) / 2], a = 1 - conf, the lower bound 0 when k = 0.
    For k = 0 the upper bound is 3.689 at 95%.
    - Garwood, F. (1936). Fiducial limits for the Poisson distribution. Biometrika 28(3-4), 437-442."""
    k = float(k)
    a = 1.0 - conf
    lo = chi2.ppf(a / 2, 2 * k) / 2 if k > 0 else 0.0
    return float(lo), float(chi2.ppf(1 - a / 2, 2 * k + 2) / 2)


def bootstrap_rel(hits, sizes, n_boot, rng):
    """Resample texts with replacement; returns n_boot corpus-level relative frequencies."""
    hits = np.asarray(hits, float)
    sizes = np.asarray(sizes, float)
    n = len(hits)
    out = np.empty(n_boot)
    step = max(1, 4_000_000 // max(n, 1))  # bound memory
    for s in range(0, n_boot, step):
        k = min(step, n_boot - s)
        idx = rng.integers(0, n, size=(k, n))
        out[s:s + k] = hits[idx].sum(1) / sizes[idx].sum(1)
    return out


# Permutation test on units (texts or units of observation).
# - Janssen, A. (1997). Studentized permutation tests for non-i.i.d. hypotheses and the generalized
#   Behrens-Fisher problem. Statistics & Probability Letters 36(1), 9-21.
# - Chung, E. & Romano, J. P. (2013). Exact and asymptotically robust permutation tests.
#   The Annals of Statistics 41(2), 484-507.
# - Phipson, B. & Smyth, G. K. (2010). Permutation p-values should never be zero: calculating exact
#   p-values when permutations are randomly drawn. Statistical Applications in Genetics and
#   Molecular Biology 9(1), article 39.
# - Cochran, W. G. (1977). Sampling Techniques, 3rd ed. New York: Wiley.  (ch. 6: variance of a ratio
#   estimator)
def _pooled_t(m, h, z, studentize):
    """For each row of the boolean matrix m (True = group A), the difference of pooled relative
    frequencies r_A - r_B, divided by its linearisation standard error when studentize."""
    mf = m.astype(float)
    nf = 1.0 - mf
    HA, ZA = mf @ h, mf @ z
    HB, ZB = nf @ h, nf @ z
    with np.errstate(divide="ignore", invalid="ignore"):
        ra, rb = HA / ZA, HB / ZB
        d = ra - rb
        if not studentize:
            return d
        na, nb = mf.sum(1), nf.sum(1)
        # Var(r) ~ n/(n-1) * sum_i (h_i - r z_i)^2 / Z^2 (Cochran 1977: section 6.3), expanded so that
        # it needs only matrix products: sum (h - r z)^2 = sum h^2 - 2 r sum h z + r^2 sum z^2
        h2, hz, z2 = h * h, h * z, z * z
        sa = mf @ h2 - 2 * ra * (mf @ hz) + ra * ra * (mf @ z2)
        sb = nf @ h2 - 2 * rb * (nf @ hz) + rb * rb * (nf @ z2)
        v = na / (na - 1) * np.maximum(sa, 0) / ZA ** 2 + nb / (nb - 1) * np.maximum(sb, 0) / ZB ** 2
        se = np.sqrt(v)
        t = np.where(se > 0, d / se, np.where(d == 0, 0.0, np.sign(d) * np.inf))
    return t


def permutation_pair(ha, za, hb, zb, n_perm, rng, max_exact=None):
    """Two-sided permutation test of H0: the units of A and B are exchangeable (same distribution
    of hits and sizes), with the statistic of the bootstrap test (difference of the pooled relative
    frequencies Sum h / Sum z of the two groups), studentized with the linearisation variance of a
    ratio estimator when each group has at least 2 units (Janssen 1997; Chung & Romano 2013: the
    studentized test stays exact under exchangeability and is asymptotically valid for equality of
    the pooled frequencies when the groups differ in variance or size).
    The labels are permuted among the na + nb units. When C(na + nb, na) <= max_exact (default
    n_perm), every relabelling is enumerated and p is exact; otherwise n_perm random relabellings
    are drawn and p = (1 + #{|T*| >= |T|}) / (1 + n_perm) (Phipson & Smyth 2010).
    Returns {"perm_p", "perm_exact", "perm_n"}."""
    import itertools
    import math
    ha, za, hb, zb = (np.asarray(x, float) for x in (ha, za, hb, zb))
    na, nb = len(ha), len(hb)
    if na == 0 or nb == 0 or n_perm <= 0:
        return {"perm_p": None, "perm_exact": None, "perm_n": 0}
    h, z = np.r_[ha, hb], np.r_[za, zb]
    n = na + nb
    studentize = na > 1 and nb > 1
    obs = np.zeros((1, n), bool)
    obs[0, :na] = True
    t0 = abs(float(_pooled_t(obs, h, z, studentize)[0]))
    tol = 1e-9 * max(1.0, t0) if np.isfinite(t0) else 0.0
    total = math.comb(n, na)
    exact = total <= (max_exact if max_exact is not None else n_perm)
    count, done = 0, 0
    step = max(1, 2_000_000 // n)                       # bound memory: step x n booleans
    if exact:
        combos = itertools.combinations(range(n), na)
        while True:
            block = list(itertools.islice(combos, step))
            if not block:
                break
            m = np.zeros((len(block), n), bool)
            m[np.arange(len(block))[:, None], np.array(block)] = True
            count += int((np.abs(_pooled_t(m, h, z, studentize)) >= t0 - tol).sum())
            done += len(block)
        return {"perm_p": count / total, "perm_exact": True, "perm_n": int(total)}
    base = np.zeros(n, bool)
    base[:na] = True
    while done < n_perm:
        k = min(step, n_perm - done)
        m = rng.permuted(np.tile(base, (k, 1)), axis=1)
        count += int((np.abs(_pooled_t(m, h, z, studentize)) >= t0 - tol).sum())
        done += k
    return {"perm_p": (1 + count) / (1 + n_perm), "perm_exact": False, "perm_n": int(n_perm)}


def bootstrap_pair(ra, rb):
    """Two-tailed bootstrap test of Lijffijt et al. (2016: section 3.7, eqs 5-7) and percentile 95% CI of
    log2(ra/rb). ra[i], rb[i]: the i-th bootstrap replicates of the two groups (texts resampled).
    p = (1/N) sum H(ra_i - rb_i), H(x) = 1 if x > 0, 0.5 if x = 0, 0 if x < 0 (mid-P; Berry & Armitage 1995);
    p2 = 2 min(p, 1 - p); reported p* = (p2 N + 1) / (N + 1), so the smallest possible value is 1/(N + 1).
    A replicate with a zero frequency gives an infinite log ratio: a CI bound that falls on such
    replicates is unbounded and returned as None (minus or plus infinity)."""
    ra = np.asarray(ra, float)
    rb = np.asarray(rb, float)
    n = len(ra)
    h = np.where(ra > rb, 1.0, np.where(ra == rb, 0.5, 0.0))
    p1 = h.mean()
    p2 = 2 * min(p1, 1 - p1)
    p = (p2 * n + 1) / (n + 1)
    with np.errstate(divide="ignore", invalid="ignore"):
        lr = np.log2(ra) - np.log2(rb)
    lr = lr[~np.isnan(lr)]                       # 0/0: no information on the ratio
    if not len(lr):
        return {"boot_p": float(p), "boot_lr_lo": None, "boot_lr_hi": None}
    # order statistics (no interpolation, which would mix finite and infinite values)
    lo, hi = np.percentile(lr, [2.5, 97.5], method="inverted_cdf")
    fin = lambda v: float(v) if np.isfinite(v) else None
    return {"boot_p": float(p), "boot_lr_lo": fin(lo), "boot_lr_hi": fin(hi)}


# --------------------------------------------------------------------- change over time
# - Cleveland, W. S. (1979). Robust locally weighted regression and smoothing scatterplots.
#   Journal of the American Statistical Association 74(368), 829-836.
# - Kendall, M. G. (1938). A new measure of rank correlation. Biometrika 30(1-2), 81-93.
# - Mann, H. B. (1945). Nonparametric tests against trend. Econometrica 13(3), 245-259.
# - Theil, H. (1950). A rank-invariant method of linear and polynomial regression analysis, I-III.
#   Proceedings of the Koninklijke Nederlandse Akademie van Wetenschappen 53, 386-392, 521-525, 1397-1412.
# - Sen, P. K. (1968). Estimates of the regression coefficient based on Kendall's tau.
#   Journal of the American Statistical Association 63(324), 1379-1389.
def lowess(x, y, frac=0.5, iters=2):
    """Locally weighted linear regression (tricube weights) with robustifying iterations."""
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    n = len(x)
    if n < 3:
        return y.copy()
    r = max(3, int(np.ceil(frac * n)))
    if n < 10:
        iters = 0  # robustness iterations are unstable with very few points
    fit = np.zeros(n)
    rob = np.ones(n)
    for _ in range(iters + 1):
        for i in range(n):
            d = np.abs(x - x[i])
            h = np.sort(d)[r - 1] or 1e-12
            w = np.clip(1 - (d / (h * 1.000001)) ** 3, 0, None) ** 3 * rob
            sw = w.sum()
            if sw <= 0:
                fit[i] = y[i]
                continue
            mx = (w * x).sum() / sw
            my = (w * y).sum() / sw
            vx = (w * (x - mx) ** 2).sum()
            b = (w * (x - mx) * (y - my)).sum() / vx if vx > 0 else 0.0
            fit[i] = my + b * (x[i] - mx)
        res = y - fit
        s = np.median(np.abs(res))
        if s == 0:
            break
        u = np.clip(res / (6 * s), -1, 1)
        rob = (1 - u ** 2) ** 2
    return fit


def trend(x, y):
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    if len(x) < 3:
        return None
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        tau, p = _st.kendalltau(x, y)          # tau-b; NaN when x or y is constant
        slope, intercept, lo, hi = _st.theilslopes(y, x)
    return {"tau": _fin(tau), "tau_p": _fin(p), "slope": _fin(slope), "slope_lo": _fin(lo),
            "slope_hi": _fin(hi), "intercept": _fin(intercept), "n": int(len(x))}


def spearman(x, y):
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    if len(x) < 3:
        return None
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        rho, p = _st.spearmanr(x, y)           # NaN when x or y is constant
    return {"rho": _fin(rho), "p": _fin(p), "n": int(len(x))}


# --------------------------------------------------------------------- average reduced frequency
# Savický, P. & Hlaváčová, J. (2002). Measures of word commonness. Journal of Quantitative
#   Linguistics 9(3), 215-231.
def arf_grouped(gid, pos, N):
    """ARF of each group of occurrences in a text of N positions.
    gid: group (item) of each occurrence; pos: its position (0..N-1).
    ARF = (1/v) * sum_i min(d_i, v), v = N/f, d_i = distance to the previous occurrence,
    d_1 = p_1 + N - p_f (the text is treated as circular).
    Returns (group ids, f, arf)."""
    gid = np.asarray(gid)
    pos = np.asarray(pos, np.int64)
    if not len(pos) or N <= 0:
        return gid[:0], np.zeros(0, np.int64), np.zeros(0)
    o = np.lexsort((pos, gid))
    g, p = gid[o], pos[o]
    starts = np.flatnonzero(np.r_[True, g[1:] != g[:-1]])
    ends = np.r_[starts[1:], len(g)]
    f = ends - starts
    v = N / f
    d = np.empty(len(p), float)
    d[1:] = p[1:] - p[:-1]
    d[starts] = p[starts] + N - p[ends - 1]
    s = np.add.reduceat(np.minimum(d, np.repeat(v, f)), starts)
    return g[starts], f, s / v


# --------------------------------------------------------------------- lexical diversity
# Dugast, D. (1979). Vocabulaire et stylistique. I: Théâtre et dialogue. Geneva: Slatkine.
# Tweedie, F. J. & Baayen, R. H. (1998). How variable may a constant be? Measures of lexical
#   richness in perspective. Computers and the Humanities 32(5), 323-352.
# Covington, M. A. & McFall, J. D. (2010). Cutting the Gordian knot: The moving-average
#   type-token ratio (MATTR). Journal of Quantitative Linguistics 17(2), 94-100.
def uber(n, v):
    """Dugast's Uber index U = (log10 N)^2 / (log10 N - log10 V); None when V = N."""
    n = np.asarray(n, float)
    v = np.asarray(v, float)
    with np.errstate(all="ignore"):
        u = np.log10(n) ** 2 / (np.log10(n) - np.log10(v))
    return np.where((n > 1) & (v < n) & (v > 0), u, np.nan)


def pairwise_mw(groups, clash=()):
    """Mann-Whitney U with rank-biserial r for every pair of groups (label, values), Bonferroni.
    clash: pairs (i, j) of groups that share documents: effect sizes only, no test."""
    pairs = []
    for i in range(len(groups)):
        for j in range(i + 1, len(groups)):
            (la, a), (lb, b) = groups[i], groups[j]
            if len(a) and len(b):
                r = text_level_pair(a, b)
                if (la, lb) in clash:
                    r.update(mw_u=None, mw_p=None)
                pairs.append({"a": la, "b": lb, "median_a": float(np.median(a)), "median_b": float(np.median(b)),
                              "mw_u": r.get("mw_u"), "mw_p": r.get("mw_p"), "r_rb": r.get("r_rb"),
                              "cohen_d": r.get("cohen_d")})
    m = max(1, sum(r["mw_p"] is not None for r in pairs))
    for r in pairs:
        r["mw_p_adj"] = None if r["mw_p"] is None else min(1.0, r["mw_p"] * m)
    return pairs


# --------------------------------------------------------------------- coded concordance lines
# - Wilson, E. B. (1927). Probable inference, the law of succession, and statistical inference.
#   Journal of the American Statistical Association 22(158), 209-212.
# - Cramér, H. (1946). Mathematical Methods of Statistics. Princeton: Princeton University Press.
# - Agresti, A. (2013). Categorical Data Analysis (3rd ed.). Hoboken: Wiley.   (adjusted residuals)
# - Hope, A. C. A. (1968). A simplified Monte Carlo significance test procedure. Journal of the
#   Royal Statistical Society B 30(3), 582-598.   (simulated p-value)
# - Cochran, W. G. (1954). Some methods for strengthening the common χ² tests. Biometrics 10(4), 417-451.
# - Armitage, P. (1955). Tests for linear trends in proportions and frequencies. Biometrics 11(3), 375-386.
# - Cohen, J. (1960). A coefficient of agreement for nominal scales. Educational and Psychological
#   Measurement 20(1), 37-46.
# - Krippendorff, K. (2004). Content Analysis: An Introduction to Its Methodology (2nd ed.).
#   Thousand Oaks: Sage.
# - Artstein, R. & Poesio, M. (2008). Inter-coder agreement for computational linguistics.
#   Computational Linguistics 34(4), 555-596.
def wilson(k, n, z=1.959964):
    k = np.asarray(k, float)
    n = np.asarray(n, float)
    with np.errstate(all="ignore"):
        p = k / n
        den = 1 + z * z / n
        c = (p + z * z / (2 * n)) / den
        h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return np.where(n > 0, c - h, np.nan), np.where(n > 0, c + h, np.nan)


def _chi2_stat(t):
    r = t.sum(1, keepdims=True)
    c = t.sum(0, keepdims=True)
    e = r * c / t.sum()
    with np.errstate(all="ignore"):
        return np.nansum(np.where(e > 0, (t - e) ** 2 / e, 0.0))


def crosstab(x, y, nx, ny, n_sim=10000, seed=12345):
    """x, y: integer codes (0..nx-1, 0..ny-1) of the same lines. Returns the table and its tests:
    Pearson χ², Monte Carlo p (permuting y), Cramér's V, adjusted residuals, Fisher for 2×2."""
    x = np.asarray(x, np.int64)
    y = np.asarray(y, np.int64)
    t = np.bincount(x * ny + y, minlength=nx * ny).reshape(nx, ny).astype(float)
    rows, cols = t.sum(1) > 0, t.sum(0) > 0
    tt = t[rows][:, cols]
    n = tt.sum()
    out = {"table": t.astype(int).tolist(), "n": int(n)}
    if tt.shape[0] < 2 or tt.shape[1] < 2:
        return out
    r = tt.sum(1, keepdims=True)
    c = tt.sum(0, keepdims=True)
    e = r * c / n
    chi2 = float(((tt - e) ** 2 / e).sum())
    df = (tt.shape[0] - 1) * (tt.shape[1] - 1)
    adj = (tt - e) / np.sqrt(e * (1 - r / n) * (1 - c / n))
    full_adj = np.full(t.shape, np.nan)
    full_adj[np.ix_(rows, cols)] = adj
    full_e = np.full(t.shape, np.nan)
    full_e[np.ix_(rows, cols)] = e
    out.update(chi2=chi2, df=int(df), p=float(_st.chi2.sf(chi2, df)),
               cramers_v=float(np.sqrt(chi2 / (n * (min(tt.shape) - 1)))),
               expected=[[None if np.isnan(v) else round(float(v), 3) for v in row] for row in full_e],
               adj_residuals=[[None if np.isnan(v) else float(v) for v in row] for row in full_adj],
               min_expected=float(e.min()), small_expected=int((e < 5).sum()), cells=int(e.size))
    if n_sim:
        keep = rows[x] & cols[y]
        xr = np.searchsorted(np.flatnonzero(rows), x[keep])
        yr = np.searchsorted(np.flatnonzero(cols), y[keep])
        R, C = tt.shape
        rng = np.random.default_rng(seed)
        ge = 0
        for _ in range(0, n_sim, 500):
            b = min(500, n_sim - _)
            perm = np.argsort(rng.random((b, len(yr))), axis=1)
            yp = yr[perm]
            idx = xr[None, :] * C + yp + (np.arange(b) * R * C)[:, None]
            tabs = np.bincount(idx.ravel(), minlength=b * R * C).reshape(b, R, C).astype(float)
            stat = ((tabs - e) ** 2 / e).sum(axis=(1, 2))
            ge += int((stat >= chi2 - 1e-9).sum())
        out["p_sim"] = (ge + 1) / (n_sim + 1)
        out["n_sim"] = int(n_sim)
    if tt.shape == (2, 2):
        odds, p = _st.fisher_exact(tt.astype(int))
        out["fisher_p"] = float(p)
        out["odds_ratio"] = float(odds)
    return out


def cochran_armitage(k, n, scores):
    """Trend in the proportions k/n across ordered groups with the given scores (two-sided)."""
    k = np.asarray(k, float)
    n = np.asarray(n, float)
    s = np.asarray(scores, float)
    N, K = n.sum(), k.sum()
    if N == 0 or K == 0 or K == N or len(n) < 3:
        return None
    p = K / N
    T = (s * (k - n * p)).sum()
    var = p * (1 - p) * ((n * s * s).sum() - (n * s).sum() ** 2 / N)
    if var <= 0:
        return None
    z = T / np.sqrt(var)
    return {"z": float(z), "p": float(2 * _st.norm.sf(abs(z)))}


def _kappa(a, b, k):
    n = len(a)
    t = np.bincount(a * k + b, minlength=k * k).reshape(k, k) / n
    po = np.trace(t)
    pe = (t.sum(1) * t.sum(0)).sum()
    return (po - pe) / (1 - pe) if pe < 1 else np.nan, po


def _alpha(a, b, k):
    vals = np.concatenate([a, b])
    nc = np.bincount(vals, minlength=k).astype(float)
    n = nc.sum()
    disagree = 2.0 * (a != b).sum()             # off-diagonal coincidences
    de = (nc.sum() ** 2 - (nc ** 2).sum())       # sum over c != k of n_c n_k
    return 1 - (n - 1) * disagree / de if de > 0 else np.nan


def agreement(a, b, k, n_boot=1000, seed=12345):
    """Two coders, same lines, nominal categories 0..k-1."""
    a = np.asarray(a, np.int64)
    b = np.asarray(b, np.int64)
    n = len(a)
    if n < 2:
        return None
    kap, po = _kappa(a, b, k)
    al = _alpha(a, b, k)
    out = {"n": int(n), "agreement": float(po), "kappa": None if np.isnan(kap) else float(kap),
           "alpha": None if np.isnan(al) else float(al),
           "confusion": np.bincount(a * k + b, minlength=k * k).reshape(k, k).astype(int).tolist()}
    if n_boot and n >= 10:
        rng = np.random.default_rng(seed)
        ks, als = [], []
        for _ in range(n_boot):
            i = rng.integers(0, n, n)
            ks.append(_kappa(a[i], b[i], k)[0])
            als.append(_alpha(a[i], b[i], k))
        ks, als = np.array(ks), np.array(als)
        if np.isfinite(ks).sum() > n_boot / 2:
            out["kappa_ci"] = [float(np.nanpercentile(ks, 2.5)), float(np.nanpercentile(ks, 97.5))]
        if np.isfinite(als).sum() > n_boot / 2:
            out["alpha_ci"] = [float(np.nanpercentile(als, 2.5)), float(np.nanpercentile(als, 97.5))]
    return out


# ------------------------------------------------------------------ progression (positions in a text)
def bw_silverman(x) -> float | None:
    """Silverman's rule of thumb for a Gaussian kernel (Silverman 1986, eq. 3.31, p. 48):
    h = 0.9 min(s, IQR / 1.34) n^(-1/5), s the sample standard deviation (n - 1), IQR from the
    linearly interpolated quartiles; as R's bw.nrd0, when the IQR is 0 the standard deviation
    is used, then |x_1|, then 1. None below two observations."""
    x = np.asarray(x, float)
    n = len(x)
    if n < 2:
        return None
    hi = float(np.std(x, ddof=1))
    q1, q3 = np.percentile(x, [25, 75])
    lo = min(hi, float(q3 - q1) / 1.34)
    if not lo:
        lo = hi or abs(float(x[0])) or 1.0
    return 0.9 * lo * n ** -0.2


def kde_reflected(x, length: float, h: float, m: int) -> np.ndarray:
    """Kernel estimate of the intensity of points x in [0, length] (points per unit of length, so
    that it integrates to len(x)) at the m grid points (j + 1/2) length / m: Gaussian kernel of
    standard deviation h, reflected at both ends (Schuster 1985), the reflections repeated so that
    no mass is lost however large h is. Computed by linear binning on the grid (Wand 1994) and a
    circular convolution of the even extension (period 2 length) with the Fourier transform of
    the Gaussian, which sums the kernel over all the reflections at once."""
    x = np.asarray(x, float)
    d = length / m
    c = np.zeros(m)
    if len(x):
        g = x / d - 0.5                      # grid coordinates: point j is at (j + 1/2) d
        g = np.clip(g, 0, m - 1)             # beyond the outer grid points: all on the edge point
        j = np.minimum(np.floor(g).astype(np.int64), m - 2) if m > 1 else np.zeros(len(g), np.int64)
        w = g - j
        if m > 1:
            np.add.at(c, j, 1 - w)
            np.add.at(c, j + 1, w)
        else:
            c[0] = len(x)
    e = np.concatenate([c, c[::-1]])         # the even extension, period 2 m grid steps
    f = np.fft.rfftfreq(2 * m, d=d)          # cycles per unit of length
    phi = np.exp(-0.5 * (2 * np.pi * f * h) ** 2)
    return np.fft.irfft(np.fft.rfft(e) * phi, n=2 * m)[:m] / d
