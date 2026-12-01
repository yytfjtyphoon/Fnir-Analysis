from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import numpy as np
from scipy import signal

from .preprocessing import bandpass_filter


@dataclass(slots=True)
class HRChannel:
    channel: int
    t: np.ndarray
    hr: np.ndarray
    hr_avg: np.ndarray
    ibi: np.ndarray
    ibi_t: np.ndarray


def _resample_to_rate(values: np.ndarray, t: np.ndarray, target_fs: float) -> tuple[np.ndarray, np.ndarray]:
    if len(values) < 2 or len(t) < 2:
        return np.asarray([]), np.asarray([])
    target_t = np.arange(float(t[0]), float(t[-1]), 1.0 / target_fs)
    if len(target_t) == 0:
        return np.asarray([]), np.asarray([])
    return np.interp(target_t, t, values), target_t


def calc_hr(
    data: np.ndarray,
    t: np.ndarray,
    *,
    fs: float | None = None,
    columns: Iterable[int] | None = None,
) -> list[HRChannel]:
    """Translate the backend-relevant parts of `calcHR.m`.

    The MATLAB function extracts heartbeat peaks per optical-density column,
    turns inter-beat intervals into BPM, resamples to 20 Hz, then applies a
    20-second moving average.
    """

    x = np.asarray(data, dtype=float)
    if x.ndim == 1:
        x = x[:, None]
    time = np.asarray(t, dtype=float).reshape(-1)
    if fs is None:
        if len(time) < 2:
            raise ValueError("fs is required when fewer than 2 time points are available")
        fs = float(1.0 / np.nanmedian(np.diff(time)))

    selected_columns = list(columns) if columns is not None else list(range(x.shape[1]))
    results: list[HRChannel] = []

    for column in selected_columns:
        if column < 0 or column >= x.shape[1]:
            raise IndexError(f"column {column} outside data with {x.shape[1]} columns")

        filtered = bandpass_filter(x[:, column], fs, 1.3, min(2.5, fs / 2 * 0.95)).reshape(-1)
        upsampled, upsampled_t = _resample_to_rate(filtered, time, 100)
        if len(upsampled) < 3:
            results.append(HRChannel(column, np.asarray([]), np.asarray([]), np.asarray([]), np.asarray([]), np.asarray([])))
            continue

        peak_indices, peak_properties = signal.find_peaks(upsampled, width=1)
        peak_widths = peak_properties.get("widths", np.ones_like(peak_indices, dtype=float))
        if len(peak_indices) < 3:
            results.append(HRChannel(column, np.asarray([]), np.asarray([]), np.asarray([]), np.asarray([]), np.asarray([])))
            continue

        width_threshold = np.nanmean(peak_widths) + 1.5 * np.nanstd(peak_widths)
        keep = peak_widths <= width_threshold
        peak_times = upsampled_t[peak_indices[keep]]
        if len(peak_times) < 3:
            results.append(HRChannel(column, np.asarray([]), np.asarray([]), np.asarray([]), np.asarray([]), np.asarray([])))
            continue

        ibi = np.diff(peak_times)
        ibi_t = peak_times[1:]
        ibi_threshold = np.nanmean(ibi) + 2 * np.nanstd(ibi)
        keep_ibi = ibi <= ibi_threshold
        ibi = ibi[keep_ibi]
        ibi_t = ibi_t[keep_ibi]
        if len(ibi) < 2:
            results.append(HRChannel(column, np.asarray([]), np.asarray([]), np.asarray([]), ibi, ibi_t))
            continue

        bpm = 60.0 / ibi
        hr, hr_t = _resample_to_rate(bpm, ibi_t, 20)
        if len(hr) > 3:
            sos = signal.butter(2, 0.3 / (20 / 2), output="sos")
            hr = signal.sosfiltfilt(sos, hr)
        window = max(1, int(20 * 20))
        hr_avg = np.convolve(hr, np.ones(window) / window, mode="same") if len(hr) else hr

        results.append(HRChannel(channel=column, t=hr_t, hr=hr, hr_avg=hr_avg, ibi=ibi, ibi_t=ibi_t))

    return results
