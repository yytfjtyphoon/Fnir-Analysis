from __future__ import annotations

import numpy as np
from scipy import signal

from .models import HomerData, NirsData, SD


# Approximate HbO/HbR extinction coefficients at common fNIRS wavelengths.
# Values are sufficient for relative coherence analysis; sites that need exact
# Homer parity should replace this table with the instrument/toolbox constants.
_EXTINCTION = {
    690: (0.956, 2.518),
    730: (0.683, 2.047),
    760: (0.586, 1.489),
    780: (0.697, 1.068),
    800: (0.816, 0.761),
    830: (0.974, 0.693),
    850: (1.058, 0.691),
}


def _as_2d(data: np.ndarray) -> np.ndarray:
    value = np.asarray(data, dtype=float)
    if value.ndim == 1:
        value = value[:, None]
    return value


def _moving_average(data: np.ndarray, window: int = 5) -> np.ndarray:
    if window <= 1:
        return data
    kernel = np.ones(window, dtype=float) / window
    return signal.convolve(data, kernel[:, None], mode="same")


def bandpass_filter(
    data: np.ndarray,
    fs: float,
    low: float | None,
    high: float | None,
    *,
    order: int = 3,
) -> np.ndarray:
    """Filter along the time axis using a Butterworth filter."""

    x = _as_2d(data)
    nyquist = fs / 2.0
    if low is None and high is None:
        return x.copy()
    if low is not None and low <= 0:
        low = None
    if high is not None and high >= nyquist:
        high = None

    if low is not None and high is not None:
        wn: float | list[float] = [low / nyquist, high / nyquist]
        btype = "bandpass"
    elif low is not None:
        wn = low / nyquist
        btype = "highpass"
    elif high is not None:
        wn = high / nyquist
        btype = "lowpass"
    else:
        return x.copy()

    sos = signal.butter(order, wn, btype=btype, output="sos")
    if x.shape[0] <= 3 * (2 * order + 1):
        return signal.sosfilt(sos, x, axis=0)
    return signal.sosfiltfilt(sos, x, axis=0)


def de_step(pre_step: np.ndarray, fs: float, *, filter_low: float = 0.01, filter_high: float = 3.0) -> np.ndarray:
    """Python equivalent of `f_de_step.m`.

    It suppresses large derivative jumps, reconstructs the signal by cumulative
    summation, filters it, restores the channel medians, and enforces positivity.
    """

    x = _as_2d(pre_step)
    smoothed = _moving_average(x, window=5)
    derivative = np.diff(smoothed, axis=0, prepend=smoothed[[0], :])
    threshold = np.nanmean(np.abs(derivative), axis=0) + 2 * np.nanstd(derivative, axis=0)
    cleaned = derivative.copy()
    cleaned[np.abs(cleaned) > threshold] = 0
    step_re = np.cumsum(cleaned, axis=0)
    step_re = step_re - np.nanmean(step_re, axis=0, keepdims=True)
    step_re = bandpass_filter(step_re, fs, filter_low, filter_high)
    step_re = step_re + np.nanmedian(x, axis=0, keepdims=True)

    min_values = np.nanmin(step_re, axis=0)
    for idx, min_value in enumerate(min_values):
        if min_value < 0:
            step_re[:, idx] = step_re[:, idx] - 1.5 * min_value
    return step_re


def intensity_to_od(intensity: np.ndarray) -> np.ndarray:
    """Approximate Homer `hmrIntensity2OD` conversion."""

    x = np.asarray(intensity, dtype=float)
    positive_floor = np.nanmedian(x[x > 0]) * 1e-6 if np.any(x > 0) else 1e-6
    x = np.clip(x, positive_floor, None)
    baseline = np.nanmean(x, axis=0, keepdims=True)
    baseline = np.clip(baseline, positive_floor, None)
    return -np.log(x / baseline)


def estimate_dpf_age(lambda_nm: np.ndarray, age: float) -> np.ndarray:
    """Translate `esti_DPF_age.m`."""

    lam = np.asarray(lambda_nm, dtype=float).reshape(-1)
    alpha = 223.3
    beta = 0.05624
    gamma = 0.8493
    theta = -5.723e-7
    epsilon = 0.001245
    cosi = -0.9025
    return alpha + beta * age**gamma + theta * lam**3 + epsilon * lam**2 + cosi * lam


def _extinction_for_wavelength(lambda_nm: float) -> tuple[float, float]:
    nearest = min(_EXTINCTION, key=lambda key: abs(key - lambda_nm))
    return _EXTINCTION[nearest]


def od_to_concentration(od: np.ndarray, sd: SD, dpf: np.ndarray) -> np.ndarray:
    """Convert optical density to HbO/HbR/HbT concentration changes.

    Output shape is `time x 3 x channels`, matching the MATLAB code's
    `Homer.conc(:, mrs, channel)` access pattern.
    """

    optical_density = _as_2d(od)
    channel_count = sd.channel_count
    wavelengths = np.asarray(sd.lambda_nm, dtype=float).reshape(-1)
    dpf = np.asarray(dpf, dtype=float).reshape(-1)
    if len(wavelengths) < 2:
        raise ValueError("At least two wavelengths are required to estimate HbO/HbR")

    conc = np.full((optical_density.shape[0], 3, channel_count), np.nan, dtype=float)
    extinction = np.asarray([_extinction_for_wavelength(wl) for wl in wavelengths[:2]], dtype=float)

    for channel_idx in range(channel_count):
        measurement_indices = []
        base_row = sd.meas_list[channel_idx]
        source = base_row[0]
        detector = base_row[1]
        wavelength_column = sd.wavelength_column
        for wl_idx in range(1, 3):
            matches = np.flatnonzero(
                (sd.meas_list[:, 0] == source)
                & (sd.meas_list[:, 1] == detector)
                & (sd.meas_list[:, wavelength_column] == wl_idx)
            )
            if len(matches) == 0:
                measurement_indices = []
                break
            measurement_indices.append(int(matches[0]))
        if len(measurement_indices) != 2:
            continue

        distance = sd.channel_distance(channel_idx)
        design = extinction * dpf[:2, None] * distance
        pseudo_inverse = np.linalg.pinv(design)
        y = optical_density[:, measurement_indices].T
        hb = pseudo_inverse @ y
        conc[:, 0, channel_idx] = hb[0]
        conc[:, 1, channel_idx] = hb[1]
        conc[:, 2, channel_idx] = hb[0] + hb[1]

    return conc


def preprocess_nirs(
    nirs: NirsData,
    *,
    age: float,
    heart_low: float = 0.7,
    heart_high: float = 2.5,
) -> HomerData:
    """Run the backend-ready subset of `fnirs_hyper_IBC.m`."""

    fs = nirs.fs
    step_re = de_step(nirs.d, fs)
    heart = bandpass_filter(step_re, fs, heart_low, heart_high)
    od = intensity_to_od(step_re)
    dpf = estimate_dpf_age(nirs.sd.lambda_nm, age)
    conc = od_to_concentration(od, nirs.sd, dpf)
    return HomerData(
        path=nirs.path,
        d=nirs.d,
        s=nirs.s,
        t=nirs.t,
        sd=nirs.sd,
        aux=nirs.aux,
        step_re=step_re,
        heart=heart,
        od=od,
        conc=conc,
    )


def segment_by_triggers(
    homer: HomerData,
    triggers: list[int] | np.ndarray,
    *,
    marker_column: int = 0,
) -> list[HomerData | None]:
    """Split a Homer record into condition segments using trigger values."""

    if homer.conc is None:
        raise ValueError("segment_by_triggers requires HomerData.conc")
    markers = _as_2d(homer.s)
    if marker_column >= markers.shape[1]:
        raise IndexError(f"marker_column {marker_column} is outside marker matrix")

    segments: list[HomerData | None] = []
    for trigger in triggers:
        indices = np.flatnonzero(markers[:, marker_column] == trigger)
        if len(indices) <= 1:
            segments.append(None)
            continue
        start = int(indices.min())
        end = int(indices.max()) + 1
        t = homer.t[start:end] - homer.t[start]
        segments.append(
            HomerData(
                path=homer.path,
                d=homer.d[start:end],
                s=homer.s[start:end],
                t=t,
                sd=homer.sd,
                aux=None if homer.aux is None else homer.aux[start:end],
                step_re=None if homer.step_re is None else homer.step_re[start:end],
                heart=None if homer.heart is None else homer.heart[start:end],
                od=None if homer.od is None else homer.od[start:end],
                conc=homer.conc[start:end],
            )
        )
    return segments
