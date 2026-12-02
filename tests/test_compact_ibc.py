import unittest
from unittest.mock import patch
import numpy as np

from compact_ibc import CompactSignal, SignalCache, compute_compact_ibc, _smooth_exact
from fhsf.ibc import compute_ibc_channel_level
from fhsf.wavelet import build_smooth_wavelet_plan, smooth_wavelet_with_plan


class CompactIBCTests(unittest.TestCase):
    def compare(self, lengths, channels, freq_range=(.0099, 2.01), trim=0, mrs=1):
        rng = np.random.default_rng(27)
        cells = np.array([[{'conc': rng.normal(size=(n,3,4)), 't': np.arange(n)/7.8125}]
                          for n in lengths], dtype=object)
        pairs = [(1,2),(1,3),(2,3)]
        expected = compute_ibc_channel_level(cells, channels=channels, subject_pairs=pairs,
            mrs=mrs, index_base=1, dt=1/7.8125, freq_range=freq_range, trim_seconds=trim, use_cache=False)
        for workers in (1,3):
            actual, settings = compute_compact_ibc(cells, channels=channels, subject_pairs=pairs,
                mrs=mrs, dt=1/7.8125, freq_range=freq_range, trim_seconds=trim,
                workers=workers, cache_mb=32)
            self.assertEqual(len(actual), len(expected))
            for a,b in zip(actual, expected):
                self.assertEqual((a.subject_pair,a.channel_pair,a.condition), (b.subject_pair,b.channel_pair,b.condition))
                np.testing.assert_array_equal(a.frequency,b.frequency)
                np.testing.assert_array_equal(a.coherence,b.coherence)
            self.assertLessEqual(settings['peakCachedMB'], 32)

    def test_reference_exact_with_smoothing_halo_and_threads(self):
        self.compare([96,96,96], [1,2,4])

    def test_different_lengths_trim_and_chromophore(self):
        self.compare([128,96,112], [1,3], trim=.3, mrs=2)

    def test_frequency_edges_and_narrow_band(self):
        self.compare([96,96,96], [2], freq_range=(.4,.5))
        self.compare([96,96,96], [2], freq_range=(.00001,20))

    def test_cache_evicts_without_changing_live_arrays(self):
        cache=SignalCache(400)
        def prepare():
            return CompactSignal(np.ones((2,5),complex),np.ones((2,5)))
        first=cache.get('a',prepare)
        second=cache.get('b',prepare)
        self.assertNotIn('a',cache.items)
        self.assertLessEqual(cache.size,400)
        self.assertEqual(first.wave.sum(),10)
        self.assertEqual(second.power.sum(),10)

    def test_macos_uses_original_smoother_without_approximate_tolerance(self):
        wave = np.random.default_rng(31).normal(size=(17, 129)).astype(complex)
        plan = build_smooth_wavelet_plan(.1, 1/12, .2*2**(np.arange(17)/12), 129)
        expected = smooth_wavelet_with_plan(wave, plan)
        with patch('compact_ibc.sys.platform', 'darwin'), patch('compact_ibc.convolve1d') as fast:
            np.testing.assert_array_equal(_smooth_exact(wave, plan), expected)
            fast.assert_not_called()

    def test_scale_convolution_accumulation_order_and_nonfinite_fallback(self):
        rng = np.random.default_rng(2026)
        for n_scales in (3,17,100):
            wave = rng.normal(size=(n_scales,129)) + 1j*rng.normal(size=(n_scales,129))
            plan = build_smooth_wavelet_plan(.1, 1/12, .2*2**(np.arange(n_scales)/12),129)
            np.testing.assert_array_equal(_smooth_exact(wave,plan),smooth_wavelet_with_plan(wave,plan))
            wave[0,0] = complex(float('nan'),0)
            np.testing.assert_array_equal(_smooth_exact(wave,plan),smooth_wavelet_with_plan(wave,plan))


if __name__ == '__main__':
    unittest.main()
