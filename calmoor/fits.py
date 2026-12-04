"""Shared fit primitives used by cond.py/temp.py/press.py.

Every variance/SE here is computed with an explicit degrees-of-freedom term
(n - n_params) rather than a library default, since numpy/xarray and
pandas/scipy.stats disagree on the default ddof.

pooled_offset_with_threshold and pooled_offset_plain are kept as two distinct
functions rather than merged: the temperature model adds a combined-accuracy
threshold and verdict, while the pressure model is just the pooled offset
with no threshold or verdict. They represent different models and should not
share a name.
"""
import numpy as np
from scipy.stats import t as _t_dist


def fallback_std(std, acc):
    """Replace missing (NaN) per-stop uncertainty values with an accuracy constant, so a fit
    can still run on data where that column wasn't available (e.g. a different year/cruise
    where caldip didn't compute it).

    INPUT:
      std  =  per-stop uncertainty, one value per row     [ array-like of float ]
      acc  =  fallback accuracy constant                  [ float ]

    OUTPUT:
      std with any NaN entries replaced by acc; rows that already had a real
      value are left untouched                            [ np.ndarray of float ]
    """
    std = np.asarray(std, dtype=float).copy()
    missing = np.isnan(std)
    if missing.any():
        std[missing] = acc
    return std


def weighted_linear_fit(x, y, w):
    """Weighted least squares: minimize sum(w*(y - m*x - b)^2).
    beta = (X'WX)^-1 X'Wy, with X=[x, 1], W=diag(w); SE from
    Cov(beta) = sigma2*(X'WX)^-1, sigma2 = sum(w*resid^2)/(n-2).

    Testing abs(b) > 2*se_b is mathematically equivalent to the nested F-test
    of this model against a through-origin gain-only fit, for the special
    case of exactly one added parameter: F = t^2 = (b/se_b)^2.

    INPUT:
      x  =  regressor                                     [ array-like of float ]
      y  =  response                                       [ array-like of float ]
      w  =  per-point weight, same length as x/y            [ array-like of float ]

    OUTPUT:
      m_offset, b, se_m, se_b  =  fitted slope, intercept, and their standard
                                   errors; se_m/se_b are nan if dof < 1  [ 4 floats ]
    """
    X = np.column_stack([x, np.ones(len(x))])
    W = np.diag(w)
    A = X.T @ W @ X
    beta = np.linalg.solve(A, X.T @ W @ y)
    m_offset, b = beta
    resid = y - X @ beta
    dof = len(x) - 2
    if dof < 1:
        return m_offset, b, np.nan, np.nan
    sigma2 = np.sum(w * resid ** 2) / dof
    cov = sigma2 * np.linalg.inv(A)
    se_m, se_b = np.sqrt(cov[0, 0]), np.sqrt(cov[1, 1])
    return m_offset, b, se_m, se_b


def coef_significance(coef, se_coef, n, n_params=2, alpha=0.05):
    """Is a fitted coefficient (an intercept, or a slope) distinguishable from zero,
    using the real t-critical value for this fit's actual degrees of freedom
    (n - n_params) - not a fixed, large-sample-only "2 SE" stand-in.

    For exactly one added parameter, the nested F-test of a richer model against a
    simpler one reduces exactly to this two-sided t-test on that one parameter
    (F = t^2 - see weighted_linear_fit's docstring), so this is the nested F-test,
    done as the hand-checkable t-statistic rather than an opaque F-distribution call.
    scipy.stats.t.ppf(1 - alpha/2, dof) returns the same two-sided Student's t
    critical value a printed t-table would give for that dof - looked up by formula
    instead of by hand, not a different or additional assumption.

    At small n this matters: the "2" shortcut is only correct as dof -> infinity
    (true value ~1.96); at dof=2 it is 4.30, at dof=3 it is 3.18 - using the flat
    "2" at these real sample sizes makes a significance test too easy to pass,
    exactly where an added free parameter is most likely to reduce the residual
    sum of squares by chance alone, not because the effect is real.

    INPUT:
      coef      =  the fitted coefficient to test                 [ float ]
      se_coef   =  that coefficient's own standard error             [ float ]
      n         =  number of data points the fit used                 [ int ]
      n_params  =  number of fitted parameters (2 for an
                  intercept+slope fit)                                  [ int ]
      alpha     =  two-sided significance level                          [ float ]

    OUTPUT:
      dict with "t_crit", "significant"                           [ dict ]
    """
    dof = n - n_params
    if dof < 1 or not np.isfinite(se_coef) or se_coef == 0:
        return {"t_crit": float("nan"), "significant": False}
    t_crit = float(_t_dist.ppf(1 - alpha / 2, dof))
    return {"t_crit": t_crit, "significant": bool(abs(coef) > t_crit * se_coef)}


def gain_only_fit(inst, ctd, w):
    """Weighted least squares through the true origin: ctd ~ m*inst, no
    intercept - a pure gain error, truth=0 when raw=0.
    m = sum(w*inst*ctd) / sum(w*inst^2). The correction direction is
    multiply (corrected = m*inst), not divide.

    INPUT:
      inst  =  raw instrument reading (the regressor)       [ array-like of float ]
      ctd   =  reference/true value                          [ array-like of float ]
      w     =  per-point weight, same length as inst/ctd      [ array-like of float ]

    OUTPUT:
      m, rss  =  fitted gain and the weighted residual sum of squares  [ float, float ]
    """
    m = np.sum(w * inst * ctd) / np.sum(w * inst ** 2)
    resid = m * inst - ctd
    rss = float(np.sum(w * resid ** 2))
    return m, rss


def effective_n(w):
    """Kish's effective sample size for a set of weights (Kish 1965, Survey
    Sampling): how many equal-weight points would reduce variance by the same
    factor as these unequal ones. Equal weights give n_eff == n; one dominant
    weight collapses n_eff towards 1 regardless of how many points there are.

    INPUT:
      w  =  per-point weight                                  [ array-like of float ]

    OUTPUT:
      n_eff  =  (sum(w))^2 / sum(w^2)                           [ float ]
    """
    w = np.asarray(w, dtype=float)
    if len(w) == 0:
        return float("nan")
    return float(np.sum(w) ** 2 / np.sum(w ** 2))


def n_weights(std, n_matched):
    """Return 1/std^2, or n_matched/std^2 when n_matched is given - std here is the raw
    per-sample std within a stop, not yet an SE of that stop's mean (Var(mean) = std^2/n),
    so the correct inverse-variance weight needs n_matched; a missing (NaN) n_matched entry
    falls back to treating that stop as n_matched=1, matching the old (pre-n_matched) weight
    rather than dropping the stop.

    INPUT:
      std        =  per-stop raw std                              [ np.ndarray of float ]
      n_matched  =  per-stop sample count backing that std, or
                    None to weight by 1/std^2 only                 [ array-like of float or None ]

    OUTPUT:
      w  =  per-stop weight, same length as std                     [ np.ndarray of float ]
    """
    if n_matched is None:
        n_matched = np.ones_like(std)
    else:
        n_matched = np.asarray(n_matched, dtype=float)
        n_matched = np.where(np.isnan(n_matched), 1.0, n_matched)
    return n_matched / std ** 2


def pooled_offset_with_threshold(diff, std, acc_ctd, acc_inst, n_matched=None):
    """Inverse-variance-weighted mean offset, plus a combined-accuracy
    threshold (quadrature of acc_ctd, acc_inst, and the fit's own SE).

    INPUT:
      diff       =  per-stop offset (inst - ctd)                [ array-like of float ]
      std        =  per-stop uncertainty, same length as diff    [ array-like of float ]
      acc_ctd    =  reference instrument's accuracy constant      [ float ]
      acc_inst   =  moored instrument's accuracy constant          [ float ]
      n_matched  =  per-stop sample count backing std (see
                    _n_weights), or None to weight by 1/std^2
                    only                                             [ array-like of float or None ]

    OUTPUT:
      dict with "offset", "threshold", "n", "n_eff"             [ dict ]
    """
    diff = np.asarray(diff, dtype=float)
    std = np.asarray(std, dtype=float)
    n = len(diff)
    if n == 0:
        return {"offset": float("nan"), "threshold": float("nan"), "n": 0, "n_eff": float("nan")}
    w = n_weights(std, n_matched)
    offset = float(np.sum(w * diff) / np.sum(w))
    se = float(np.sqrt(1.0 / np.sum(w)))
    threshold = float(np.sqrt(acc_ctd ** 2 + acc_inst ** 2 + se ** 2))
    return {"offset": offset, "threshold": threshold, "n": n, "n_eff": effective_n(w)}


def pooled_offset_plain(diff, std, n_matched=None):
    """Inverse-variance-weighted mean offset - just the number, with no
    accuracy comparison or verdict.

    INPUT:
      diff       =  per-stop offset (inst - ctd)                   [ array-like of float ]
      std        =  per-stop uncertainty, same length as diff        [ array-like of float ]
      n_matched  =  per-stop sample count backing std (see
                    _n_weights), or None to weight by 1/std^2 only     [ array-like of float or None ]

    OUTPUT:
      dict with "offset", "n", "n_eff"                          [ dict ]
    """
    diff = np.asarray(diff, dtype=float)
    std = np.asarray(std, dtype=float)
    n = len(diff)
    if n == 0:
        return {"offset": float("nan"), "n": 0, "n_eff": float("nan")}
    w = n_weights(std, n_matched)
    offset = float(np.sum(w * diff) / np.sum(w))
    return {"offset": offset, "n": n, "n_eff": effective_n(w)}
