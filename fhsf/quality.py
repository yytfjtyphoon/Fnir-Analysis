from __future__ import annotations

import numpy as np

from .models import SD


def short_channel_indices(
    sd: SD,
    *,
    detector_threshold: float = 15,
    one_based: bool = False,
) -> np.ndarray:
    """Return short-channel indices using the MATLAB detector-id rule."""

    values = sd.short_channels(detector_threshold)
    return values + 1 if one_based else values


def long_channel_indices(
    sd: SD,
    *,
    detector_threshold: float = 15,
    one_based: bool = False,
) -> np.ndarray:
    """Return regular/long-channel indices using the MATLAB detector-id rule."""

    values = sd.long_channels(detector_threshold)
    return values + 1 if one_based else values


def normalize_channel_indices(channels: list[int] | np.ndarray, *, one_based: bool = True) -> np.ndarray:
    """Normalize user-facing channel ids to zero-based integer indices."""

    values = np.asarray(channels, dtype=int)
    return values - 1 if one_based else values

