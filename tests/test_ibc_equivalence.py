import unittest
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fhsf.ibc import compute_ibc_channel_level


class _Cell:
    pass


def _make_group(seed: int = 20260617) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n_time = 72
    n_channels = 5

    cell1 = _Cell()
    cell2 = _Cell()
    cell3 = _Cell()

    cell1.conc = rng.normal(size=(n_time, 1, n_channels))
    cell2.conc = rng.normal(size=(n_time, 1, n_channels))
    cell3.conc = rng.normal(size=(n_time, 1, n_channels))
    time = np.arange(n_time, dtype=float) / 7.8125
    cell1.t = time
    cell2.t = time
    cell3.t = time

    return np.array([[cell1], [cell2], [cell3]], dtype=object)


def _assert_records_equal(test_case: unittest.TestCase, left, right) -> None:
    test_case.assertEqual(len(left), len(right))
    for left_record, right_record in zip(left, right):
        test_case.assertEqual(left_record.subject_pair, right_record.subject_pair)
        test_case.assertEqual(left_record.condition, right_record.condition)
        test_case.assertEqual(left_record.channel_pair, right_record.channel_pair)
        np.testing.assert_array_equal(left_record.frequency, right_record.frequency)
        np.testing.assert_array_equal(left_record.coherence, right_record.coherence)


class IBCEquivalenceTest(unittest.TestCase):
    def test_cached_batch_matches_uncached_reference_exactly(self) -> None:
        kwargs = dict(
            group=_make_group(),
            channels=[1, 2, 3, 4, 5],
            subject_pairs=[
                {"source": "Input_1", "target": "Input_2"},
                {"source": "Input_1", "target": "Input_3"},
            ],
            mrs=1,
            index_base=1,
            dt=1 / 7.8125,
            freq_range=(0.0099, 2.01),
        )
        uncached = compute_ibc_channel_level(**kwargs, use_cache=False)
        cached_single = compute_ibc_channel_level(
            **kwargs,
            use_cache=True,
            cache_memory_limit_mb=512,
            pair_chunk_size=1,
        )
        cached_batch = compute_ibc_channel_level(
            **kwargs,
            use_cache=True,
            cache_memory_limit_mb=512,
            pair_chunk_size=4,
        )

        _assert_records_equal(self, uncached, cached_single)
        _assert_records_equal(self, uncached, cached_batch)

    def test_parallel_units_match_sequential_cached_path_exactly(self) -> None:
        kwargs = dict(
            group=_make_group(seed=17),
            channels=[1, 2, 3, 4],
            subject_pairs=None,
            mrs=1,
            index_base=1,
            dt=1 / 7.8125,
            freq_range=(0.0099, 2.01),
            use_cache=True,
            cache_memory_limit_mb=512,
            pair_chunk_size=4,
        )
        sequential = compute_ibc_channel_level(**kwargs, parallel_workers=1)
        parallel = compute_ibc_channel_level(**kwargs, parallel_workers=2)

        _assert_records_equal(self, sequential, parallel)


if __name__ == "__main__":
    unittest.main()
