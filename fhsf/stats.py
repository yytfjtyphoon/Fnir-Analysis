"""Small statistical helpers used by fHSF IBC calculations."""

from __future__ import annotations

import math
import warnings

import numpy as np

try:  # pragma: no cover - scipy availability is environment-dependent.
    from scipy import stats as _scipy_stats
except Exception:  # pragma: no cover
    _scipy_stats = None


DEFAULT_FREQ_RANGE = (0.0099, 2.01)


def frequency_mask(
    frequency: np.ndarray,
    freq_range: tuple[float | None, float | None] = DEFAULT_FREQ_RANGE,
) -> np.ndarray:
    """Return a boolean mask for MATLAB's WTC frequency-of-interest window."""

    freq = np.asarray(frequency, dtype=float)
    min_freq, max_freq = freq_range
    mask = np.ones(freq.shape, dtype=bool)
    if min_freq is not None:
        mask &= freq > float(min_freq)
    if max_freq is not None:
        mask &= freq <= float(max_freq)
    return mask


def trim_samples_from_seconds(trim_seconds: float, dt: float) -> int:
    """Convert a symmetric trim duration to sample count."""

    if trim_seconds <= 0:
        return 0
    if dt <= 0:
        raise ValueError("dt must be positive.")
    return int(round(float(trim_seconds) / float(dt)))


def nanmean_over_time(coherence: np.ndarray, trim_samples: int = 0) -> np.ndarray:
    """Average coherence over the time axis, ignoring NaNs.

    ``coherence`` is expected to be shaped ``(frequency, time)``. If the trim
    removes the whole time axis, an all-NaN vector is returned.
    """

    arr = np.asarray(coherence, dtype=float)
    if arr.ndim != 2:
        raise ValueError("coherence must be a 2D array shaped (frequency, time).")
    if trim_samples < 0:
        raise ValueError("trim_samples must be non-negative.")
    if trim_samples:
        if arr.shape[1] <= trim_samples * 2:
            return np.full(arr.shape[0], np.nan, dtype=float)
        arr = arr[:, trim_samples:-trim_samples]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        return np.nanmean(arr, axis=1)


def safe_pearsonr(x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """Pearson correlation that tolerates NaNs and degenerate input."""

    x_arr = np.asarray(x, dtype=float).ravel()
    y_arr = np.asarray(y, dtype=float).ravel()
    n = min(x_arr.size, y_arr.size)
    if n < 2:
        return math.nan, math.nan
    x_arr = x_arr[:n]
    y_arr = y_arr[:n]
    finite = np.isfinite(x_arr) & np.isfinite(y_arr)
    if finite.sum() < 2:
        return math.nan, math.nan
    x_arr = x_arr[finite]
    y_arr = y_arr[finite]
    if np.nanstd(x_arr) == 0 or np.nanstd(y_arr) == 0:
        return math.nan, math.nan
    if _scipy_stats is not None:
        corr, p_value = _scipy_stats.pearsonr(x_arr, y_arr)
        return float(corr), float(p_value)
    return float(np.corrcoef(x_arr, y_arr)[0, 1]), math.nan


def bounded_nanmean(values: np.ndarray, axis: int | None = None) -> np.ndarray:
    """NaN-aware mean for coherence values, clipped to the valid [0, 1] range."""

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        out = np.nanmean(values, axis=axis)
    return np.clip(out, 0.0, 1.0)
