"""PSI y Kolmogorov-Smirnov.

La definición de PSI es la misma que usa mlops-churn-platform
(`churn.monitoring.drift`): bins por cuantiles de la referencia, un bin por
valor cuando hay pocos distintos, y un suelo de 1e-6 para no romper el log.
Un lote que dispara esta plataforma también dispararía el informe de la API.
"""

from __future__ import annotations

from collections import Counter

import numpy as np
from scipy import stats

EPS = 1e-6

NUMERIC_FEATURES = (
    "tenure_months",
    "monthly_charges",
    "total_charges",
    "num_products",
    "support_tickets_90d",
    "is_fiber",
)
CATEGORICAL_FEATURES = ("contract_type", "payment_method")
IGNORED_COLUMNS = frozenset({"churn", "subject_ref", "prediction_id"})


def bin_edges(reference: np.ndarray, bins: int = 10) -> np.ndarray:
    uniques = np.unique(reference)
    if len(uniques) == 0:
        return np.array([-np.inf, np.inf])
    if len(uniques) == 1:
        constant = float(uniques[0])
        inner = np.array([constant, np.nextafter(constant, np.inf)])
    elif len(uniques) <= bins:
        inner = (uniques[:-1] + uniques[1:]) / 2
    else:
        quantiles = np.unique(np.quantile(reference, np.linspace(0, 1, bins + 1)))
        inner = quantiles[1:-1]
        if len(inner) == 0:
            inner = (uniques[:-1] + uniques[1:]) / 2
    return np.concatenate(([-np.inf], np.asarray(inner, dtype=float), [np.inf]))


def _psi_from_proportions(reference: np.ndarray, current: np.ndarray) -> float:
    reference = np.asarray(reference, dtype=float) + EPS
    current = np.asarray(current, dtype=float) + EPS
    return float(np.sum((current - reference) * np.log(current / reference)))


def psi_numeric(reference: np.ndarray, current: np.ndarray, bins: int = 10) -> float:
    reference = np.asarray(reference, dtype=float)
    current = np.asarray(current, dtype=float)
    reference = reference[~np.isnan(reference)]
    current = current[~np.isnan(current)]
    if len(reference) == 0 or len(current) == 0:
        return 0.0
    edges = bin_edges(reference, bins)
    ref_counts, _ = np.histogram(reference, bins=edges)
    cur_counts, _ = np.histogram(current, bins=edges)
    ref_pct = ref_counts / max(int(ref_counts.sum()), 1)
    cur_pct = cur_counts / max(int(cur_counts.sum()), 1)
    return _psi_from_proportions(ref_pct, cur_pct)


def psi_categorical(reference: list[str], current: list[str]) -> float:
    categories = sorted(set(reference) | set(current))
    if not categories:
        return 0.0
    ref_counts = Counter(reference)
    cur_counts = Counter(current)
    ref_n = max(len(reference), 1)
    cur_n = max(len(current), 1)
    ref_pct = np.array([ref_counts[item] / ref_n for item in categories], dtype=float)
    cur_pct = np.array([cur_counts[item] / cur_n for item in categories], dtype=float)
    return _psi_from_proportions(ref_pct, cur_pct)


def ks_statistic(reference: np.ndarray, current: np.ndarray) -> float | None:
    reference = np.asarray(reference, dtype=float)
    current = np.asarray(current, dtype=float)
    reference = reference[~np.isnan(reference)]
    current = current[~np.isnan(current)]
    if len(reference) == 0 or len(current) == 0:
        return None
    result = stats.ks_2samp(reference, current, method="asymp")
    return float(result.statistic)
