"""Wavelet transform and coherence helpers for fHSF IBC analysis.

The implementation follows the Morlet CWT/WTC path used by the MATLAB
``wavelet-coherence-master`` code: Torrence-Compo FFT wavelets plus the
Grinsted time/scale smoothing operator. PyWavelets is optional in the
environment, but this module does not require it; the FFT implementation is
the compatibility fallback and the default backend.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import warnings
from typing import Iterable

import numpy as np

try:  # pragma: no cover - exercised only when scipy is absent.
    from scipy.signal import convolve2d as _convolve2d
except Exception:  # pragma: no cover
    _convolve2d = None

try:  # PyWavelets is intentionally optional.
    import pywt as _pywt  # type: ignore
except Exception:  # pragma: no cover - depends on the user's environment.
    _pywt = None


PYWT_AVAILABLE = _pywt is not None


@dataclass(frozen=True)
class ContinuousWaveletResult:
    """Continuous wavelet transform output.

    Attributes are shaped like the MATLAB implementation: ``wave`` has
    ``(n_scales, n_times)``.
    """

    wave: np.ndarray
    period: np.ndarray
    scale: np.ndarray
    coi: np.ndarray


@dataclass(frozen=True)
class WaveletCoherenceResult:
    """Wavelet coherence output for two aligned time series."""

    coherence: np.ndarray
    frequency: np.ndarray
    period: np.ndarray
    scale: np.ndarray
    coi: np.ndarray
    time: np.ndarray
    phase: np.ndarray


@dataclass(frozen=True)
class WaveletTransformPlan:
    """Reusable Morlet transform constants for one CWT shape."""

    n_original: int
    n_padded: int
    dt: float
    scale: np.ndarray
    period: np.ndarray
    coi: np.ndarray
    daughters: np.ndarray


@dataclass(frozen=True)
class SmoothWaveletPlan:
    """Reusable time/scale smoothing plan for one WTC shape."""

    n_time: int
    npad: int
    filters: np.ndarray
    scale_kernel: np.ndarray


@dataclass(frozen=True)
class PreparedWaveletSignal:
    """Cached single-series WTC pieces that MATLAB computes before Wxy."""

    formatted: np.ndarray
    dt: float
    dj: float
    transform: ContinuousWaveletResult
    smoothed_power: np.ndarray
    smooth_plan: SmoothWaveletPlan


def available_backends() -> tuple[str, ...]:
    """Return available CWT backend names.

    ``fft`` is always available and is the MATLAB-compatible path used by
    WTC. ``pywt`` is reported only when PyWavelets can be imported.
    """

    if PYWT_AVAILABLE:
        return ("fft", "pywt")
    return ("fft",)


def format_timeseries(data: Iterable[float] | np.ndarray, dt: float | None = None) -> tuple[np.ndarray, float]:
    """Normalize a time series to a two-column ``[time, value]`` array.

    A one-dimensional input is interpreted as values sampled every ``dt``.
    If ``dt`` is omitted, unit sampling is used. A two-dimensional input must
    be either ``(n, 2)`` or ``(2, n)``.
    """

    arr = np.asarray(data, dtype=float)
    if arr.ndim == 1:
        if dt is None:
            dt = 1.0
        if dt <= 0:
            raise ValueError("dt must be positive.")
        time = np.arange(arr.size, dtype=float) * float(dt)
        values = arr.astype(float, copy=True)
    elif arr.ndim == 2:
        if arr.shape[1] == 2:
            time = arr[:, 0].astype(float, copy=True)
            values = arr[:, 1].astype(float, copy=True)
        elif arr.shape[0] == 2:
            time = arr[0, :].astype(float, copy=True)
            values = arr[1, :].astype(float, copy=True)
        else:
            raise ValueError("A 2D time series must have exactly two columns or rows.")
    else:
        raise ValueError("Input time series should be one- or two-dimensional.")

    if time.size < 4:
        raise ValueError("The time series must contain at least four samples.")
    if not np.all(np.isfinite(time)):
        raise ValueError("Time values must be finite.")

    if time[1] - time[0] < 0:
        time = time[::-1]
        values = values[::-1]

    steps = np.diff(time)
    if np.any(steps <= 0):
        raise ValueError("Time step must be greater than zero.")
    inferred_dt = float(steps[0])
    if not np.allclose(steps, inferred_dt, rtol=0.1, atol=max(abs(inferred_dt) * 1e-12, 1e-12)):
        raise ValueError("Time step must be constant.")
    if dt is not None and not math.isclose(float(dt), inferred_dt, rel_tol=0.1, abs_tol=1e-12):
        raise ValueError("Provided dt does not match the time column.")

    values = _interpolate_nans(values)
    return np.column_stack((time, values)), inferred_dt


def wavelet_transform(
    y: Iterable[float] | np.ndarray,
    dt: float | None = None,
    *,
    pad: bool = True,
    dj: float = 1.0 / 12.0,
    s0: float | None = None,
    j1: int | None = None,
    max_scale: float | None = None,
    mother: str = "morlet",
    param: float = 6.0,
    backend: str = "fft",
) -> ContinuousWaveletResult:
    """Compute a one-dimensional continuous wavelet transform.

    Parameters mirror the MATLAB ``wavelet`` helper. Only the Morlet mother
    is supported because the coherence smoothing operator is Morlet-specific.
    ``backend='pywt'`` is accepted for explicit callers; it emits a warning
    and uses the FFT implementation when PyWavelets is unavailable or when
    WTC-compatible normalization is needed.
    """

    formatted, inferred_dt = format_timeseries(y, dt=dt)
    return _wavelet_transform_values(
        formatted[:, 1],
        inferred_dt,
        pad=pad,
        dj=dj,
        s0=s0,
        j1=j1,
        max_scale=max_scale,
        mother=mother,
        param=param,
        backend=backend,
        j1_from_max_uses_round=False,
    )


def smooth_wavelet(wave: np.ndarray, dt: float, period: np.ndarray, dj: float, scale: np.ndarray) -> np.ndarray:
    """Smooth wavelet power/cross-power as in Grinsted's ``smoothwavelet``."""

    del period  # The MATLAB signature includes period; smoothing uses scale.
    wave = np.asarray(wave)
    if wave.ndim != 2:
        raise ValueError("wave must be a 2D array shaped (scale, time).")
    if dt <= 0:
        raise ValueError("dt must be positive.")
    if dj <= 0:
        raise ValueError("dj must be positive.")

    n_scales, n_time = wave.shape
    if n_time == 0:
        return wave.copy()

    npad = 1 if n_time == 1 else int(2 ** math.ceil(math.log2(n_time)))
    k = _angular_frequencies(npad, 1.0)
    k2 = k * k
    snorm = np.asarray(scale, dtype=float) / float(dt)
    twave = np.empty((n_scales, n_time), dtype=np.result_type(wave, np.complex128))

    for idx in range(n_scales):
        filt = np.exp(-0.5 * (snorm[idx] ** 2) * k2)
        smoothed = np.fft.ifft(filt * np.fft.fft(wave[idx, :], npad))
        twave[idx, :] = smoothed[:n_time]

    if np.isrealobj(wave):
        twave = twave.real

    dj0 = 0.6
    dj0_steps = dj0 / (dj * 2.0)
    rounded = max(1, int(math.floor(dj0_steps + 0.5)))
    fraction = dj0_steps % 1.0
    middle_len = max(0, 2 * rounded - 1)
    kernel = np.concatenate(([fraction], np.ones(middle_len), [fraction])).astype(float)
    denom = float(middle_len + 2.0 * fraction)
    if denom <= 0:
        return twave
    kernel /= denom

    if _convolve2d is not None:
        return _convolve2d(twave, kernel[:, None], mode="same", boundary="fill", fillvalue=0)

    return _convolve_scales_same(twave, kernel)


def build_smooth_wavelet_plan(dt: float, dj: float, scale: np.ndarray, n_time: int) -> SmoothWaveletPlan:
    """Build reusable FFT filters for Grinsted's ``smoothwavelet``.

    The arithmetic mirrors ``smooth_wavelet`` and MATLAB ``smoothwavelet.m``.
    It only precomputes constants that do not depend on the actual wavelet
    values, so callers can reuse the plan without changing the formula.
    """

    if dt <= 0:
        raise ValueError("dt must be positive.")
    if dj <= 0:
        raise ValueError("dj must be positive.")
    if n_time < 1:
        raise ValueError("n_time must be positive.")

    scale_arr = np.asarray(scale, dtype=float)
    npad = 1 if n_time == 1 else int(2 ** math.ceil(math.log2(n_time)))
    k = _angular_frequencies(npad, 1.0)
    k2 = k * k
    snorm = scale_arr / float(dt)
    filters = np.exp(-0.5 * (snorm[:, None] ** 2) * k2[None, :])

    dj0 = 0.6
    dj0_steps = dj0 / (dj * 2.0)
    rounded = max(1, int(math.floor(dj0_steps + 0.5)))
    fraction = dj0_steps % 1.0
    middle_len = max(0, 2 * rounded - 1)
    kernel = np.concatenate(([fraction], np.ones(middle_len), [fraction])).astype(float)
    denom = float(middle_len + 2.0 * fraction)
    if denom > 0:
        kernel /= denom

    return SmoothWaveletPlan(n_time=int(n_time), npad=npad, filters=filters, scale_kernel=kernel)


def build_wavelet_transform_plan(
    n_original: int,
    dt: float,
    *,
    pad: bool = True,
    dj: float = 1.0 / 12.0,
    s0: float | None = None,
    j1: int | None = None,
    max_scale: float | None = None,
    mother: str = "morlet",
    param: float = 6.0,
    backend: str = "fft",
    j1_from_max_uses_round: bool = True,
) -> WaveletTransformPlan:
    """Build reusable Morlet daughter wavelets for MATLAB-compatible CWT."""

    if n_original < 4:
        raise ValueError("The time series must contain at least four samples.")
    if dt <= 0:
        raise ValueError("dt must be positive.")
    if dj <= 0:
        raise ValueError("dj must be positive.")
    _validate_fft_wavelet_backend(backend=backend, mother=mother)

    if s0 is None:
        s0 = 2.0 * dt
    if j1 is None:
        if max_scale is None:
            j1_float = math.log2((n_original * dt) / s0) / dj
            j1 = max(0, int(math.floor(j1_float)))
        else:
            j1_float = math.log2(max_scale / s0) / dj
            if j1_from_max_uses_round:
                j1 = max(0, int(math.floor(j1_float + 0.5)))
            else:
                j1 = max(0, int(math.floor(j1_float)))

    n_padded = _wavelet_padded_length(n_original, pad=pad)
    k = _angular_frequencies(n_padded, dt)
    scale = s0 * (2.0 ** (np.arange(j1 + 1, dtype=float) * dj))

    daughters = np.empty((j1 + 1, n_padded), dtype=np.complex128)
    fourier_factor = None
    coi_factor = None
    for idx, scale_value in enumerate(scale):
        daughters[idx, :], fourier_factor, coi_factor = _morlet_wave_base(k, scale_value, param)

    if fourier_factor is None or coi_factor is None:
        raise RuntimeError("No wavelet scales were computed.")
    period = fourier_factor * scale
    coi = _cone_of_influence(n_original, dt, coi_factor)
    return WaveletTransformPlan(
        n_original=int(n_original),
        n_padded=int(n_padded),
        dt=float(dt),
        scale=scale,
        period=period,
        coi=coi,
        daughters=daughters,
    )


def smooth_wavelet_with_plan(wave: np.ndarray, plan: SmoothWaveletPlan) -> np.ndarray:
    """Smooth wavelet power/cross-power using a reusable plan."""

    wave = np.asarray(wave)
    if wave.ndim != 2:
        raise ValueError("wave must be a 2D array shaped (scale, time).")
    if wave.shape[0] != plan.filters.shape[0] or wave.shape[1] != plan.n_time:
        raise ValueError("wave shape does not match the smoothing plan.")
    if plan.n_time == 0:
        return wave.copy()

    wave_fft = np.fft.fft(wave, plan.npad, axis=1)
    twave = np.fft.ifft(plan.filters * wave_fft, axis=1)[:, : plan.n_time]
    if np.isrealobj(wave):
        twave = twave.real

    if plan.scale_kernel.size == 0:
        return twave
    if _convolve2d is not None:
        return _convolve2d(twave, plan.scale_kernel[:, None], mode="same", boundary="fill", fillvalue=0)
    return _convolve_scales_same(twave, plan.scale_kernel)


def smooth_wavelet_batch_with_plan(waves: np.ndarray, plan: SmoothWaveletPlan) -> np.ndarray:
    """Batch ``smooth_wavelet_with_plan`` over the leading pair axis.

    Time smoothing is vectorized with NumPy FFT. Scale smoothing deliberately
    uses the same per-pair 2D convolution as ``smooth_wavelet_with_plan`` so
    the numerical path stays aligned with the MATLAB-compatible reference.
    """

    waves = np.asarray(waves)
    if waves.ndim != 3:
        raise ValueError("waves must be a 3D array shaped (pair, scale, time).")
    if waves.shape[1] != plan.filters.shape[0] or waves.shape[2] != plan.n_time:
        raise ValueError("wave shape does not match the smoothing plan.")
    if plan.n_time == 0:
        return waves.copy()

    wave_fft = np.fft.fft(waves, plan.npad, axis=2)
    twaves = np.fft.ifft(plan.filters[None, :, :] * wave_fft, axis=2)[:, :, : plan.n_time]
    if np.isrealobj(waves):
        twaves = twaves.real

    if plan.scale_kernel.size == 0:
        return twaves

    if _convolve2d is not None:
        pair_count, scale_count, time_count = twaves.shape
        merged = np.transpose(twaves, (1, 0, 2)).reshape(scale_count, pair_count * time_count)
        smoothed = _convolve2d(
            merged,
            plan.scale_kernel[:, None],
            mode="same",
            boundary="fill",
            fillvalue=0,
        )
        return smoothed.reshape(scale_count, pair_count, time_count).transpose(1, 0, 2)

    out = np.empty_like(twaves)
    for pair_idx in range(twaves.shape[0]):
        out[pair_idx] = _convolve_scales_same(twaves[pair_idx], plan.scale_kernel)
    return out


def prepare_wavelet_signal(
    data: Iterable[float] | np.ndarray,
    dt: float | None = None,
    *,
    pad: bool = True,
    dj: float = 1.0 / 12.0,
    s0: float | None = None,
    j1: int | None = None,
    max_scale: float | None = None,
    mother: str = "morlet",
    param: float = 6.0,
    backend: str = "fft",
    smooth_plan: SmoothWaveletPlan | None = None,
    transform_plan: WaveletTransformPlan | None = None,
) -> PreparedWaveletSignal:
    """Prepare the reusable single-series pieces of MATLAB ``wtc``.

    ``wtc.m`` computes ``X``/``Y`` and ``sX``/``sY`` independently before it
    forms ``Wxy``. This helper exposes exactly that reusable part.
    """

    formatted, inferred_dt = format_timeseries(data, dt=dt)
    n_time = formatted.shape[0]
    if s0 is None:
        s0 = 2.0 * inferred_dt
    if j1 is None:
        if max_scale is None:
            max_scale = (n_time * 0.17) * 2.0 * inferred_dt
        j1 = max(0, int(math.floor(math.log2(max_scale / s0) / dj + 0.5)))

    transform = _wavelet_transform_values(
        formatted[:, 1],
        inferred_dt,
        pad=pad,
        dj=dj,
        s0=s0,
        j1=j1,
        max_scale=max_scale,
        mother=mother,
        param=param,
        backend=backend,
        j1_from_max_uses_round=True,
        transform_plan=transform_plan,
    )
    if smooth_plan is None:
        smooth_plan = build_smooth_wavelet_plan(inferred_dt, dj, transform.scale, n_time)
    sinv = 1.0 / transform.scale[:, None]
    smoothed_power = smooth_wavelet_with_plan(sinv * (np.abs(transform.wave) ** 2), smooth_plan)
    return PreparedWaveletSignal(
        formatted=formatted,
        dt=inferred_dt,
        dj=dj,
        transform=transform,
        smoothed_power=smoothed_power,
        smooth_plan=smooth_plan,
    )


def wavelet_coherence_from_prepared(
    x: PreparedWaveletSignal,
    y: PreparedWaveletSignal,
    *,
    freq_range: tuple[float | None, float | None] | None = None,
    clip: bool = True,
    smooth_plan: SmoothWaveletPlan | None = None,
) -> WaveletCoherenceResult:
    """Compute WTC from cached single-series pieces.

    This preserves MATLAB ``wtc.m`` ordering: truncate cached ``X/Y/sX/sY`` to
    the common time interval, then smooth the cross-wavelet ``Wxy``.
    """

    if not math.isclose(x.dt, y.dt, rel_tol=1e-7, abs_tol=1e-12):
        raise ValueError("Timestep must be equal between time series.")
    if not np.allclose(x.transform.scale, y.transform.scale):
        raise ValueError("Prepared wavelet scales must match.")
    if not np.allclose(x.transform.period, y.transform.period):
        raise ValueError("Prepared wavelet periods must match.")

    dt_value = x.dt
    x_time = x.formatted[:, 0]
    y_time = y.formatted[:, 0]
    start = max(float(x_time[0]), float(y_time[0]))
    stop = min(float(x_time[-1]), float(y_time[-1]))
    if stop - start < 3 * dt_value:
        raise ValueError("The two time series must overlap by at least four samples.")

    dte = dt_value * 0.01
    idx_x = np.flatnonzero((x_time >= start - dte) & (x_time <= stop + dte))
    idx_y = np.flatnonzero((y_time >= start - dte) & (y_time <= stop + dte))
    n_common = min(idx_x.size, idx_y.size)
    if n_common < 4:
        raise ValueError("The two time series must overlap by at least four samples.")
    if x.transform.wave.shape[1] != n_common or y.transform.wave.shape[1] != n_common:
        raise ValueError("Prepared WTC cache requires signals prepared for the common interval length.")
    idx_x = idx_x[:n_common]
    idx_y = idx_y[:n_common]
    common_time = start + np.arange(n_common, dtype=float) * dt_value

    x_wave = x.transform.wave[:, idx_x]
    y_wave = y.transform.wave[:, idx_y]
    sx = x.smoothed_power[:, idx_x]
    sy = y.smoothed_power[:, idx_y]
    coi = np.minimum(x.transform.coi[idx_x], y.transform.coi[idx_y])

    wxy = x_wave * np.conj(y_wave)
    if smooth_plan is None:
        smooth_plan = x.smooth_plan
    sinv = 1.0 / x.transform.scale[:, None]
    swxy = smooth_wavelet_with_plan(sinv * wxy, smooth_plan)

    denom = sx * sy
    with np.errstate(divide="ignore", invalid="ignore"):
        coherence = np.abs(swxy) ** 2 / denom
    coherence = np.real(coherence)
    coherence[~np.isfinite(coherence)] = np.nan
    coherence[np.real(denom) <= 0] = np.nan
    if clip:
        coherence = np.clip(coherence, 0.0, 1.0)

    frequency = 1.0 / x.transform.period
    period = x.transform.period
    scale = x.transform.scale
    phase = np.angle(wxy)

    if freq_range is not None:
        mask = _frequency_mask(frequency, freq_range)
        coherence = coherence[mask, :]
        frequency = frequency[mask]
        period = period[mask]
        scale = scale[mask]
        phase = phase[mask, :]

    return WaveletCoherenceResult(
        coherence=coherence,
        frequency=frequency,
        period=period,
        scale=scale,
        coi=coi,
        time=common_time,
        phase=phase,
    )


def wavelet_coherence(
    x: Iterable[float] | np.ndarray,
    y: Iterable[float] | np.ndarray,
    dt: float | None = None,
    *,
    pad: bool = True,
    dj: float = 1.0 / 12.0,
    s0: float | None = None,
    j1: int | None = None,
    max_scale: float | None = None,
    mother: str = "morlet",
    param: float = 6.0,
    freq_range: tuple[float | None, float | None] | None = None,
    clip: bool = True,
    backend: str = "fft",
) -> WaveletCoherenceResult:
    """Compute squared wavelet coherence for two time series.

    This is the computational part of MATLAB ``wtc``. Significance testing
    and plotting are intentionally omitted. ``freq_range`` filters rows in
    the returned arrays while preserving the MATLAB scale order.
    """

    x_formatted, dt_x = format_timeseries(x, dt=dt)
    y_formatted, dt_y = format_timeseries(y, dt=dt)
    if not math.isclose(dt_x, dt_y, rel_tol=1e-7, abs_tol=1e-12):
        raise ValueError("Timestep must be equal between time series.")
    dt_value = dt_x

    x_time = x_formatted[:, 0]
    y_time = y_formatted[:, 0]
    start = max(float(x_time[0]), float(y_time[0]))
    stop = min(float(x_time[-1]), float(y_time[-1]))
    if stop - start < 3 * dt_value:
        raise ValueError("The two time series must overlap by at least four samples.")

    dte = dt_value * 0.01
    idx_x = np.flatnonzero((x_time >= start - dte) & (x_time <= stop + dte))
    idx_y = np.flatnonzero((y_time >= start - dte) & (y_time <= stop + dte))
    n_common = min(idx_x.size, idx_y.size)
    if n_common < 4:
        raise ValueError("The two time series must overlap by at least four samples.")
    idx_x = idx_x[:n_common]
    idx_y = idx_y[:n_common]
    common_time = start + np.arange(n_common, dtype=float) * dt_value

    if s0 is None:
        s0 = 2.0 * dt_value
    if j1 is None:
        if max_scale is None:
            max_scale = (n_common * 0.17) * 2.0 * dt_value
        j1 = max(0, int(math.floor(math.log2(max_scale / s0) / dj + 0.5)))

    wx = _wavelet_transform_values(
        x_formatted[:, 1],
        dt_value,
        pad=pad,
        dj=dj,
        s0=s0,
        j1=j1,
        max_scale=max_scale,
        mother=mother,
        param=param,
        backend=backend,
        j1_from_max_uses_round=True,
    )
    wy = _wavelet_transform_values(
        y_formatted[:, 1],
        dt_value,
        pad=pad,
        dj=dj,
        s0=s0,
        j1=j1,
        max_scale=max_scale,
        mother=mother,
        param=param,
        backend=backend,
        j1_from_max_uses_round=True,
    )

    sinv_full = 1.0 / wx.scale[:, None]
    sx = smooth_wavelet(sinv_full * (np.abs(wx.wave) ** 2), dt_value, wx.period, dj, wx.scale)
    sy = smooth_wavelet(sinv_full * (np.abs(wy.wave) ** 2), dt_value, wy.period, dj, wy.scale)

    x_wave = wx.wave[:, idx_x]
    y_wave = wy.wave[:, idx_y]
    sx = sx[:, idx_x]
    sy = sy[:, idx_y]
    coi = np.minimum(wx.coi[idx_x], wy.coi[idx_y])

    wxy = x_wave * np.conj(y_wave)
    sinv_common = 1.0 / wx.scale[:, None]
    swxy = smooth_wavelet(sinv_common * wxy, dt_value, wx.period, dj, wx.scale)

    denom = sx * sy
    with np.errstate(divide="ignore", invalid="ignore"):
        coherence = np.abs(swxy) ** 2 / denom
    coherence = np.real(coherence)
    coherence[~np.isfinite(coherence)] = np.nan
    coherence[np.real(denom) <= 0] = np.nan
    if clip:
        coherence = np.clip(coherence, 0.0, 1.0)

    frequency = 1.0 / wx.period
    period = wx.period
    scale = wx.scale
    phase = np.angle(wxy)

    if freq_range is not None:
        mask = _frequency_mask(frequency, freq_range)
        coherence = coherence[mask, :]
        frequency = frequency[mask]
        period = period[mask]
        scale = scale[mask]
        phase = phase[mask, :]

    return WaveletCoherenceResult(
        coherence=coherence,
        frequency=frequency,
        period=period,
        scale=scale,
        coi=coi,
        time=common_time,
        phase=phase,
    )


def wtc(
    x: Iterable[float] | np.ndarray,
    y: Iterable[float] | np.ndarray,
    dt: float | None = None,
    **kwargs: object,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """MATLAB-style convenience wrapper returning ``Rsq, period, scale, coi``."""

    result = wavelet_coherence(x, y, dt=dt, **kwargs)
    return result.coherence, result.period, result.scale, result.coi


def _wavelet_transform_values(
    values: np.ndarray,
    dt: float,
    *,
    pad: bool,
    dj: float,
    s0: float | None,
    j1: int | None,
    max_scale: float | None,
    mother: str,
    param: float,
    backend: str,
    j1_from_max_uses_round: bool,
    transform_plan: WaveletTransformPlan | None = None,
) -> ContinuousWaveletResult:
    values = np.asarray(values, dtype=float)
    if values.ndim != 1:
        raise ValueError("values must be one-dimensional.")
    if values.size < 4:
        raise ValueError("The time series must contain at least four samples.")
    if dt <= 0:
        raise ValueError("dt must be positive.")
    if dj <= 0:
        raise ValueError("dj must be positive.")

    _validate_fft_wavelet_backend(backend=backend, mother=mother)

    n_original = values.size
    if s0 is None:
        s0 = 2.0 * dt
    if j1 is None:
        if max_scale is None:
            j1_float = math.log2((n_original * dt) / s0) / dj
            j1 = max(0, int(math.floor(j1_float)))
        else:
            j1_float = math.log2(max_scale / s0) / dj
            if j1_from_max_uses_round:
                j1 = max(0, int(math.floor(j1_float + 0.5)))
            else:
                j1 = max(0, int(math.floor(j1_float)))

    if transform_plan is None:
        transform_plan = build_wavelet_transform_plan(
            n_original,
            dt,
            pad=pad,
            dj=dj,
            s0=s0,
            j1=j1,
            max_scale=max_scale,
            mother=mother,
            param=param,
            backend=backend,
            j1_from_max_uses_round=j1_from_max_uses_round,
        )
    elif transform_plan.n_original != n_original or not math.isclose(transform_plan.dt, dt):
        raise ValueError("transform_plan does not match the requested time series.")
    else:
        expected_scale = s0 * (2.0 ** (np.arange(j1 + 1, dtype=float) * dj))
        if transform_plan.scale.shape != expected_scale.shape or not np.allclose(
            transform_plan.scale,
            expected_scale,
            rtol=1e-12,
            atol=0.0,
        ):
            raise ValueError("transform_plan scale does not match the requested WTC parameters.")

    demeaned = values - np.mean(values)
    if transform_plan.n_padded > n_original:
        demeaned = np.pad(demeaned, (0, transform_plan.n_padded - n_original), mode="constant")

    fft_values = np.fft.fft(demeaned)
    wave = np.empty(transform_plan.daughters.shape, dtype=np.complex128)
    for idx, daughter in enumerate(transform_plan.daughters):
        wave[idx, :] = np.fft.ifft(fft_values * daughter)

    return ContinuousWaveletResult(
        wave=wave[:, :n_original],
        period=transform_plan.period,
        scale=transform_plan.scale,
        coi=transform_plan.coi,
    )


def _interpolate_nans(values: np.ndarray) -> np.ndarray:
    values = values.astype(float, copy=True)
    finite = np.isfinite(values)
    if finite.all():
        return values
    if finite.sum() == 0:
        raise ValueError("Time series contains no finite values.")
    if finite.sum() == 1:
        values[~finite] = values[finite][0]
        return values

    idx = np.arange(values.size, dtype=float)
    values[~finite] = np.interp(idx[~finite], idx[finite], values[finite])
    return values


def _validate_fft_wavelet_backend(*, backend: str, mother: str) -> None:
    backend_key = backend.lower()
    if backend_key == "pywt":
        message = (
            "PyWavelets backend requested, but fHSF WTC uses the MATLAB-compatible "
            "FFT Morlet implementation"
        )
        if _pywt is None:
            message += "; PyWavelets is unavailable, so the FFT fallback is used."
        else:
            message += "."
        warnings.warn(message, RuntimeWarning, stacklevel=3)
        backend_key = "fft"
    if backend_key not in {"fft", "matlab", "torrence"}:
        raise ValueError("Only the MATLAB-compatible FFT Morlet backend is supported.")
    if mother.lower() != "morlet":
        raise ValueError("Only the Morlet mother wavelet is supported.")


def _wavelet_padded_length(n_original: int, *, pad: bool) -> int:
    if not pad:
        return int(n_original)
    base2 = int(math.floor(math.log2(n_original) + 0.4999))
    return int(2 ** (base2 + 1))


def _angular_frequencies(n: int, dt: float) -> np.ndarray:
    positive_count = n // 2
    negative_count = (n - 1) // 2
    coefficient = (2.0 * math.pi) / (n * dt)
    positive = np.arange(1, positive_count + 1, dtype=float) * coefficient
    negative = -np.arange(negative_count, 0, -1, dtype=float) * coefficient
    return np.concatenate(([0.0], positive, negative))


def _morlet_wave_base(k: np.ndarray, scale: float, param: float) -> tuple[np.ndarray, float, float]:
    k0 = 6.0 if param == -1 else float(param)
    positive = k > 0.0
    expnt = -((scale * k - k0) ** 2) / 2.0
    norm = math.sqrt(scale * k[1]) * (math.pi ** -0.25) * math.sqrt(k.size)
    daughter = norm * np.exp(expnt) * positive
    fourier_factor = (4.0 * math.pi) / (k0 + math.sqrt(2.0 + k0 * k0))
    coi = fourier_factor / math.sqrt(2.0)
    return daughter, fourier_factor, coi


def _cone_of_influence(n: int, dt: float, coi_factor: float) -> np.ndarray:
    left_len = (n - 1) // 2
    right_len = n - 2 - left_len
    ramp = np.concatenate(
        (
            [1e-5],
            np.arange(1, left_len + 1, dtype=float),
            np.arange(right_len, 0, -1, dtype=float),
            [1e-5],
        )
    )
    return coi_factor * dt * ramp


def _frequency_mask(frequency: np.ndarray, freq_range: tuple[float | None, float | None]) -> np.ndarray:
    min_freq, max_freq = freq_range
    mask = np.ones(frequency.shape, dtype=bool)
    if min_freq is not None:
        mask &= frequency > float(min_freq)
    if max_freq is not None:
        mask &= frequency <= float(max_freq)
    return mask


def _convolve_scales_same(values: np.ndarray, kernel: np.ndarray) -> np.ndarray:
    out = np.empty_like(values)
    n_scales = values.shape[0]
    start = (kernel.size - 1) // 2
    stop = start + n_scales
    for time_idx in range(values.shape[1]):
        full = np.convolve(values[:, time_idx], kernel, mode="full")
        out[:, time_idx] = full[start:stop]
    return out
