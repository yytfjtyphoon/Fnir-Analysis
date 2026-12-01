"""Inter-brain coherence (IBC) calculations for fHSF data.

The main API returns long-form channel-pair records:
subject pair, condition, channel pair, frequency vector, and mean coherence.
It accepts MATLAB-like dictionaries/objects with ``conc``, ``t``, and
``SD.MeasList`` fields, while keeping indexing explicit through ``index_base``.
"""

from __future__ import annotations

import concurrent.futures
import math
import os
import re
import threading
import warnings
from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Sequence

import numpy as np

from .stats import DEFAULT_FREQ_RANGE, frequency_mask, nanmean_over_time, safe_pearsonr, trim_samples_from_seconds
from .wavelet import (
    PreparedWaveletSignal,
    SmoothWaveletPlan,
    WaveletTransformPlan,
    build_smooth_wavelet_plan,
    build_wavelet_transform_plan,
    prepare_wavelet_signal,
    smooth_wavelet_batch_with_plan,
    wavelet_coherence,
    wavelet_coherence_from_prepared,
)

_FRONTEND_SIGNAL_RE = re.compile(r"^(?:input|signal|subj|subject)[_\-\s]*(\d+)$", re.IGNORECASE)
_TRUE_ENV_VALUES = {"1", "true", "yes", "on", "enabled"}
_DEFAULT_WTC_CACHE_LIMIT_MB = 8192.0
_DEFAULT_WTC_PAIR_CHUNK_SIZE = 8


@dataclass(frozen=True)
class IBCChannelResult:
    """Mean WTC coherence for one subject/condition/channel pair."""

    subject_pair: tuple[int, int]
    condition: int
    channel_pair: tuple[int, int]
    frequency: np.ndarray
    coherence: np.ndarray
    measure: str = "IBC"

    def as_dict(self) -> dict[str, Any]:
        """Return a plain dictionary suitable for JSON/DataFrame conversion."""

        return {
            "subject_pair": self.subject_pair,
            "condition": self.condition,
            "channel_pair": self.channel_pair,
            "frequency": self.frequency,
            "coherence": self.coherence,
            "measure": self.measure,
        }


def compute_channel_pair_coherence(
    signal1: Iterable[float] | np.ndarray,
    signal2: Iterable[float] | np.ndarray,
    *,
    fs: float | None = None,
    dt: float | None = None,
    freq_range: tuple[float | None, float | None] = DEFAULT_FREQ_RANGE,
    trim_seconds: float = 0.0,
    **wtc_kwargs: Any,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute mean wavelet coherence for two signals.

    Returns ``(frequency, coherence)``, with coherence averaged over time.
    ``trim_seconds`` removes that duration symmetrically from the beginning
    and end before averaging, matching the 30-second trim in ``Identify_FOI_IBI``.
    """

    dt_value = _resolve_dt(fs=fs, dt=dt)
    result = wavelet_coherence(signal1, signal2, dt=dt_value, freq_range=freq_range, **wtc_kwargs)
    effective_dt = _result_dt(result.time, fallback=dt_value)
    trim_samples = trim_samples_from_seconds(trim_seconds, effective_dt)
    coherence = nanmean_over_time(result.coherence, trim_samples=trim_samples)
    return result.frequency, coherence


def compute_ibc_channel_level(
    group: Sequence[Sequence[Any]] | np.ndarray,
    channels: Sequence[int] | None = None,
    subject_pairs: Sequence[Any] | None = None,
    mrs: int = 0,
    *,
    fs: float | None = None,
    dt: float | None = None,
    index_base: int = 0,
    freq_range: tuple[float | None, float | None] = DEFAULT_FREQ_RANGE,
    trim_seconds: float = 0.0,
    include_invalid: bool = False,
    use_cache: bool | None = None,
    cache_memory_limit_mb: float | None = None,
    pair_chunk_size: int | None = None,
    parallel_workers: int | None = None,
    **wtc_kwargs: Any,
) -> list[IBCChannelResult]:
    """Compute channel-level IBC for selected dyads, conditions, and channel pairs.

    Parameters
    ----------
    group:
        Two-dimensional subject-by-condition container. Each cell should
        expose ``conc`` shaped ``(time, chromophore, channel)`` and optionally
        ``t`` and ``SD.MeasList``.
    channels:
        Channel indices to analyze. ``None`` means all channels inferred from
        the first non-empty ``conc``.
    subject_pairs:
        Subject/signal pairs to analyze. ``None`` means all pairwise dyads,
        matching the MATLAB default. Items may be ``(0, 2)``/``(1, 3)`` style
        pairs according to ``index_base``, or frontend-style mappings such as
        ``{"source": "Input_1", "target": "Input_3"}``.
    mrs:
        Chromophore index. Use ``index_base=1`` when passing MATLAB values
        such as ``mrs=1`` for HbO.
    index_base:
        Index base for ``channels`` and ``mrs`` inputs and for labels in the
        returned records. Use ``0`` for Python and ``1`` for MATLAB-style calls.
    """

    cells = _normalise_group(group)
    dt_value = _infer_dt(cells, fs=fs, dt=dt)
    chrom_index = int(mrs) - int(index_base)
    if chrom_index < 0:
        raise ValueError("mrs is below index_base.")

    if channels is None:
        channel_count = _infer_channel_count_from_group(cells)
        channel_labels = np.arange(channel_count, dtype=int) + int(index_base)
        channel_indices = np.arange(channel_count, dtype=int)
    else:
        channel_labels, channel_indices = _normalise_indices(channels, index_base=index_base)

    results: list[IBCChannelResult] = []
    n_subjects, n_conditions = cells.shape
    normalised_pairs = _normalise_subject_pairs(subject_pairs, n_subjects=n_subjects, index_base=index_base)

    if use_cache is None:
        use_cache = os.getenv("FHSF_DISABLE_WTC_CACHE", "").strip().lower() not in _TRUE_ENV_VALUES
    if cache_memory_limit_mb is None:
        cache_memory_limit_mb = _float_env("FHSF_WTC_CACHE_LIMIT_MB", _DEFAULT_WTC_CACHE_LIMIT_MB)
    if pair_chunk_size is None:
        pair_chunk_size = _int_env("FHSF_WTC_PAIR_CHUNK_SIZE", _DEFAULT_WTC_PAIR_CHUNK_SIZE)
    pair_chunk_size = max(1, int(pair_chunk_size))
    if use_cache:
        pair_chunk_size = _fit_pair_chunk_size(
            cells,
            normalised_pairs,
            channel_indices,
            chrom_index,
            dt_value,
            cache_memory_limit_mb,
            pair_chunk_size,
            wtc_kwargs,
        )
        if pair_chunk_size < 1:
            use_cache = False

    smooth_plans: dict[tuple[Any, ...], SmoothWaveletPlan] = {}
    transform_plans: dict[tuple[Any, ...], WaveletTransformPlan] = {}
    plan_lock = threading.Lock()
    units: list[tuple[int, tuple[int, int], int, int, int, int, int, np.ndarray, np.ndarray]] = []
    for subject_pair, (subj1, subj2) in normalised_pairs:
        for cond in range(n_conditions):
            condition_label = cond + index_base
            conc1 = _extract_conc(cells[subj1, cond])
            conc2 = _extract_conc(cells[subj2, cond])
            if conc1 is None or conc2 is None:
                continue
            n_time = min(conc1.shape[0], conc2.shape[0])
            if n_time < 4:
                continue
            units.append((len(units), subject_pair, subj1, subj2, cond, condition_label, n_time, conc1, conc2))

    parallel_workers = _normalise_parallel_workers(parallel_workers, len(units))
    shared_prepared_cache: dict[tuple[int, int, int, int, tuple[Any, ...]], PreparedWaveletSignal] | None = None
    prepared_lock: threading.Lock | None = None
    shared_cache_enabled = os.getenv("FHSF_DISABLE_SHARED_WTC_CACHE", "").strip().lower() not in _TRUE_ENV_VALUES
    if use_cache and shared_cache_enabled and _shared_cache_fits_memory_budget(
        cells,
        normalised_pairs,
        channel_indices,
        chrom_index,
        dt_value,
        cache_memory_limit_mb,
        pair_chunk_size,
        wtc_kwargs,
        active_chunks=parallel_workers,
    ):
        shared_prepared_cache = {}
        prepared_lock = threading.Lock()

    def compute_unit(
        unit: tuple[int, tuple[int, int], int, int, int, int, int, np.ndarray, np.ndarray],
    ) -> list[IBCChannelResult]:
        _, subject_pair, subj1, subj2, cond, condition_label, n_time, conc1, conc2 = unit
        unit_records: list[IBCChannelResult] = []
        if use_cache:
            pair_cache = _PreparedPairCache(
                cells=cells,
                prepared_cache=shared_prepared_cache if shared_prepared_cache is not None else {},
                smooth_plans=smooth_plans,
                transform_plans=transform_plans,
                chrom_index=chrom_index,
                dt=dt_value,
                wtc_kwargs=wtc_kwargs,
                prepared_lock=prepared_lock,
                plan_lock=plan_lock,
            )
            return _compute_conc_pairs_cached_batch(
                pair_cache,
                subj1,
                subj2,
                cond,
                n_time,
                channel_labels,
                channel_indices,
                subject_pair=subject_pair,
                condition=condition_label,
                freq_range=freq_range,
                trim_seconds=trim_seconds,
                include_invalid=include_invalid,
                measure="IBC",
                chunk_size=pair_chunk_size,
            )
        for label1, ch1 in zip(channel_labels, channel_indices):
            for label2, ch2 in zip(channel_labels, channel_indices):
                record = _compute_one_conc_pair(
                    conc1,
                    conc2,
                    n_time,
                    chrom_index,
                    int(ch1),
                    int(ch2),
                    subject_pair=subject_pair,
                    condition=condition_label,
                    channel_pair=(int(label1), int(label2)),
                    dt=dt_value,
                    freq_range=freq_range,
                    trim_seconds=trim_seconds,
                    include_invalid=include_invalid,
                    measure="IBC",
                    wtc_kwargs=wtc_kwargs,
                )
                if record is not None:
                    unit_records.append(record)
        return unit_records

    if parallel_workers <= 1:
        for unit in units:
            results.extend(compute_unit(unit))
        return results

    ordered_records: list[list[IBCChannelResult] | None] = [None] * len(units)
    with concurrent.futures.ThreadPoolExecutor(max_workers=parallel_workers) as executor:
        futures = {executor.submit(compute_unit, unit): unit[0] for unit in units}
        for future in concurrent.futures.as_completed(futures):
            ordered_records[futures[future]] = future.result()
    for unit_records in ordered_records:
        if unit_records:
            results.extend(unit_records)
    return results


def identify_foi_ibi(
    subject1: Sequence[Any] | np.ndarray,
    subject2: Sequence[Any] | np.ndarray,
    triggers: Sequence[Any] | None = None,
    *,
    mrs: int = 0,
    fs: float | None = None,
    dt: float | None = None,
    index_base: int = 0,
    sci_threshold: float = -0.2,
    max_bad_short_channels: int = 4,
    freq_range: tuple[float | None, float | None] = DEFAULT_FREQ_RANGE,
    trim_seconds: float = 30.0,
    **wtc_kwargs: Any,
) -> list[dict[str, Any]]:
    """Python counterpart of ``Identify_FOI_IBI.m``.

    The return value is a list of condition dictionaries. Each dictionary
    contains SCI vectors plus long-form ``ibc_records`` and, when HR data are
    present, ``ibi_records``.
    """

    subj1 = _normalise_conditions(subject1)
    subj2 = _normalise_conditions(subject2)
    n_conditions = min(len(subj1), len(subj2))
    if triggers is not None:
        n_conditions = min(n_conditions, len(triggers))
    if n_conditions == 0:
        return []

    dt_value = _infer_dt_from_conditions(subj1, subj2, fs=fs, dt=dt)
    chrom_index = int(mrs) - int(index_base)
    if chrom_index < 0:
        raise ValueError("mrs is below index_base.")

    first_cell = _first_nonempty_cell(np.array([[cell] for cell in subj1], dtype=object))
    channel_count = _infer_channel_count(first_cell)
    meas_list = _measurement_list(first_cell)
    short_channels = infer_short_channels(meas_list, index_base=0) if meas_list is not None else np.array([], dtype=int)
    if short_channels.size == 0:
        short_channels = np.array([], dtype=int)
    long_channels = np.setdiff1d(np.arange(channel_count, dtype=int), short_channels)

    conditions: list[dict[str, Any]] = []
    for cond in range(n_conditions):
        cell1 = subj1[cond]
        cell2 = subj2[cond]
        condition_label = cond + index_base
        rr1, rr2 = _heart_sci(cell1, cell2, channel_count)
        short_bad1 = np.sum(rr1[short_channels] < sci_threshold) if short_channels.size else 0
        short_bad2 = np.sum(rr2[short_channels] < sci_threshold) if short_channels.size else 0

        ibc_records: list[IBCChannelResult] = []
        ibi_records: list[IBCChannelResult] = []
        if short_bad1 <= max_bad_short_channels and short_bad2 <= max_bad_short_channels:
            conc1 = _extract_conc(cell1)
            conc2 = _extract_conc(cell2)
            if conc1 is not None and conc2 is not None:
                n_time = min(conc1.shape[0], conc2.shape[0])
                for ch1 in range(channel_count):
                    for ch2 in range(channel_count):
                        if not _passes_sci(rr1[ch1], sci_threshold) or not _passes_sci(rr2[ch2], sci_threshold):
                            continue
                        record = _compute_one_conc_pair(
                            conc1,
                            conc2,
                            n_time,
                            chrom_index,
                            ch1,
                            ch2,
                            subject_pair=(index_base, index_base + 1),
                            condition=condition_label,
                            channel_pair=(ch1 + index_base, ch2 + index_base),
                            dt=dt_value,
                            freq_range=freq_range,
                            trim_seconds=trim_seconds,
                            include_invalid=False,
                            measure="IBC",
                            wtc_kwargs=wtc_kwargs,
                        )
                        if record is not None:
                            ibc_records.append(record)

                        ibi_record = _compute_hr_pair(
                            cell1,
                            cell2,
                            ch1,
                            ch2,
                            subject_pair=(index_base, index_base + 1),
                            condition=condition_label,
                            channel_pair=(ch1 + index_base, ch2 + index_base),
                            freq_range=freq_range,
                            trim_seconds=trim_seconds,
                            wtc_kwargs=wtc_kwargs,
                        )
                        if ibi_record is not None:
                            ibi_records.append(ibi_record)

        conditions.append(
            {
                "condition": condition_label,
                "short_channels": tuple((short_channels + index_base).tolist()),
                "long_channels": tuple((long_channels + index_base).tolist()),
                "sci_subject1": rr1,
                "sci_subject2": rr2,
                "ibc_records": ibc_records,
                "ibi_records": ibi_records,
                "srtIBC": _filter_records_with_short_channels(ibc_records, short_channels + index_base),
                "lrtIBC": _filter_records_with_long_channels(ibc_records, long_channels + index_base),
                "srtIBI": _filter_records_with_short_channels(ibi_records, short_channels + index_base),
                "lrtIBI": _filter_records_with_long_channels(ibi_records, long_channels + index_base),
            }
        )
    return conditions


def infer_short_channels(
    measurement_list: np.ndarray,
    *,
    threshold: float = 15.0,
    index_base: int = 0,
) -> np.ndarray:
    """Infer short-separation channel indices from ``SD.MeasList`` column 2."""

    meas = np.asarray(measurement_list, dtype=float)
    if meas.ndim != 2 or meas.shape[1] < 2:
        raise ValueError("measurement_list must be a 2D array with at least two columns.")
    channel_count = meas.shape[0] // 2
    short = np.flatnonzero(meas[:channel_count, 1] > float(threshold))
    return short + int(index_base)


def infer_long_channels(
    measurement_list: np.ndarray,
    *,
    threshold: float = 15.0,
    index_base: int = 0,
) -> np.ndarray:
    """Infer long-separation channel indices from ``SD.MeasList`` column 2."""

    meas = np.asarray(measurement_list, dtype=float)
    channel_count = meas.shape[0] // 2
    all_channels = np.arange(channel_count, dtype=int)
    short = infer_short_channels(meas, threshold=threshold, index_base=0)
    return np.setdiff1d(all_channels, short) + int(index_base)


def records_to_dicts(records: Sequence[IBCChannelResult]) -> list[dict[str, Any]]:
    """Convert dataclass records to plain dictionaries."""

    return [record.as_dict() for record in records]


@dataclass
class _PreparedPairCache:
    cells: np.ndarray
    prepared_cache: dict[tuple[int, int, int, int, tuple[Any, ...]], PreparedWaveletSignal]
    smooth_plans: dict[tuple[Any, ...], SmoothWaveletPlan]
    transform_plans: dict[tuple[Any, ...], WaveletTransformPlan]
    chrom_index: int
    dt: float
    wtc_kwargs: dict[str, Any]
    prepared_lock: threading.Lock | None = None
    plan_lock: threading.Lock | None = None

    def get(self, subj: int, cond: int, n_time: int, channel: int) -> PreparedWaveletSignal | None:
        return self.get_many(subj, cond, n_time, [channel])[0]

    def get_many(
        self,
        subj: int,
        cond: int,
        n_time: int,
        channels: Sequence[int],
    ) -> list[PreparedWaveletSignal | None]:
        signature = _wtc_cache_signature(self.dt, n_time, self.wtc_kwargs)
        keys = [(subj, cond, int(channel), n_time, signature) for channel in channels]
        prepared_items = [self._get_prepared(key) for key in keys]
        missing_positions = [index for index, prepared in enumerate(prepared_items) if prepared is None]
        if not missing_positions:
            return prepared_items

        conc = _extract_conc(self.cells[subj, cond])
        if conc is None:
            return prepared_items
        if self.chrom_index >= conc.shape[1]:
            return prepared_items

        prep_kwargs = _prepared_wtc_kwargs(self.wtc_kwargs)
        if self.plan_lock is None:
            transform_plan, smooth_plan = self._ensure_plans(n_time, prep_kwargs)
        else:
            with self.plan_lock:
                transform_plan, smooth_plan = self._ensure_plans(n_time, prep_kwargs)

        for index in missing_positions:
            channel = int(channels[index])
            key = keys[index]
            cached = self._get_prepared(key)
            if cached is not None:
                prepared_items[index] = cached
                continue
            try:
                signal = conc[:n_time, self.chrom_index, channel]
            except IndexError:
                continue
            if not np.isfinite(signal[0]):
                continue

            prepared = prepare_wavelet_signal(
                signal,
                dt=self.dt,
                smooth_plan=smooth_plan,
                transform_plan=transform_plan,
                **prep_kwargs,
            )
            self._set_prepared(key, prepared)
            prepared_items[index] = prepared
        return prepared_items

    def _get_prepared(
        self,
        key: tuple[int, int, int, int, tuple[Any, ...]],
    ) -> PreparedWaveletSignal | None:
        if self.prepared_lock is None:
            return self.prepared_cache.get(key)
        with self.prepared_lock:
            return self.prepared_cache.get(key)

    def _set_prepared(
        self,
        key: tuple[int, int, int, int, tuple[Any, ...]],
        prepared: PreparedWaveletSignal,
    ) -> None:
        if self.prepared_lock is None:
            self.prepared_cache[key] = prepared
            return
        with self.prepared_lock:
            self.prepared_cache.setdefault(key, prepared)

    def _ensure_plans(
        self,
        n_time: int,
        prep_kwargs: Mapping[str, Any],
    ) -> tuple[WaveletTransformPlan, SmoothWaveletPlan]:
        transform_key = _wavelet_transform_plan_key(self.dt, n_time, prep_kwargs)
        transform_plan = self.transform_plans.get(transform_key)
        if transform_plan is None:
            transform_kwargs, dj, scale = _wavelet_transform_plan_kwargs(self.dt, n_time, prep_kwargs)
            transform_plan = build_wavelet_transform_plan(
                n_time,
                self.dt,
                j1_from_max_uses_round=True,
                **transform_kwargs,
            )
            self.transform_plans[transform_key] = transform_plan
        else:
            dj = float(prep_kwargs.get("dj", 1.0 / 12.0))
            scale = transform_plan.scale

        plan_key = _smooth_plan_key(self.dt, dj, n_time, scale)
        smooth_plan = self.smooth_plans.get(plan_key)
        if smooth_plan is None:
            smooth_plan = build_smooth_wavelet_plan(self.dt, dj, scale, n_time)
            self.smooth_plans[plan_key] = smooth_plan

        return transform_plan, smooth_plan


def _compute_one_conc_pair_cached(
    cache: _PreparedPairCache,
    subj1: int,
    subj2: int,
    cond: int,
    n_time: int,
    ch1: int,
    ch2: int,
    *,
    subject_pair: tuple[int, int],
    condition: int,
    channel_pair: tuple[int, int],
    freq_range: tuple[float | None, float | None],
    trim_seconds: float,
    include_invalid: bool,
    measure: str,
) -> IBCChannelResult | None:
    prepared1 = cache.get(subj1, cond, n_time, ch1)
    prepared2 = cache.get(subj2, cond, n_time, ch2)
    if prepared1 is None or prepared2 is None:
        if include_invalid:
            return IBCChannelResult(subject_pair, condition, channel_pair, np.array([]), np.array([]), measure)
        return None

    try:
        result = wavelet_coherence_from_prepared(
            prepared1,
            prepared2,
            freq_range=freq_range,
            clip=_coherence_clip(cache.wtc_kwargs),
        )
        effective_dt = _result_dt(result.time, fallback=cache.dt)
        trim_samples = trim_samples_from_seconds(trim_seconds, effective_dt)
        coherence = nanmean_over_time(result.coherence, trim_samples=trim_samples)
    except ValueError:
        if include_invalid:
            return IBCChannelResult(subject_pair, condition, channel_pair, np.array([]), np.array([]), measure)
        return None
    return IBCChannelResult(subject_pair, condition, channel_pair, result.frequency, coherence, measure)


def _compute_conc_pairs_cached_batch(
    cache: _PreparedPairCache,
    subj1: int,
    subj2: int,
    cond: int,
    n_time: int,
    channel_labels: np.ndarray,
    channel_indices: np.ndarray,
    *,
    subject_pair: tuple[int, int],
    condition: int,
    freq_range: tuple[float | None, float | None],
    trim_seconds: float,
    include_invalid: bool,
    measure: str,
    chunk_size: int,
) -> list[IBCChannelResult]:
    records: list[IBCChannelResult] = []
    pending: list[tuple[PreparedWaveletSignal, PreparedWaveletSignal, tuple[int, int]]] = []

    def flush_pending() -> None:
        if not pending:
            return
        records.extend(
            _compute_prepared_pair_chunk(
                pending,
                subject_pair=subject_pair,
                condition=condition,
                freq_range=freq_range,
                trim_seconds=trim_seconds,
                measure=measure,
                clip=_coherence_clip(cache.wtc_kwargs),
            )
        )
        pending.clear()

    left_prepared = cache.get_many(subj1, cond, n_time, channel_indices)
    if subj1 == subj2:
        right_prepared = left_prepared
    else:
        right_prepared = cache.get_many(subj2, cond, n_time, channel_indices)

    for label1, prepared1 in zip(channel_labels, left_prepared):
        for label2, prepared2 in zip(channel_labels, right_prepared):
            channel_pair = (int(label1), int(label2))
            if prepared1 is None or prepared2 is None:
                flush_pending()
                if include_invalid:
                    records.append(
                        IBCChannelResult(
                            subject_pair,
                            condition,
                            channel_pair,
                            np.array([]),
                            np.array([]),
                            measure,
                        )
                    )
                continue
            pending.append((prepared1, prepared2, channel_pair))
            if len(pending) >= chunk_size:
                flush_pending()

    flush_pending()
    return records


def _compute_prepared_pair_chunk(
    pairs: Sequence[tuple[PreparedWaveletSignal, PreparedWaveletSignal, tuple[int, int]]],
    *,
    subject_pair: tuple[int, int],
    condition: int,
    freq_range: tuple[float | None, float | None],
    trim_seconds: float,
    measure: str,
    clip: bool,
) -> list[IBCChannelResult]:
    if not pairs:
        return []
    if len(pairs) == 1 or not _prepared_chunk_is_compatible(pairs):
        return [
            _record_from_prepared_pair(
                prepared1,
                prepared2,
                subject_pair=subject_pair,
                condition=condition,
                channel_pair=channel_pair,
                freq_range=freq_range,
                trim_seconds=trim_seconds,
                measure=measure,
                clip=clip,
            )
            for prepared1, prepared2, channel_pair in pairs
        ]

    first = pairs[0][0]
    smooth_plan = first.smooth_plan
    scale = first.transform.scale
    frequency = 1.0 / first.transform.period
    mask = frequency_mask(frequency, freq_range)
    effective_dt = _result_dt(first.formatted[:, 0], fallback=first.dt)
    trim_samples = trim_samples_from_seconds(trim_seconds, effective_dt)

    pair_count = len(pairs)
    wxy = np.empty((pair_count, *first.transform.wave.shape), dtype=np.complex128)
    denom = np.empty((pair_count, *first.smoothed_power.shape), dtype=np.result_type(first.smoothed_power))
    sinv = (1.0 / scale)[:, None]
    for index, (prepared1, prepared2, _) in enumerate(pairs):
        np.multiply(prepared1.transform.wave, np.conj(prepared2.transform.wave), out=wxy[index])
        wxy[index] *= sinv
        np.multiply(prepared1.smoothed_power, prepared2.smoothed_power, out=denom[index])
    swxy = smooth_wavelet_batch_with_plan(wxy, smooth_plan)

    with np.errstate(divide="ignore", invalid="ignore"):
        coherence = np.abs(swxy) ** 2 / denom
    coherence = np.real(coherence)
    coherence[~np.isfinite(coherence)] = np.nan
    coherence[np.real(denom) <= 0] = np.nan
    if clip:
        coherence = np.clip(coherence, 0.0, 1.0)
    coherence = coherence[:, mask, :]
    frequency = frequency[mask]

    if trim_samples:
        if coherence.shape[2] <= trim_samples * 2:
            mean_coherence = np.full((coherence.shape[0], coherence.shape[1]), np.nan, dtype=float)
        else:
            coherence = coherence[:, :, trim_samples:-trim_samples]
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", category=RuntimeWarning)
                mean_coherence = np.nanmean(coherence, axis=2)
    else:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            mean_coherence = np.nanmean(coherence, axis=2)

    return [
        IBCChannelResult(
            subject_pair,
            condition,
            channel_pair,
            frequency,
            mean_coherence[index],
            measure,
        )
        for index, (_, _, channel_pair) in enumerate(pairs)
    ]


def _record_from_prepared_pair(
    prepared1: PreparedWaveletSignal,
    prepared2: PreparedWaveletSignal,
    *,
    subject_pair: tuple[int, int],
    condition: int,
    channel_pair: tuple[int, int],
    freq_range: tuple[float | None, float | None],
    trim_seconds: float,
    measure: str,
    clip: bool,
) -> IBCChannelResult:
    result = wavelet_coherence_from_prepared(
        prepared1,
        prepared2,
        freq_range=freq_range,
        clip=clip,
    )
    effective_dt = _result_dt(result.time, fallback=prepared1.dt)
    trim_samples = trim_samples_from_seconds(trim_seconds, effective_dt)
    coherence = nanmean_over_time(result.coherence, trim_samples=trim_samples)
    return IBCChannelResult(subject_pair, condition, channel_pair, result.frequency, coherence, measure)


def _prepared_chunk_is_compatible(
    pairs: Sequence[tuple[PreparedWaveletSignal, PreparedWaveletSignal, tuple[int, int]]],
) -> bool:
    first = pairs[0][0]
    reference_shape = first.transform.wave.shape
    reference_period = first.transform.period
    reference_scale = first.transform.scale
    reference_dt = first.dt
    reference_plan = first.smooth_plan
    for prepared1, prepared2, _ in pairs:
        for prepared in (prepared1, prepared2):
            if prepared.transform.wave.shape != reference_shape:
                return False
            if prepared.smooth_plan is not reference_plan:
                return False
            if not np.allclose(prepared.transform.period, reference_period):
                return False
            if not np.allclose(prepared.transform.scale, reference_scale):
                return False
            if not math.isclose(prepared.dt, reference_dt, rel_tol=1e-7, abs_tol=1e-12):
                return False
            if prepared.formatted.shape[0] != reference_shape[1]:
                return False
    return True


def _compute_one_conc_pair(
    conc1: np.ndarray,
    conc2: np.ndarray,
    n_time: int,
    chrom_index: int,
    ch1: int,
    ch2: int,
    *,
    subject_pair: tuple[int, int],
    condition: int,
    channel_pair: tuple[int, int],
    dt: float,
    freq_range: tuple[float | None, float | None],
    trim_seconds: float,
    include_invalid: bool,
    measure: str,
    wtc_kwargs: dict[str, Any],
) -> IBCChannelResult | None:
    try:
        signal1 = conc1[:n_time, chrom_index, ch1]
        signal2 = conc2[:n_time, chrom_index, ch2]
    except IndexError:
        if include_invalid:
            return IBCChannelResult(subject_pair, condition, channel_pair, np.array([]), np.array([]), measure)
        return None
    if not np.isfinite(signal1[0]) or not np.isfinite(signal2[0]):
        if include_invalid:
            return IBCChannelResult(subject_pair, condition, channel_pair, np.array([]), np.array([]), measure)
        return None
    try:
        frequency, coherence = compute_channel_pair_coherence(
            signal1,
            signal2,
            dt=dt,
            freq_range=freq_range,
            trim_seconds=trim_seconds,
            **wtc_kwargs,
        )
    except ValueError:
        if include_invalid:
            return IBCChannelResult(subject_pair, condition, channel_pair, np.array([]), np.array([]), measure)
        return None
    return IBCChannelResult(subject_pair, condition, channel_pair, frequency, coherence, measure)


def _compute_hr_pair(
    cell1: Any,
    cell2: Any,
    ch1: int,
    ch2: int,
    *,
    subject_pair: tuple[int, int],
    condition: int,
    channel_pair: tuple[int, int],
    freq_range: tuple[float | None, float | None],
    trim_seconds: float,
    wtc_kwargs: dict[str, Any],
) -> IBCChannelResult | None:
    hr1 = _extract_hr_channel(cell1, ch1)
    hr2 = _extract_hr_channel(cell2, ch2)
    if hr1 is None or hr2 is None:
        return None
    signal1, dt1 = hr1
    signal2, dt2 = hr2
    if not np.isclose(dt1, dt2):
        return None
    try:
        frequency, coherence = compute_channel_pair_coherence(
            signal1,
            signal2,
            dt=float(dt1),
            freq_range=freq_range,
            trim_seconds=trim_seconds,
            **wtc_kwargs,
        )
    except ValueError:
        return None
    return IBCChannelResult(subject_pair, condition, channel_pair, frequency, coherence, "IBI")


def _prepared_wtc_kwargs(wtc_kwargs: Mapping[str, Any]) -> dict[str, Any]:
    allowed = {"pad", "dj", "s0", "j1", "max_scale", "mother", "param", "backend"}
    return {key: value for key, value in wtc_kwargs.items() if key in allowed}


def _coherence_clip(wtc_kwargs: Mapping[str, Any]) -> bool:
    return bool(wtc_kwargs.get("clip", True))


def _wtc_cache_signature(dt: float, n_time: int, wtc_kwargs: Mapping[str, Any]) -> tuple[Any, ...]:
    prep_kwargs = _prepared_wtc_kwargs(wtc_kwargs)
    dj, scale = _resolve_wtc_scale(dt, n_time, prep_kwargs)
    return (
        ("dt", float(dt)),
        ("n_time", int(n_time)),
        ("dj", float(dj)),
        ("scale_count", int(scale.size)),
        ("scale_first", float(scale[0]) if scale.size else None),
        ("scale_last", float(scale[-1]) if scale.size else None),
        tuple(sorted((key, _hashable_cache_value(value)) for key, value in prep_kwargs.items())),
    )


def _resolve_wtc_scale(dt: float, n_time: int, wtc_kwargs: Mapping[str, Any]) -> tuple[float, np.ndarray]:
    dj = float(wtc_kwargs.get("dj", 1.0 / 12.0))
    s0_value = wtc_kwargs.get("s0")
    s0 = 2.0 * float(dt) if s0_value is None else float(s0_value)
    j1_value = wtc_kwargs.get("j1")
    if j1_value is None:
        max_scale_value = wtc_kwargs.get("max_scale")
        max_scale = (n_time * 0.17) * 2.0 * float(dt) if max_scale_value is None else float(max_scale_value)
        j1 = max(0, int(math.floor(math.log2(max_scale / s0) / dj + 0.5)))
    else:
        j1 = max(0, int(j1_value))
    scale = s0 * (2.0 ** (np.arange(j1 + 1, dtype=float) * dj))
    return dj, scale


def _wavelet_transform_plan_kwargs(
    dt: float,
    n_time: int,
    wtc_kwargs: Mapping[str, Any],
) -> tuple[dict[str, Any], float, np.ndarray]:
    dj, scale = _resolve_wtc_scale(dt, n_time, wtc_kwargs)
    kwargs = {
        "pad": bool(wtc_kwargs.get("pad", True)),
        "dj": dj,
        "s0": float(scale[0]),
        "j1": int(scale.size - 1),
        "mother": wtc_kwargs.get("mother", "morlet"),
        "param": wtc_kwargs.get("param", 6.0),
        "backend": wtc_kwargs.get("backend", "fft"),
    }
    return kwargs, dj, scale


def _smooth_plan_key(dt: float, dj: float, n_time: int, scale: np.ndarray) -> tuple[Any, ...]:
    return (
        int(n_time),
        float(dt),
        float(dj),
        int(scale.size),
        float(scale[0]) if scale.size else None,
        float(scale[-1]) if scale.size else None,
    )


def _wavelet_transform_plan_key(dt: float, n_time: int, wtc_kwargs: Mapping[str, Any]) -> tuple[Any, ...]:
    return (
        int(n_time),
        float(dt),
        tuple(sorted((key, _hashable_cache_value(value)) for key, value in wtc_kwargs.items())),
    )


def _hashable_cache_value(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        return (value.dtype.str, tuple(value.shape), value.tobytes())
    if isinstance(value, (list, tuple)):
        return tuple(_hashable_cache_value(item) for item in value)
    if isinstance(value, dict):
        return tuple(sorted((key, _hashable_cache_value(item)) for key, item in value.items()))
    return value


def _float_env(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    try:
        parsed = float(value)
    except ValueError:
        return default
    return parsed if parsed > 0 else default


def _int_env(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    try:
        parsed = int(value)
    except ValueError:
        return default
    return parsed if parsed > 0 else default


def _normalise_parallel_workers(workers: int | None, unit_count: int) -> int:
    if unit_count <= 1:
        return 1
    if workers is None:
        workers = _int_env("FHSF_IBC_PARALLEL_WORKERS", 1)
    try:
        requested = int(workers)
    except (TypeError, ValueError):
        requested = 1
    return max(1, min(requested, int(unit_count)))


def _shared_cache_fits_memory_budget(
    cells: np.ndarray,
    normalised_pairs: Sequence[tuple[tuple[int, int], tuple[int, int]]],
    channel_indices: np.ndarray,
    chrom_index: int,
    dt: float,
    cache_memory_limit_mb: float,
    pair_chunk_size: int,
    wtc_kwargs: Mapping[str, Any],
    *,
    active_chunks: int = 1,
) -> bool:
    estimated_bytes = _estimate_shared_wtc_cache_bytes(
        cells,
        normalised_pairs,
        channel_indices,
        chrom_index,
        dt,
        pair_chunk_size,
        wtc_kwargs,
        active_chunks=active_chunks,
    )
    return estimated_bytes <= int(float(cache_memory_limit_mb) * 1024 * 1024)


def _cache_fits_memory_budget(
    cells: np.ndarray,
    normalised_pairs: Sequence[tuple[tuple[int, int], tuple[int, int]]],
    channel_indices: np.ndarray,
    chrom_index: int,
    dt: float,
    cache_memory_limit_mb: float,
    pair_chunk_size: int,
    wtc_kwargs: Mapping[str, Any],
) -> bool:
    estimated_bytes = _estimate_wtc_cache_bytes(
        cells,
        normalised_pairs,
        channel_indices,
        chrom_index,
        dt,
        pair_chunk_size,
        wtc_kwargs,
    )
    return estimated_bytes <= int(float(cache_memory_limit_mb) * 1024 * 1024)


def _fit_pair_chunk_size(
    cells: np.ndarray,
    normalised_pairs: Sequence[tuple[tuple[int, int], tuple[int, int]]],
    channel_indices: np.ndarray,
    chrom_index: int,
    dt: float,
    cache_memory_limit_mb: float,
    pair_chunk_size: int,
    wtc_kwargs: Mapping[str, Any],
) -> int:
    chunk = max(1, int(pair_chunk_size))
    while chunk >= 1:
        if _cache_fits_memory_budget(
            cells,
            normalised_pairs,
            channel_indices,
            chrom_index,
            dt,
            cache_memory_limit_mb,
            chunk,
            wtc_kwargs,
        ):
            return chunk
        if chunk == 1:
            return 0
        chunk = max(1, chunk // 2)
    return 0


def _estimate_wtc_cache_bytes(
    cells: np.ndarray,
    normalised_pairs: Sequence[tuple[tuple[int, int], tuple[int, int]]],
    channel_indices: np.ndarray,
    chrom_index: int,
    dt: float,
    pair_chunk_size: int,
    wtc_kwargs: Mapping[str, Any],
) -> int:
    max_pair_signal_keys: set[tuple[int, int, int, int]] = set()
    plan_keys: set[tuple[Any, ...]] = set()
    transform_plan_keys: set[tuple[Any, ...]] = set()
    max_pair_shape: tuple[int, int, int] | None = None
    n_conditions = cells.shape[1]
    prep_kwargs = _prepared_wtc_kwargs(wtc_kwargs)

    for _, (subj1, subj2) in normalised_pairs:
        for cond in range(n_conditions):
            pair_signal_keys: set[tuple[int, int, int, int]] = set()
            conc1 = _extract_conc(cells[subj1, cond])
            conc2 = _extract_conc(cells[subj2, cond])
            if conc1 is None or conc2 is None:
                continue
            n_time = min(conc1.shape[0], conc2.shape[0])
            if n_time < 4:
                continue
            dj, scale = _resolve_wtc_scale(dt, n_time, prep_kwargs)
            plan_keys.add(_smooth_plan_key(dt, dj, n_time, scale))
            transform_plan_keys.add(_wavelet_transform_plan_key(dt, n_time, prep_kwargs))
            for subj, conc in ((subj1, conc1), (subj2, conc2)):
                if chrom_index >= conc.shape[1]:
                    continue
                for channel in channel_indices:
                    ch = int(channel)
                    if ch < conc.shape[2]:
                        pair_signal_keys.add((subj, cond, ch, n_time))
            if len(pair_signal_keys) > len(max_pair_signal_keys):
                max_pair_signal_keys = pair_signal_keys
                max_pair_shape = (int(scale.size), int(n_time), _wavelet_transform_padded_length(int(n_time), pad=bool(prep_kwargs.get("pad", True))))

    total = 0
    for _, _, _, n_time in max_pair_signal_keys:
        _, scale = _resolve_wtc_scale(dt, n_time, prep_kwargs)
        n_cells = int(scale.size) * int(n_time)
        total += n_cells * (np.dtype(np.complex128).itemsize + np.dtype(np.float64).itemsize)
        total += int(n_time) * 2 * np.dtype(np.float64).itemsize
        total += int(scale.size) * 3 * np.dtype(np.float64).itemsize

    for n_time, _, _, scale_count, _, _ in plan_keys:
        npad = 1 if int(n_time) == 1 else int(2 ** math.ceil(math.log2(int(n_time))))
        total += int(scale_count) * npad * np.dtype(np.float64).itemsize

    for n_time, _, kwargs_signature in transform_plan_keys:
        plan_kwargs = dict(kwargs_signature)
        _, scale = _resolve_wtc_scale(dt, int(n_time), plan_kwargs)
        padded_len = _wavelet_transform_padded_length(int(n_time), pad=bool(plan_kwargs.get("pad", True)))
        total += int(scale.size) * padded_len * np.dtype(np.complex128).itemsize
        total += int(scale.size) * 2 * np.dtype(np.float64).itemsize
        total += int(n_time) * np.dtype(np.float64).itemsize

    if max_pair_shape is not None:
        scale_count, n_time, padded_len = max_pair_shape
        chunk = max(1, int(pair_chunk_size))
        total += chunk * scale_count * padded_len * np.dtype(np.complex128).itemsize * 3
        total += chunk * scale_count * n_time * np.dtype(np.float64).itemsize * 3

    return int(total * 1.25)


def _estimate_shared_wtc_cache_bytes(
    cells: np.ndarray,
    normalised_pairs: Sequence[tuple[tuple[int, int], tuple[int, int]]],
    channel_indices: np.ndarray,
    chrom_index: int,
    dt: float,
    pair_chunk_size: int,
    wtc_kwargs: Mapping[str, Any],
    *,
    active_chunks: int = 1,
) -> int:
    signal_keys: set[tuple[int, int, int, int]] = set()
    plan_keys: set[tuple[Any, ...]] = set()
    transform_plan_keys: set[tuple[Any, ...]] = set()
    max_pair_shape: tuple[int, int, int] | None = None
    n_conditions = cells.shape[1]
    prep_kwargs = _prepared_wtc_kwargs(wtc_kwargs)

    for _, (subj1, subj2) in normalised_pairs:
        for cond in range(n_conditions):
            conc1 = _extract_conc(cells[subj1, cond])
            conc2 = _extract_conc(cells[subj2, cond])
            if conc1 is None or conc2 is None:
                continue
            n_time = min(conc1.shape[0], conc2.shape[0])
            if n_time < 4:
                continue
            dj, scale = _resolve_wtc_scale(dt, n_time, prep_kwargs)
            plan_keys.add(_smooth_plan_key(dt, dj, n_time, scale))
            transform_plan_keys.add(_wavelet_transform_plan_key(dt, n_time, prep_kwargs))
            padded_len = _wavelet_transform_padded_length(int(n_time), pad=bool(prep_kwargs.get("pad", True)))
            shape = (int(scale.size), int(n_time), padded_len)
            if max_pair_shape is None or shape[0] * shape[1] > max_pair_shape[0] * max_pair_shape[1]:
                max_pair_shape = shape
            for subj, conc in ((subj1, conc1), (subj2, conc2)):
                if chrom_index >= conc.shape[1]:
                    continue
                for channel in channel_indices:
                    ch = int(channel)
                    if ch < conc.shape[2]:
                        signal_keys.add((subj, cond, ch, int(n_time)))

    total = 0
    for _, _, _, n_time in signal_keys:
        _, scale = _resolve_wtc_scale(dt, n_time, prep_kwargs)
        n_cells = int(scale.size) * int(n_time)
        total += n_cells * (np.dtype(np.complex128).itemsize + np.dtype(np.float64).itemsize)
        total += int(n_time) * 2 * np.dtype(np.float64).itemsize
        total += int(scale.size) * 3 * np.dtype(np.float64).itemsize

    for n_time, _, _, scale_count, _, _ in plan_keys:
        npad = 1 if int(n_time) == 1 else int(2 ** math.ceil(math.log2(int(n_time))))
        total += int(scale_count) * npad * np.dtype(np.float64).itemsize

    for n_time, _, kwargs_signature in transform_plan_keys:
        plan_kwargs = dict(kwargs_signature)
        _, scale = _resolve_wtc_scale(dt, int(n_time), plan_kwargs)
        padded_len = _wavelet_transform_padded_length(int(n_time), pad=bool(plan_kwargs.get("pad", True)))
        total += int(scale.size) * padded_len * np.dtype(np.complex128).itemsize
        total += int(scale.size) * 2 * np.dtype(np.float64).itemsize
        total += int(n_time) * np.dtype(np.float64).itemsize

    if max_pair_shape is not None:
        scale_count, n_time, padded_len = max_pair_shape
        chunk = max(1, int(pair_chunk_size)) * max(1, int(active_chunks))
        total += chunk * scale_count * padded_len * np.dtype(np.complex128).itemsize * 3
        total += chunk * scale_count * n_time * np.dtype(np.float64).itemsize * 3

    return int(total * 1.25)


def _wavelet_transform_padded_length(n_time: int, *, pad: bool) -> int:
    if not pad:
        return int(n_time)
    base2 = int(math.floor(math.log2(int(n_time)) + 0.4999))
    return int(2 ** (base2 + 1))


def _resolve_dt(*, fs: float | None, dt: float | None) -> float | None:
    if dt is not None:
        if dt <= 0:
            raise ValueError("dt must be positive.")
        return float(dt)
    if fs is not None:
        if fs <= 0:
            raise ValueError("fs must be positive.")
        return 1.0 / float(fs)
    return None


def _result_dt(time: np.ndarray, fallback: float | None) -> float:
    if time.size >= 2:
        return float(np.median(np.diff(time)))
    if fallback is not None:
        return float(fallback)
    return 1.0


def _normalise_group(group: Sequence[Sequence[Any]] | np.ndarray) -> np.ndarray:
    arr = np.asarray(group, dtype=object)
    if arr.ndim != 2:
        raise ValueError("group must be a two-dimensional subject-by-condition container.")
    return arr


def _normalise_conditions(subject: Sequence[Any] | np.ndarray) -> list[Any]:
    arr = np.asarray(subject, dtype=object)
    if arr.ndim == 0:
        return [arr.item()]
    if arr.ndim == 1:
        return [arr[idx] for idx in range(arr.shape[0])]
    if arr.ndim == 2 and 1 in arr.shape:
        return [arr.reshape(-1)[idx] for idx in range(arr.size)]
    raise ValueError("subject condition data must be one-dimensional.")


def _normalise_indices(channels: Sequence[int], *, index_base: int) -> tuple[np.ndarray, np.ndarray]:
    labels = np.asarray(list(channels), dtype=int)
    if labels.ndim != 1:
        raise ValueError("channels must be a one-dimensional sequence.")
    indices = labels - int(index_base)
    if np.any(indices < 0):
        raise ValueError("Channel index is below index_base.")
    return labels, indices


def _normalise_subject_pairs(
    subject_pairs: Sequence[Any] | None,
    *,
    n_subjects: int,
    index_base: int,
) -> list[tuple[tuple[int, int], tuple[int, int]]]:
    if subject_pairs is None:
        return [
            ((subj1 + index_base, subj2 + index_base), (subj1, subj2))
            for subj1 in range(n_subjects - 1)
            for subj2 in range(subj1 + 1, n_subjects)
        ]

    pairs: list[tuple[tuple[int, int], tuple[int, int]]] = []
    seen: set[tuple[int, int]] = set()
    for spec in subject_pairs:
        subj1, subj2 = _parse_subject_pair_spec(spec, index_base=index_base)
        if subj1 == subj2:
            raise ValueError("subject_pairs cannot contain the same source and target.")
        if subj1 < 0 or subj2 < 0:
            raise ValueError("Subject index is below index_base.")
        if subj1 >= n_subjects or subj2 >= n_subjects:
            raise ValueError(f"Subject pair {(subj1, subj2)} is outside the available {n_subjects} subjects.")
        key = (subj1, subj2)
        if key in seen:
            continue
        seen.add(key)
        pairs.append(((subj1 + index_base, subj2 + index_base), key))

    if not pairs:
        raise ValueError("subject_pairs cannot be empty.")
    return pairs


def _parse_subject_pair_spec(spec: Any, *, index_base: int) -> tuple[int, int]:
    if isinstance(spec, Mapping):
        if "source" in spec and "target" in spec:
            source, target = spec["source"], spec["target"]
        elif "from" in spec and "to" in spec:
            source, target = spec["from"], spec["to"]
        elif "label" in spec:
            source, target = _split_subject_pair_label(str(spec["label"]))
        else:
            raise ValueError("Subject pair mapping must contain source/target, from/to, or label.")
    elif isinstance(spec, str):
        source, target = _split_subject_pair_label(spec)
    else:
        try:
            source, target = spec
        except (TypeError, ValueError) as exc:
            raise ValueError("Subject pair must be a mapping, string label, or two-item sequence.") from exc

    return (
        _subject_token_to_internal_index(source, index_base=index_base),
        _subject_token_to_internal_index(target, index_base=index_base),
    )


def _split_subject_pair_label(label: str) -> tuple[str, str]:
    parts = re.split(r"\s*(?:->|=>|,|:|-)\s*", label.strip(), maxsplit=1)
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise ValueError(f"Could not parse subject pair label: {label!r}")
    return parts[0], parts[1]


def _subject_token_to_internal_index(value: Any, *, index_base: int) -> int:
    if isinstance(value, str):
        text = value.strip()
        frontend_match = _FRONTEND_SIGNAL_RE.match(text)
        if frontend_match:
            return int(frontend_match.group(1)) - 1
        try:
            numeric = int(text)
        except ValueError as exc:
            raise ValueError(f"Could not parse subject token: {value!r}") from exc
        return numeric - int(index_base)
    return int(value) - int(index_base)


def _infer_dt(cells: np.ndarray, *, fs: float | None, dt: float | None) -> float:
    resolved = _resolve_dt(fs=fs, dt=dt)
    if resolved is not None:
        return resolved
    for cell in cells.ravel():
        inferred = _time_step_from_cell(cell)
        if inferred is not None:
            return inferred
    raise ValueError("Could not infer dt from group; pass dt or fs explicitly.")


def _infer_dt_from_conditions(
    subject1: Sequence[Any],
    subject2: Sequence[Any],
    *,
    fs: float | None,
    dt: float | None,
) -> float:
    resolved = _resolve_dt(fs=fs, dt=dt)
    if resolved is not None:
        return resolved
    for cell in list(subject1) + list(subject2):
        inferred = _time_step_from_cell(cell)
        if inferred is not None:
            return inferred
    raise ValueError("Could not infer dt from subjects; pass dt or fs explicitly.")


def _time_step_from_cell(cell: Any) -> float | None:
    time = _get_field(cell, "t")
    if _is_empty(time):
        return None
    arr = np.asarray(_unwrap(time), dtype=float).reshape(-1)
    if arr.size < 2:
        return None
    steps = np.diff(arr)
    steps = steps[np.isfinite(steps) & (steps > 0)]
    if steps.size == 0:
        return None
    return float(steps[0])


def _infer_channel_count_from_group(cells: np.ndarray) -> int:
    for cell in cells.ravel():
        count = _infer_channel_count(cell)
        if count > 0:
            return count
    raise ValueError("Could not infer channel count from group.")


def _infer_channel_count(cell: Any) -> int:
    conc = _extract_conc(cell)
    if conc is not None:
        return int(conc.shape[2])
    meas = _measurement_list(cell)
    if meas is not None:
        return int(meas.shape[0] // 2)
    return 0


def _first_nonempty_cell(cells: np.ndarray) -> Any:
    for cell in cells.ravel():
        if _infer_channel_count(cell) > 0:
            return cell
    raise ValueError("No non-empty subject condition cell was found.")


def _extract_conc(cell: Any) -> np.ndarray | None:
    value = _get_field(cell, "conc")
    if _is_empty(value):
        return None
    arr = np.asarray(_unwrap(value), dtype=float)
    if arr.ndim > 3:
        arr = np.squeeze(arr)
    if arr.ndim == 2:
        arr = arr[:, None, :]
    if arr.ndim != 3 or arr.shape[0] == 0 or arr.shape[2] == 0:
        return None
    return arr


def _measurement_list(cell: Any) -> np.ndarray | None:
    sd = _get_field(cell, "SD")
    if _is_empty(sd):
        return None
    meas = _get_field(sd, "MeasList")
    if _is_empty(meas):
        meas = _get_field(sd, "meas_list")
    if _is_empty(meas):
        return None
    arr = np.asarray(_unwrap(meas), dtype=float)
    if arr.ndim != 2 or arr.shape[0] == 0:
        return None
    return arr


def _heart_sci(cell1: Any, cell2: Any, channel_count: int) -> tuple[np.ndarray, np.ndarray]:
    heart1 = _heart_array(cell1)
    heart2 = _heart_array(cell2)
    rr1 = np.zeros(channel_count, dtype=float)
    rr2 = np.zeros(channel_count, dtype=float)
    if heart1 is not None and heart1.shape[1] >= channel_count * 2:
        for ch in range(channel_count):
            rr1[ch], _ = safe_pearsonr(heart1[:, ch], heart1[:, ch + channel_count])
    if heart2 is not None and heart2.shape[1] >= channel_count * 2:
        for ch in range(channel_count):
            rr2[ch], _ = safe_pearsonr(heart2[:, ch], heart2[:, ch + channel_count])
    return rr1, rr2


def _heart_array(cell: Any) -> np.ndarray | None:
    value = _get_field(cell, "heart")
    if _is_empty(value):
        return None
    arr = np.asarray(_unwrap(value), dtype=float)
    if arr.ndim != 2:
        return None
    return arr


def _passes_sci(value: float, threshold: float) -> bool:
    return bool(np.isnan(value) or value >= threshold)


def _extract_hr_channel(cell: Any, channel: int) -> tuple[np.ndarray, float] | None:
    hrdata = _get_field(cell, "HRdata")
    if _is_empty(hrdata):
        return None
    data = _unwrap(hrdata)
    try:
        if isinstance(data, np.ndarray):
            item = data.reshape(-1)[channel]
        else:
            item = data[channel]
    except (IndexError, TypeError):
        return None
    item = _unwrap(item)
    hravg = _get_field(item, "HRavg")
    time = _get_field(item, "t")
    if _is_empty(hravg) or _is_empty(time):
        return None
    signal = np.asarray(_unwrap(hravg), dtype=float).reshape(-1)
    time_arr = np.asarray(_unwrap(time), dtype=float).reshape(-1)
    if signal.size < 4 or time_arr.size < 2:
        return None
    dt = float(np.diff(time_arr[:2])[0])
    return signal, dt


def _filter_records_with_short_channels(
    records: Sequence[IBCChannelResult],
    short_channels: np.ndarray,
) -> list[IBCChannelResult]:
    short = set(int(ch) for ch in np.asarray(short_channels).tolist())
    if not short:
        return []
    return [record for record in records if record.channel_pair[0] in short or record.channel_pair[1] in short]


def _filter_records_with_long_channels(
    records: Sequence[IBCChannelResult],
    long_channels: np.ndarray,
) -> list[IBCChannelResult]:
    long = set(int(ch) for ch in np.asarray(long_channels).tolist())
    if not long:
        return []
    return [record for record in records if record.channel_pair[0] in long and record.channel_pair[1] in long]


def _get_field(obj: Any, name: str) -> Any:
    if obj is None:
        return None
    obj = _unwrap(obj)
    if isinstance(obj, dict):
        return obj.get(name)
    if isinstance(obj, np.void) and obj.dtype.names and name in obj.dtype.names:
        return obj[name]
    if isinstance(obj, np.ndarray) and obj.dtype.names and name in obj.dtype.names:
        return obj[name]
    if hasattr(obj, name):
        return getattr(obj, name)
    return None


def _unwrap(value: Any) -> Any:
    current = value
    while isinstance(current, np.ndarray) and current.size == 1 and (
        current.dtype == object or current.dtype.names is not None
    ):
        current = current.reshape(-1)[0]
    return current


def _is_empty(value: Any) -> bool:
    if value is None:
        return True
    value = _unwrap(value)
    if value is None:
        return True
    if isinstance(value, (list, tuple, dict)) and len(value) == 0:
        return True
    if isinstance(value, np.ndarray) and value.size == 0:
        return True
    return False
