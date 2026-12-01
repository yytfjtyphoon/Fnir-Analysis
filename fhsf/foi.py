"""Frequency-of-interest statistics for fHSF hyperscanning outputs.

The MATLAB manuscript scripts identify FOI bands by comparing regular/long
channel IBC against short-channel IBC, then testing whether the regular-minus-
short difference is above zero across subjects, conditions, and channel pairs.
This module keeps that shape but works with the Python long-form records
produced by :mod:`fhsf.ibc` and the backend task runner.
"""

from __future__ import annotations

import json
import math
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import numpy as np

try:  # pragma: no cover - scipy availability is environment-dependent.
    from scipy import stats as _scipy_stats
except Exception:  # pragma: no cover
    _scipy_stats = None


@dataclass(frozen=True)
class FOIBand:
    """One MATLAB-style one-based frequency-index range."""

    name: str
    start_index: int
    end_index: int

    def indices(self, frequency_count: int, *, index_base: int = 1) -> np.ndarray:
        start = int(self.start_index) - int(index_base)
        end = int(self.end_index) - int(index_base)
        lo = max(0, min(start, end))
        hi = min(int(frequency_count) - 1, max(start, end))
        if hi < lo or frequency_count <= 0:
            return np.array([], dtype=int)
        return np.arange(lo, hi + 1, dtype=int)


@dataclass(frozen=True)
class CoherenceRecord:
    """Long-form coherence record normalized from JSON or dataclasses."""

    unit_id: str
    condition: str
    subject_pair: tuple[str, str]
    channel_pair: tuple[int, int]
    frequency: np.ndarray
    coherence: np.ndarray
    measure: str = "IBC"


@dataclass(frozen=True)
class ChannelContrast:
    """A regular/long pair compared against one short-channel pair."""

    short_pair: tuple[int, int]
    long_pair: tuple[int, int]


@dataclass(frozen=True)
class DeltaObservation:
    """Regular-minus-short deltas for one unit and condition."""

    unit_id: str
    condition: str
    frequency: np.ndarray
    delta: np.ndarray
    contrasts: tuple[ChannelContrast, ...]


@dataclass(frozen=True)
class FOIAnalysisResult:
    """Serializable FOI statistics output."""

    frequency: np.ndarray
    p_values: np.ndarray
    p_adjusted: np.ndarray
    significant: np.ndarray
    alpha: float
    correction: str
    tail: str
    observation_count: int
    unit_count: int
    contrast_count: int
    foi_bands: tuple[dict[str, Any], ...]
    detected_bands: tuple[dict[str, Any], ...]
    pp_stats: np.ndarray | None = None
    index_sum: np.ndarray | None = None
    sample_sizes: tuple[int, ...] = ()
    channel_exclusion_percentages: tuple[float, ...] = ()
    stability_threshold: float = 0.95

    def to_dict(self, *, include_arrays: bool = True) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "alpha": self.alpha,
            "correction": self.correction,
            "tail": self.tail,
            "observationCount": self.observation_count,
            "unitCount": self.unit_count,
            "contrastCount": self.contrast_count,
            "frequencyCount": int(self.frequency.size),
            "foiBands": list(self.foi_bands),
            "detectedBands": list(self.detected_bands),
            "sampleSizes": list(self.sample_sizes),
            "channelExclusionPercentages": list(self.channel_exclusion_percentages),
            "stabilityThreshold": self.stability_threshold,
        }
        if include_arrays:
            payload.update(
                {
                    "frequency": _json_array(self.frequency),
                    "pValues": _json_array(self.p_values),
                    "pAdjusted": _json_array(self.p_adjusted),
                    "significant": self.significant.astype(bool).tolist(),
                    "ppStats": None if self.pp_stats is None else _json_array(self.pp_stats),
                    "indexSum": None if self.index_sum is None else _json_array(self.index_sum),
                }
            )
        return payload


DEFAULT_MANUSCRIPT_FOI_BANDS: tuple[FOIBand, ...] = (
    FOIBand("FOI_1", 27, 36),
    FOIBand("FOI_2", 44, 58),
    FOIBand("FOI_3", 69, 81),
)


def parse_foi_band_specs(specs: Sequence[str] | None) -> tuple[FOIBand, ...]:
    """Parse CLI band specs such as ``27:36`` or ``theta=27:36``."""

    if not specs:
        return DEFAULT_MANUSCRIPT_FOI_BANDS
    bands: list[FOIBand] = []
    for index, spec in enumerate(specs, start=1):
        text = str(spec).strip()
        if not text:
            continue
        if "=" in text:
            name, range_text = text.split("=", 1)
            name = name.strip() or f"FOI_{index}"
        else:
            name, range_text = f"FOI_{index}", text
        if ":" in range_text:
            left, right = range_text.split(":", 1)
        elif "-" in range_text:
            left, right = range_text.split("-", 1)
        else:
            raise ValueError(f"Invalid FOI band spec: {spec!r}")
        bands.append(FOIBand(name, int(left), int(right)))
    if not bands:
        raise ValueError("At least one valid FOI band is required.")
    return tuple(bands)


def infer_channel_layout(
    measurement_list: np.ndarray,
    *,
    threshold: float = 15.0,
    index_base: int = 1,
) -> tuple[list[int], list[int], dict[int, int]]:
    """Infer short channels, long channels, and channel source ids.

    This mirrors the MATLAB scripts: the first wavelength rows define channels,
    column 2 marks short channels when it is above ``threshold``, and column 1
    gives the source id used to match short-channel pairs to regular pairs.
    """

    meas = np.asarray(measurement_list, dtype=float)
    if meas.ndim != 2 or meas.shape[1] < 2:
        raise ValueError("measurement_list must be a 2D array with at least two columns.")
    channel_count = meas.shape[0] // 2
    rows = meas[:channel_count]
    short = np.flatnonzero(rows[:, 1] > float(threshold)) + int(index_base)
    long = np.flatnonzero(rows[:, 1] <= float(threshold)) + int(index_base)
    sources = {
        int(channel_index + int(index_base)): int(rows[channel_index, 0])
        for channel_index in range(channel_count)
    }
    return short.astype(int).tolist(), long.astype(int).tolist(), sources


def load_records_from_json(path: str | Path) -> list[CoherenceRecord]:
    """Load backend/Python result records from a JSON file."""

    json_path = Path(path)
    with json_path.open("r", encoding="utf-8") as file:
        payload = json.load(file)
    return records_from_payload(payload, source_name=json_path.stem)


def records_from_payload(payload: Any, *, source_name: str = "input") -> list[CoherenceRecord]:
    """Normalize records from a backend result payload or a plain record list."""

    records: list[CoherenceRecord] = []
    for raw_record, group_name in _iter_payload_records(payload):
        records.append(_record_from_mapping(raw_record, source_name=source_name, group_name=group_name))
    return records


def run_foi_analysis_from_records(
    records: Sequence[CoherenceRecord | Mapping[str, Any]],
    *,
    short_channels: Sequence[int],
    long_channels: Sequence[int],
    channel_sources: Mapping[int, int] | None = None,
    measure: str = "IBC",
    alpha: float = 0.05,
    correction: str = "bonferroni",
    tail: str = "right",
    foi_bands: Sequence[FOIBand] = DEFAULT_MANUSCRIPT_FOI_BANDS,
    n_permutations: int = 0,
    sample_sizes: Sequence[int] | None = None,
    channel_exclusion_percentages: Sequence[float] | None = None,
    stability_threshold: float = 0.95,
    seed: int | None = None,
) -> FOIAnalysisResult:
    """Run the full FOI analysis from long-form coherence records."""

    normalized = [
        record if isinstance(record, CoherenceRecord) else _record_from_mapping(record, source_name="records")
        for record in records
    ]
    observations = regular_short_delta_observations(
        normalized,
        short_channels=short_channels,
        long_channels=long_channels,
        channel_sources=channel_sources,
        measure=measure,
    )
    return analyze_delta_observations(
        observations,
        alpha=alpha,
        correction=correction,
        tail=tail,
        foi_bands=foi_bands,
        n_permutations=n_permutations,
        sample_sizes=sample_sizes,
        channel_exclusion_percentages=channel_exclusion_percentages,
        stability_threshold=stability_threshold,
        seed=seed,
    )


def regular_short_delta_observations(
    records: Sequence[CoherenceRecord],
    *,
    short_channels: Sequence[int],
    long_channels: Sequence[int],
    channel_sources: Mapping[int, int] | None = None,
    measure: str = "IBC",
) -> list[DeltaObservation]:
    """Build regular-minus-short matrices matching the MATLAB FOI logic."""

    selected_measure = str(measure).upper()
    short = tuple(int(ch) for ch in short_channels)
    long = tuple(int(ch) for ch in long_channels)
    if not short or not long:
        raise ValueError("Both short_channels and long_channels are required.")

    records_by_observation: dict[tuple[str, str], list[CoherenceRecord]] = {}
    for record in records:
        if str(record.measure).upper() != selected_measure:
            continue
        records_by_observation.setdefault((record.unit_id, record.condition), []).append(record)

    observations: list[DeltaObservation] = []
    for (unit_id, condition), group_records in records_by_observation.items():
        if not group_records:
            continue
        frequency = np.asarray(group_records[0].frequency, dtype=float)
        if frequency.size == 0:
            continue

        values_by_pair: dict[tuple[int, int], np.ndarray] = {}
        for record in group_records:
            values_by_pair[record.channel_pair] = _interpolate_to_frequency(
                record.frequency,
                record.coherence,
                frequency,
            )

        contrasts = _build_channel_contrasts(short, long, channel_sources)
        delta_columns: list[np.ndarray] = []
        kept_contrasts: list[ChannelContrast] = []
        for contrast in contrasts:
            short_values = values_by_pair.get(contrast.short_pair)
            long_values = values_by_pair.get(contrast.long_pair)
            if short_values is None or long_values is None:
                continue
            delta = long_values - short_values
            if np.all(~np.isfinite(delta)):
                continue
            delta_columns.append(delta)
            kept_contrasts.append(contrast)

        if delta_columns:
            observations.append(
                DeltaObservation(
                    unit_id=unit_id,
                    condition=condition,
                    frequency=frequency,
                    delta=np.column_stack(delta_columns),
                    contrasts=tuple(kept_contrasts),
                )
            )
    return observations


def analyze_delta_observations(
    observations: Sequence[DeltaObservation],
    *,
    alpha: float = 0.05,
    correction: str = "bonferroni",
    tail: str = "right",
    foi_bands: Sequence[FOIBand] = DEFAULT_MANUSCRIPT_FOI_BANDS,
    n_permutations: int = 0,
    sample_sizes: Sequence[int] | None = None,
    channel_exclusion_percentages: Sequence[float] | None = None,
    stability_threshold: float = 0.95,
    seed: int | None = None,
) -> FOIAnalysisResult:
    """Run t-tests, FWER correction, and optional permutation stability."""

    if not observations:
        raise ValueError("No regular-minus-short delta observations were available.")

    frequency = np.asarray(observations[0].frequency, dtype=float)
    values = _concatenate_deltas(observations)
    p_values = one_sample_p_values(values, tail=tail)
    p_adjusted = adjust_p_values(p_values, correction=correction)
    significant = np.isfinite(p_adjusted) & (p_adjusted < float(alpha))

    pp_stats: np.ndarray | None = None
    index_sum: np.ndarray | None = None
    sizes: tuple[int, ...] = ()
    exclusion_percentages: tuple[float, ...] = ()
    if int(n_permutations) > 0:
        pp_stats, index_sum, sizes, exclusion_percentages = permutation_stability(
            observations,
            alpha=alpha,
            correction=correction,
            tail=tail,
            foi_bands=foi_bands,
            n_permutations=n_permutations,
            sample_sizes=sample_sizes,
            channel_exclusion_percentages=channel_exclusion_percentages,
            stability_threshold=stability_threshold,
            seed=seed,
        )

    return FOIAnalysisResult(
        frequency=frequency,
        p_values=p_values,
        p_adjusted=p_adjusted,
        significant=significant,
        alpha=float(alpha),
        correction=correction,
        tail=tail,
        observation_count=len(observations),
        unit_count=len({observation.unit_id for observation in observations}),
        contrast_count=int(values.shape[1]),
        foi_bands=tuple(_summarize_foi_bands(foi_bands, frequency, p_adjusted, significant)),
        detected_bands=tuple(_detected_bands(frequency, significant)),
        pp_stats=pp_stats,
        index_sum=index_sum,
        sample_sizes=sizes,
        channel_exclusion_percentages=exclusion_percentages,
        stability_threshold=float(stability_threshold),
    )


def one_sample_p_values(values: np.ndarray, *, tail: str = "right") -> np.ndarray:
    """One-sample t-test against zero for each frequency row."""

    arr = np.asarray(values, dtype=float)
    if arr.ndim != 2:
        raise ValueError("values must be shaped frequency x observations.")
    tail_key = str(tail).lower()
    if tail_key not in {"right", "left", "two-sided", "two_sided"}:
        raise ValueError("tail must be right, left, or two-sided.")

    p_values = np.full(arr.shape[0], np.nan, dtype=float)
    for row_index in range(arr.shape[0]):
        row = arr[row_index]
        row = row[np.isfinite(row)]
        if row.size < 2:
            continue
        if np.nanstd(row) == 0:
            mean_value = float(np.nanmean(row))
            if mean_value == 0:
                p_values[row_index] = 1.0
            elif tail_key == "right":
                p_values[row_index] = 0.0 if mean_value > 0 else 1.0
            elif tail_key == "left":
                p_values[row_index] = 0.0 if mean_value < 0 else 1.0
            else:
                p_values[row_index] = 0.0
            continue

        if _scipy_stats is not None:
            statistic, p_two = _scipy_stats.ttest_1samp(row, 0.0, nan_policy="omit")
            statistic = float(statistic)
            p_two = float(p_two)
        else:  # pragma: no cover - fallback for minimal deployments.
            statistic, p_two = _ttest_1samp_normal_approx(row)

        if not math.isfinite(p_two):
            continue
        if tail_key == "right":
            p_values[row_index] = p_two / 2.0 if statistic >= 0 else 1.0 - p_two / 2.0
        elif tail_key == "left":
            p_values[row_index] = p_two / 2.0 if statistic <= 0 else 1.0 - p_two / 2.0
        else:
            p_values[row_index] = p_two
    return np.clip(p_values, 0.0, 1.0)


def adjust_p_values(p_values: np.ndarray, *, correction: str = "bonferroni") -> np.ndarray:
    """Apply a family-wise correction across frequencies."""

    p_arr = np.asarray(p_values, dtype=float)
    adjusted = np.full(p_arr.shape, np.nan, dtype=float)
    finite = np.isfinite(p_arr)
    if not finite.any():
        return adjusted
    correction_key = str(correction).lower()
    if correction_key in {"none", "raw"}:
        adjusted[finite] = p_arr[finite]
    elif correction_key in {"bonferroni", "fwer", "fwer_bonf"}:
        adjusted[finite] = np.minimum(p_arr[finite] * int(finite.sum()), 1.0)
    else:
        raise ValueError(f"Unsupported p-value correction: {correction!r}")
    return adjusted


def permutation_stability(
    observations: Sequence[DeltaObservation],
    *,
    alpha: float = 0.05,
    correction: str = "bonferroni",
    tail: str = "right",
    foi_bands: Sequence[FOIBand] = DEFAULT_MANUSCRIPT_FOI_BANDS,
    n_permutations: int = 500,
    sample_sizes: Sequence[int] | None = None,
    channel_exclusion_percentages: Sequence[float] | None = None,
    stability_threshold: float = 0.95,
    seed: int | None = None,
) -> tuple[np.ndarray, np.ndarray, tuple[int, ...], tuple[float, ...]]:
    """Estimate how often each frequency survives correction after sampling.

    The MATLAB script repeats random dyad sampling for each sample size and
    channel-exclusion setting, then stores the fraction of permutations where
    each frequency is significant. This Python version currently performs the
    sampling dimension. Channel-exclusion percentages are retained as output
    coordinates; when SCI quality scores are not supplied upstream, no channel
    columns are removed.
    """

    obs = list(observations)
    if not obs:
        raise ValueError("observations cannot be empty.")
    units = sorted({observation.unit_id for observation in obs})
    if sample_sizes is None:
        sample_sizes = _default_sample_sizes(len(units))
    sizes = tuple(int(size) for size in sample_sizes)
    if any(size <= 0 or size > len(units) for size in sizes):
        raise ValueError("sample_sizes must be between 1 and the number of units.")
    exclusions = tuple(float(value) for value in (channel_exclusion_percentages or [0.0]))

    rng = np.random.default_rng(seed)
    frequency_count = int(obs[0].frequency.size)
    pp_stats = np.full((frequency_count, len(exclusions), len(sizes)), np.nan, dtype=float)
    by_unit = {unit: [item for item in obs if item.unit_id == unit] for unit in units}

    for size_index, sample_size in enumerate(sizes):
        for exclusion_index, _percent in enumerate(exclusions):
            hits = np.zeros(frequency_count, dtype=float)
            for _ in range(int(n_permutations)):
                selected_units = rng.choice(units, size=sample_size, replace=False)
                selected_observations = [
                    observation
                    for unit in selected_units
                    for observation in by_unit[str(unit)]
                ]
                values = _concatenate_deltas(selected_observations)
                p_values = one_sample_p_values(values, tail=tail)
                p_adjusted = adjust_p_values(p_values, correction=correction)
                hits += np.isfinite(p_adjusted) & (p_adjusted < float(alpha))
            pp_stats[:, exclusion_index, size_index] = hits / float(n_permutations)

    index_sum = index_sum_from_pp_stats(
        pp_stats,
        foi_bands=foi_bands,
        stability_threshold=stability_threshold,
    )
    return pp_stats, index_sum, sizes, exclusions


def index_sum_from_pp_stats(
    pp_stats: np.ndarray,
    *,
    foi_bands: Sequence[FOIBand] = DEFAULT_MANUSCRIPT_FOI_BANDS,
    stability_threshold: float = 0.95,
) -> np.ndarray:
    """Return MATLAB-like IndexSum shaped sample x exclusion x FOI."""

    stats = np.asarray(pp_stats, dtype=float)
    if stats.ndim != 3:
        raise ValueError("pp_stats must be shaped frequency x exclusion x sample.")
    output = np.full((stats.shape[2], stats.shape[1], len(foi_bands)), np.nan, dtype=float)
    for band_index, band in enumerate(foi_bands):
        freq_indices = band.indices(stats.shape[0], index_base=1)
        if freq_indices.size == 0:
            continue
        band_stats = stats[freq_indices, :, :]
        output[:, :, band_index] = np.mean(
            band_stats >= float(stability_threshold),
            axis=0,
        ).T
    return output


def export_foi_excel(result: FOIAnalysisResult, path: str | Path) -> None:
    """Write FOI statistics to an Excel workbook."""

    try:
        from openpyxl import Workbook
    except Exception as exc:  # pragma: no cover
        raise RuntimeError("Excel export requires openpyxl to be installed.") from exc

    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    workbook = Workbook()
    summary = workbook.active
    summary.title = "Summary"
    summary.append(["metric", "value"])
    for key, value in result.to_dict(include_arrays=False).items():
        if key in {"foiBands", "detectedBands"}:
            continue
        summary.append([key, _excel_value(value)])

    freq_sheet = workbook.create_sheet("FrequencyStats")
    freq_sheet.append(["index", "frequency_hz", "p_value", "p_adjusted", "significant"])
    for index, frequency in enumerate(result.frequency, start=1):
        freq_sheet.append(
            [
                index,
                _excel_value(frequency),
                _excel_value(result.p_values[index - 1]),
                _excel_value(result.p_adjusted[index - 1]),
                bool(result.significant[index - 1]),
            ]
        )

    bands_sheet = workbook.create_sheet("FOIBands")
    band_headers = [
        "name",
        "startIndex",
        "endIndex",
        "frequencyMinHz",
        "frequencyMaxHz",
        "binCount",
        "significantBinCount",
        "significantFraction",
        "minAdjustedP",
    ]
    bands_sheet.append(band_headers)
    for band in result.foi_bands:
        bands_sheet.append([_excel_value(band.get(header)) for header in band_headers])

    detected_sheet = workbook.create_sheet("DetectedBands")
    detected_sheet.append(["startIndex", "endIndex", "frequencyMinHz", "frequencyMaxHz", "binCount"])
    for band in result.detected_bands:
        detected_sheet.append(
            [
                _excel_value(band.get("startIndex")),
                _excel_value(band.get("endIndex")),
                _excel_value(band.get("frequencyMinHz")),
                _excel_value(band.get("frequencyMaxHz")),
                _excel_value(band.get("binCount")),
            ]
        )

    if result.index_sum is not None:
        index_sheet = workbook.create_sheet("IndexSum")
        index_sheet.append(["sampleSize", "channelExclusionPercent", "foiBand", "indexSum"])
        for sample_index, sample_size in enumerate(result.sample_sizes):
            for exclusion_index, exclusion in enumerate(result.channel_exclusion_percentages):
                for band_index, band in enumerate(result.foi_bands):
                    index_sheet.append(
                        [
                            sample_size,
                            exclusion,
                            band["name"],
                            _excel_value(result.index_sum[sample_index, exclusion_index, band_index]),
                        ]
                    )

    if result.pp_stats is not None:
        pp_sheet = workbook.create_sheet("PPStats")
        pp_sheet.append(
            ["frequencyIndex", "frequencyHz", "channelExclusionPercent", "sampleSize", "significantProbability"]
        )
        for freq_index, frequency in enumerate(result.frequency, start=1):
            for exclusion_index, exclusion in enumerate(result.channel_exclusion_percentages):
                for sample_index, sample_size in enumerate(result.sample_sizes):
                    pp_sheet.append(
                        [
                            freq_index,
                            _excel_value(frequency),
                            exclusion,
                            sample_size,
                            _excel_value(result.pp_stats[freq_index - 1, exclusion_index, sample_index]),
                        ]
                    )

    workbook.save(output_path)


def _iter_payload_records(payload: Any) -> Iterable[tuple[Mapping[str, Any], str | None]]:
    if isinstance(payload, list):
        for record in payload:
            if isinstance(record, Mapping):
                yield record, None
        return
    if not isinstance(payload, Mapping):
        raise ValueError("FOI input payload must be an object or a list of records.")
    if isinstance(payload.get("records"), list):
        for record in payload["records"]:
            if isinstance(record, Mapping):
                yield record, None
    for group in payload.get("groups") or []:
        if not isinstance(group, Mapping):
            continue
        group_name = str(group.get("groupName") or group.get("name") or "group")
        for record in group.get("records") or []:
            if isinstance(record, Mapping):
                yield record, group_name


def _record_from_mapping(
    record: Mapping[str, Any],
    *,
    source_name: str,
    group_name: str | None = None,
) -> CoherenceRecord:
    subject_pair = _string_pair(record.get("subjectPair", record.get("subject_pair", ("1", "2"))))
    condition = str(record.get("condition", "1"))
    unit_id = str(record.get("unitId") or record.get("unit_id") or _unit_id(source_name, group_name, subject_pair))
    channel_pair = _int_pair(record.get("channelPair", record.get("channel_pair")))
    frequency = np.asarray(record.get("frequency", record.get("frequencies", [])), dtype=float).reshape(-1)
    coherence = np.asarray(record.get("coherence", record.get("values", [])), dtype=float).reshape(-1)
    if frequency.size != coherence.size:
        raise ValueError("Record frequency and coherence arrays must have the same length.")
    return CoherenceRecord(
        unit_id=unit_id,
        condition=condition,
        subject_pair=subject_pair,
        channel_pair=channel_pair,
        frequency=frequency,
        coherence=coherence,
        measure=str(record.get("measure", "IBC")),
    )


def _unit_id(source_name: str, group_name: str | None, subject_pair: tuple[str, str]) -> str:
    pieces = [str(source_name)]
    if group_name:
        pieces.append(str(group_name))
    pieces.append(f"pair_{subject_pair[0]}_{subject_pair[1]}")
    return ":".join(pieces)


def _int_pair(value: Any) -> tuple[int, int]:
    if value is None:
        raise ValueError("Record is missing channelPair/channel_pair.")
    left, right = value
    return int(left), int(right)


def _string_pair(value: Any) -> tuple[str, str]:
    left, right = value
    return str(left), str(right)


def _build_channel_contrasts(
    short_channels: Sequence[int],
    long_channels: Sequence[int],
    channel_sources: Mapping[int, int] | None,
) -> list[ChannelContrast]:
    contrasts: list[ChannelContrast] = []
    long = tuple(int(ch) for ch in long_channels)
    if channel_sources is None:
        for short1 in short_channels:
            for short2 in short_channels:
                for long1 in long:
                    for long2 in long:
                        contrasts.append(ChannelContrast((int(short1), int(short2)), (long1, long2)))
        return contrasts

    sources = {int(channel): int(source) for channel, source in channel_sources.items()}
    for short1 in short_channels:
        for short2 in short_channels:
            source1 = sources.get(int(short1))
            source2 = sources.get(int(short2))
            if source1 is None or source2 is None:
                continue
            matched1 = [channel for channel in long if sources.get(channel) == source1]
            matched2 = [channel for channel in long if sources.get(channel) == source2]
            for long1 in matched1:
                for long2 in matched2:
                    contrasts.append(ChannelContrast((int(short1), int(short2)), (long1, long2)))
    return contrasts


def _interpolate_to_frequency(
    frequency: np.ndarray,
    values: np.ndarray,
    reference_frequency: np.ndarray,
) -> np.ndarray:
    freq = np.asarray(frequency, dtype=float).reshape(-1)
    vals = np.asarray(values, dtype=float).reshape(-1)
    ref = np.asarray(reference_frequency, dtype=float).reshape(-1)
    if freq.size == ref.size and np.allclose(freq, ref, equal_nan=True):
        return vals.astype(float)
    finite = np.isfinite(freq) & np.isfinite(vals)
    if finite.sum() < 2:
        return np.full(ref.shape, np.nan, dtype=float)
    freq_finite = freq[finite]
    vals_finite = vals[finite]
    order = np.argsort(freq_finite)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        return np.interp(ref, freq_finite[order], vals_finite[order], left=np.nan, right=np.nan)


def _concatenate_deltas(observations: Sequence[DeltaObservation]) -> np.ndarray:
    arrays: list[np.ndarray] = []
    frequency = np.asarray(observations[0].frequency, dtype=float)
    for observation in observations:
        if observation.delta.size == 0:
            continue
        if not np.allclose(observation.frequency, frequency, equal_nan=True):
            remapped = np.vstack(
                [
                    _interpolate_to_frequency(observation.frequency, observation.delta[:, column], frequency)
                    for column in range(observation.delta.shape[1])
                ]
            ).T
            arrays.append(remapped)
        else:
            arrays.append(observation.delta)
    if not arrays:
        raise ValueError("No finite delta columns were available.")
    return np.concatenate(arrays, axis=1)


def _summarize_foi_bands(
    bands: Sequence[FOIBand],
    frequency: np.ndarray,
    p_adjusted: np.ndarray,
    significant: np.ndarray,
) -> list[dict[str, Any]]:
    summaries: list[dict[str, Any]] = []
    for band in bands:
        indices = band.indices(frequency.size, index_base=1)
        if indices.size:
            freq_slice = frequency[indices]
            p_slice = p_adjusted[indices]
            significant_slice = significant[indices]
            min_p = float(np.nanmin(p_slice)) if np.isfinite(p_slice).any() else math.nan
            significant_count = int(np.sum(significant_slice))
        else:
            freq_slice = np.array([], dtype=float)
            min_p = math.nan
            significant_count = 0
        summaries.append(
            {
                "name": band.name,
                "startIndex": int(band.start_index),
                "endIndex": int(band.end_index),
                "frequencyMinHz": _finite_min(freq_slice),
                "frequencyMaxHz": _finite_max(freq_slice),
                "binCount": int(indices.size),
                "significantBinCount": significant_count,
                "significantFraction": None if indices.size == 0 else significant_count / float(indices.size),
                "minAdjustedP": None if not math.isfinite(min_p) else min_p,
            }
        )
    return summaries


def _detected_bands(frequency: np.ndarray, significant: np.ndarray) -> list[dict[str, Any]]:
    detected: list[dict[str, Any]] = []
    start: int | None = None
    flags = np.asarray(significant, dtype=bool)
    for zero_index, flag in enumerate(flags):
        if flag and start is None:
            start = zero_index
        if start is not None and (not flag or zero_index == len(flags) - 1):
            end = zero_index if flag and zero_index == len(flags) - 1 else zero_index - 1
            freq_slice = frequency[start : end + 1]
            detected.append(
                {
                    "startIndex": start + 1,
                    "endIndex": end + 1,
                    "frequencyMinHz": _finite_min(freq_slice),
                    "frequencyMaxHz": _finite_max(freq_slice),
                    "binCount": end - start + 1,
                }
            )
            start = None
    return detected


def _default_sample_sizes(unit_count: int) -> tuple[int, ...]:
    if unit_count <= 0:
        return ()
    if unit_count == 1:
        return (1,)
    upper = min(unit_count, 40)
    sizes = tuple(range(2, upper + 1, 2))
    return sizes or (unit_count,)


def _ttest_1samp_normal_approx(row: np.ndarray) -> tuple[float, float]:
    mean = float(np.nanmean(row))
    se = float(np.nanstd(row, ddof=1) / math.sqrt(row.size))
    if se == 0:
        return math.inf if mean > 0 else -math.inf, 0.0
    statistic = mean / se
    p_two = math.erfc(abs(statistic) / math.sqrt(2.0))
    return statistic, p_two


def _finite_min(values: np.ndarray) -> float | None:
    arr = np.asarray(values, dtype=float)
    finite = arr[np.isfinite(arr)]
    return None if finite.size == 0 else float(np.min(finite))


def _finite_max(values: np.ndarray) -> float | None:
    arr = np.asarray(values, dtype=float)
    finite = arr[np.isfinite(arr)]
    return None if finite.size == 0 else float(np.max(finite))


def _json_array(value: np.ndarray) -> Any:
    arr = np.asarray(value)
    if arr.ndim == 0:
        return _json_value(arr.item())
    return [_json_array(item) for item in arr]


def _json_value(value: Any) -> Any:
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, (np.integer, int)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        number = float(value)
        return number if math.isfinite(number) else None
    return value


def _excel_value(value: Any) -> Any:
    if isinstance(value, (list, tuple, dict)):
        return json.dumps(value, ensure_ascii=False)
    return _json_value(value)
