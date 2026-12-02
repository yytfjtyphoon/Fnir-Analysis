"""Memory-bounded IBC execution, using the unchanged fHSF numerical kernels.

The only scale pruning is AFTER the original full CWT/power preparation.
Cross-power smoothing keeps a complete convolution halo around the requested
frequency rows. Every retained output row therefore has the same neighbours,
FFT length, filter, convolution and mean as the reference implementation.
"""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import os
import sys
import time
import warnings

import numpy as np
from scipy.ndimage import convolve1d

from execution import available_memory_mb
from fhsf.ibc import IBCChannelResult
from fhsf.stats import frequency_mask, trim_samples_from_seconds
from fhsf.wavelet import (SmoothWaveletPlan, build_smooth_wavelet_plan,
                         build_wavelet_transform_plan, prepare_wavelet_signal,
                         smooth_wavelet_with_plan)

ENGINE_VERSION = 'compact-exact-v3'


@dataclass(frozen=True)
class CompactSignal:
    wave: np.ndarray
    power: np.ndarray

    @property
    def nbytes(self):
        return self.wave.nbytes + self.power.nbytes


class SignalCache:
    """Only the submitting thread prepares signals; workers only read them."""
    def __init__(self, capacity):
        self.capacity = capacity
        self.size = 0
        self.items = OrderedDict()

    def get(self, key, prepare):
        if key in self.items:
            self.items.move_to_end(key)
            return self.items[key]
        item = prepare()
        if item is None:
            return None
        while self.items and self.size + item.nbytes > self.capacity:
            _, old = self.items.popitem(last=False)
            self.size -= old.nbytes
        if item.nbytes <= self.capacity:
            self.items[key] = item
            self.size += item.nbytes
        return item

    def clear(self):
        self.items.clear()
        self.size = 0


def _plans(n_time, dt, freq_range):
    transform = build_wavelet_transform_plan(n_time, dt, max_scale=n_time * .17 * 2 * dt)
    smooth = build_smooth_wavelet_plan(dt, 1 / 12, transform.scale, n_time)
    mask = frequency_mask(1 / transform.period, freq_range)
    indices = np.flatnonzero(mask)
    if not indices.size:
        raise ValueError('No wavelet frequencies lie in the selected frequency range.')
    # Source kernel has odd length. Keep BOTH sides so scale smoothing is exact.
    halo = smooth.scale_kernel.size // 2
    lo, hi = max(0, int(indices[0]) - halo), min(len(mask), int(indices[-1]) + halo + 1)
    cropped = SmoothWaveletPlan(n_time, smooth.npad, smooth.filters[lo:hi].copy(), smooth.scale_kernel)
    return transform, smooth, cropped, indices, slice(lo, hi), indices - lo


def _prepare(signal, dt, transform, smooth, indices, scale_slice):
    if not np.isfinite(signal[0]):
        return None
    prepared = prepare_wavelet_signal(signal, dt=dt, transform_plan=transform, smooth_plan=smooth)
    # Force ownership: source CWT is a view retaining the full padded FFT array.
    return CompactSignal(np.array(prepared.transform.wave[scale_slice], copy=True, order='C'),
                         np.array(prepared.smoothed_power[indices], copy=True, order='C'))


def _smooth_exact(wave, plan):
    """The source's separable scale kernel, with its exact accumulation order.

    scipy.signal.convolve2d holds the GIL for this operation. ndimage's 1D
    convolution releases it, but its symmetric-kernel shortcut changes the
    floating point summation order. A leading zero makes an even kernel (no
    shortcut); reversing the scale axis restores convolve2d's summation order.
    origin=0 keeps the same centre. The zero changes no finite contribution.
    Fall back for nonfinite values, where zero*inf/NaN is not neutral.
    macOS SciPy builds can accumulate the 1D/2D complex kernels differently
    at the last bit; use the original smoother there to preserve exact output.
    """
    kernel = plan.scale_kernel
    if (sys.platform == 'darwin' or len(kernel) % 2 != 1 or not np.array_equal(kernel, kernel[::-1])
            or not np.isfinite(wave).all()):
        return smooth_wavelet_with_plan(wave, plan)
    transformed = np.fft.fft(wave, plan.npad, axis=1)
    time_smoothed = np.fft.ifft(plan.filters * transformed, axis=1)[:, :plan.n_time]
    if not np.isfinite(time_smoothed).all():
        return smooth_wavelet_with_plan(wave, plan)
    return convolve1d(time_smoothed[::-1], np.r_[0., kernel], axis=0,
                      mode='constant', cval=0, origin=0)[::-1]


def _pair(left, right, smooth, scale, selected, frequency, trim, subject_pair, channel_pair):
    cross = left.wave * np.conj(right.wave)
    cross *= (1 / scale)[:, None]
    smoothed = _smooth_exact(cross, smooth)[selected]
    denom = left.power * right.power
    with np.errstate(divide='ignore', invalid='ignore'):
        coherence = np.abs(smoothed) ** 2 / denom
    coherence[~np.isfinite(coherence)] = np.nan
    coherence[denom <= 0] = np.nan
    np.clip(coherence, 0, 1, out=coherence)
    if trim:
        coherence = coherence[:, trim:-trim]
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', RuntimeWarning)
        mean = np.nanmean(coherence, axis=1)
    return IBCChannelResult(tuple(subject_pair), 1, tuple(channel_pair), frequency, mean, 'IBC')


def compute_compact_ibc(cells, *, channels, subject_pairs, mrs, dt, freq_range,
                        trim_seconds=0, progress=lambda _: None, workers=None,
                        cache_mb=None):
    """One condition per input, exactly as the local hyperscanning pipeline.

    Jobs are queued in small bounded windows. Cache eviction cannot invalidate
    arrays still owned by a running job; those buffers are included in worker
    headroom. No downsampling, shorter recordings or reduced channel set.
    """
    available = available_memory_mb()
    budget = min(8192, max(64, int(available * .25))) if cache_mb is None else cache_mb
    cache = SignalCache(int(budget * 1024**2))
    lengths = {min(len(cells[a-1, 0]['conc']), len(cells[b-1, 0]['conc'])) for a, b in subject_pairs}
    max_workers = min(6, max(1, (os.cpu_count() or 2) // 2)) if workers is None else workers
    result = []
    total = len(subject_pairs) * len(channels)**2
    complete = 0
    started = time.perf_counter()
    last_update = started
    settings = {'engine': ENGINE_VERSION, 'cacheMB': budget, 'workers': 0,
                'inputLengthBuckets': len(lengths), 'peakCachedMB': 0}
    # Different pair lengths need different CWT plans, just like the source.
    # Process one length at a time so stale plans cannot inflate the cache.
    for n_time in sorted(lengths, reverse=True):
        transform, smooth, cropped, indices, scale_slice, selected = _plans(n_time, dt, freq_range)
        frequency = (1 / transform.period)[indices]
        scale = transform.scale[scale_slice]
        trim = trim_samples_from_seconds(trim_seconds, dt)
        per_worker = (len(scale) * cropped.npad * 16 * 4 + len(indices) * n_time * 8 * 6) / 1024**2
        # Reserve extra room for original full-signal preparation and the host.
        room = max(0, available * .65 - budget - 1024)
        count = max(1, min(max_workers, int(room / max(1, per_worker))))
        settings['workers'] = max(settings['workers'], count)
        progress(f"Compact cache: {budget} MB; workers: {count}; scales: {len(scale)}/{len(transform.scale)} (includes exact smoothing halo)")
        with ThreadPoolExecutor(max_workers=count) as pool:
            pending = []
            def collect():
                nonlocal complete, last_update
                if not pending:
                    return
                result.extend(future.result() for future in pending)
                complete += len(pending)
                pending.clear()
                now = time.perf_counter()
                if now - last_update >= 5 or complete == total:
                    progress(f"IBC {complete}/{total} ({100*complete/total:.1f}%) | elapsed {now-started:.0f}s | cache {cache.size/1024**2:.0f} MB")
                    last_update = now
            for a, b in subject_pairs:
                if min(len(cells[a-1, 0]['conc']), len(cells[b-1, 0]['conc'])) != n_time:
                    continue
                for ch1 in channels:
                    left = cache.get((a, ch1), lambda: _prepare(cells[a-1, 0]['conc'][:n_time, mrs-1, ch1-1], dt, transform, smooth, indices, scale_slice))
                    for ch2 in channels:
                        right = cache.get((b, ch2), lambda: _prepare(cells[b-1, 0]['conc'][:n_time, mrs-1, ch2-1], dt, transform, smooth, indices, scale_slice))
                        if left is None or right is None:
                            complete += 1
                            continue
                        pending.append(pool.submit(_pair, left, right, cropped, scale, selected,
                                                   frequency, trim, (a,b), (ch1,ch2)))
                        settings['peakCachedMB'] = max(settings['peakCachedMB'], round(cache.size/1024**2, 2))
                        if len(pending) >= count:
                            collect()
                collect()
        cache.clear()
        # Avoid keeping the final signals alive when starting a new length.
        left = right = None
    pair_order = {tuple(pair): i for i, pair in enumerate(subject_pairs)}
    channel_order = {ch: i for i, ch in enumerate(channels)}
    result.sort(key=lambda r: (pair_order[r.subject_pair], channel_order[r.channel_pair[0]], channel_order[r.channel_pair[1]]))
    return result, settings
