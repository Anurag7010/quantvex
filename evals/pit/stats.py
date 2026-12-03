"""Metrics: accuracy, macro-F1, bootstrap CIs, McNemar, confusion, latency/tokens."""
import numpy as np
from statsmodels.stats.contingency_tables import mcnemar

LABELS = ["BULLISH", "BEARISH", "HOLD"]
_IDX = {lab: i for i, lab in enumerate(LABELS)}


def _codes(y_true, y_pred):
    return np.array([_IDX[t] * 3 + _IDX[p] for t, p in zip(y_true, y_pred)])


def _metrics(cm):
    """cm: (..., 3, 3) true x pred -> (accuracy, macro_f1), each shaped (...)."""
    tp = np.diagonal(cm, axis1=-2, axis2=-1).astype(float)
    fp, fn = cm.sum(-2) - tp, cm.sum(-1) - tp
    den = 2 * tp + fp + fn
    f1 = np.where(den > 0, 2 * tp / np.where(den > 0, den, 1), 0.0)
    return tp.sum(-1) / cm.sum((-2, -1)), f1.mean(-1)


def confusion(y_true, y_pred):
    return np.bincount(_codes(y_true, y_pred), minlength=9).reshape(3, 3)


def accuracy(y_true, y_pred):
    return float(_metrics(confusion(y_true, y_pred))[0])


def macro_f1(y_true, y_pred):
    return float(_metrics(confusion(y_true, y_pred))[1])


def bootstrap_ci(y_true, y_pred, metric="accuracy", n_boot=10_000, seed=0, groups=None):
    """95% percentile bootstrap over cases, or over whole groups (e.g. dates). metric: 'accuracy' | 'macro_f1'."""
    c = _codes(y_true, y_pred)
    rng = np.random.default_rng(seed)
    if groups is None:
        s = c[rng.integers(0, len(c), (n_boot, len(c)))]
        cm = np.stack([(s == k).sum(1) for k in range(9)], 1)
    else:
        g = np.unique(groups, return_inverse=True)[1]
        per = np.stack([np.bincount(c[g == i], minlength=9) for i in range(g.max() + 1)])
        cm = per[rng.integers(0, len(per), (n_boot, len(per)))].sum(1)
    v = _metrics(cm.reshape(n_boot, 3, 3))[0 if metric == "accuracy" else 1]
    return float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))


def mcnemar_p(correct_a, correct_b):
    """Exact McNemar p-value on paired correctness (bool arrays over shared cases)."""
    a, b = np.asarray(correct_a, bool), np.asarray(correct_b, bool)
    table = [[(a & b).sum(), (a & ~b).sum()], [(~a & b).sum(), (~a & ~b).sum()]]
    return float(mcnemar(table, exact=True).pvalue)


def latency_pcts(ms):
    return float(np.percentile(ms, 50)), float(np.percentile(ms, 95))


def mean_tokens(tokens):
    t = [x for x in tokens if x is not None]
    return float(np.mean(t)) if t else None
