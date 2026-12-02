from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import h5py
import numpy as np

from fhsf.foi import records_from_payload, run_foi_analysis_from_records
from fhsf.ibc import compute_ibc_channel_level
from main import parse_connections, parse_indices
from pipeline import DEFAULTS, ROOT, analyze, discover_groups, json_safe, load_input, validate_config


def fixture(path: Path, seed=1, *, fs=7.8125, samples=256, short=True, homer=False):
    """Synthetic test data only; never sourced from participant recordings."""
    rng = np.random.default_rng(seed)
    t = np.arange(samples) / fs
    d = 1000 + 20 * np.sin(2 * np.pi * t[:, None] * np.array([0.07, 0.12, 0.07, 0.12])) + rng.normal(size=(samples, 4))
    detector = 16 if short else 2
    meas = np.array([[1, 1, 1, 1], [1, detector, 1, 1], [1, 1, 1, 2], [1, detector, 1, 2]])
    with h5py.File(path, 'w') as file:
        group = file.create_group('Homer') if homer else file
        group['d'] = d.T
        group['t'] = t[None, :]
        group['s'] = np.zeros((1, samples))
        sd = group.create_group('SD')
        sd['MeasList'] = meas.T
        sd['Lambda'] = np.array([[760, 850]])
        if homer:
            group['conc'] = rng.normal(size=(samples, 3, 2)).transpose()


class PipelineTests(unittest.TestCase):
    def setUp(self):
        scratch = (ROOT / '.runtime' / 'tests').resolve()
        scratch.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=scratch)
        self.folder = Path(self.temp.name).resolve()
        assert self.folder.is_relative_to(scratch)
        self.input = self.folder / 'input'
        self.output = self.folder / 'output'
        self.input.mkdir()
        fixture(self.input / 'A.nirs', 1)
        fixture(self.input / 'B.nirs', 2)

    def tearDown(self):
        self.temp.cleanup()

    def config(self, **kwargs):
        return {**DEFAULTS, 'groups': discover_groups(self.input), 'permutations': 3, **kwargs}

    def test_full_pipeline_matches_direct_library_and_preserves_input(self):
        before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.input.iterdir()}
        config = self.config()
        path = analyze(config, self.input, self.output, lambda _: None)
        result = json.loads(path.read_text(encoding='utf-8'), parse_constant=lambda x: self.fail(f'Non-JSON constant {x}'))
        self.assertEqual(result['status'], 'finished')
        self.assertEqual(result['totalRecordCount'], 4)
        self.assertEqual(result['foi']['status'], 'finished')
        homers = [load_input(self.input / name, 7) for name in ['A.nirs', 'B.nirs']]
        cells = np.array([[{'conc': h.conc, 't': h.t}] for h in homers], dtype=object)
        records = compute_ibc_channel_level(cells, channels=[1, 2], subject_pairs=[(1, 2)],
                    mrs=1, index_base=1, dt=1/homers[0].fs, freq_range=(0.0099, 2.01), use_cache=False)
        for actual, expected in zip(result['groups'][0]['records'], records):
            np.testing.assert_array_equal(actual['frequency'], expected.frequency)
            np.testing.assert_array_equal(actual['coherence'], expected.coherence)
        foi = run_foi_analysis_from_records(records_from_payload(result, source_name=result['runId']),
                    short_channels=[2], long_channels=[1], channel_sources={1: 1, 2: 1}, n_permutations=3, seed=42)
        self.assertEqual(result['foi'], {'status': 'finished', **json_safe(foi.to_dict())})
        after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.input.iterdir()}
        self.assertEqual(before, after)

    def test_missing_short_channels_has_error_json_and_retains_ibc(self):
        with self.assertRaisesRegex(ValueError, 'FOI requires'):
            analyze(self.config(channels=[1]), self.input, self.output, lambda _: None)
        result = json.loads(next(self.output.glob('result_*.json')).read_text())
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(result['totalRecordCount'], 1)
        self.assertIn('FOI requires', result['error'])

    def test_macos_pipeline_uses_original_library(self):
        with patch('pipeline.sys.platform', 'darwin'), \
                patch('pipeline.compute_compact_ibc', side_effect=AssertionError('Mac must use original path')):
            path = analyze(self.config(), self.input, self.output, lambda _: None)
        result = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(result['status'], 'finished')
        self.assertEqual(result['groups'][0]['execution']['engine'], 'reference')
        self.assertFalse(result['groups'][0]['execution']['use_cache'])

    def test_later_group_failure_preserves_completed_group_and_count(self):
        group = self.input / 'broken_group'
        group.mkdir()
        (group / 'C.nirs').write_bytes(b'bad format')
        fixture(group / 'D.nirs')
        with self.assertRaisesRegex(ValueError, 'v7.3/HDF5'):
            analyze(self.config(), self.input, self.output, lambda _: None)
        result = json.loads(next(self.output.glob('result_*.json')).read_text())
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(len(result['groups']), 1)
        self.assertEqual(result['totalRecordCount'], 4)

    def test_incompatible_foi_grids_preserve_all_ibc(self):
        group = self.input / 'longer_group'
        group.mkdir()
        fixture(group / 'C.nirs', samples=512)
        fixture(group / 'D.nirs', samples=512)
        with self.assertRaisesRegex(ValueError, 'frequency arrays of matching lengths'):
            analyze(self.config(), self.input, self.output, lambda _: None)
        result = json.loads(next(self.output.glob('result_*.json')).read_text())
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(result['totalRecordCount'], 8)

    def test_ibc_only_and_unique_output_names(self):
        first = analyze(self.config(foi=False, channels=[1]), self.input, self.output, lambda _: None)
        second = analyze(self.config(foi=False, channels=[1]), self.input, self.output, lambda _: None)
        self.assertNotEqual(first, second)
        self.assertEqual(json.loads(first.read_text())['foi']['status'], 'disabled')

    def test_rejects_mismatched_sampling(self):
        fixture(self.input / 'B.nirs', 2, fs=8)
        with self.assertRaisesRegex(ValueError, 'same sampling rate'):
            analyze(self.config(), self.input, self.output, lambda _: None)

    def test_rejects_out_of_range_channel(self):
        with self.assertRaisesRegex(ValueError, 'exceeds'):
            analyze(self.config(channels=[9]), self.input, self.output, lambda _: None)

    def test_rejects_path_escape_and_duplicate_files(self):
        config = self.config()
        config['groups'][0]['files'][0] = '../outside.nirs'
        with self.assertRaises(ValueError):
            validate_config(config, self.input)
        config['groups'][0]['files'] = ['A.nirs', 'A.nirs']
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            validate_config(config, self.input)

    def test_nested_groups_and_order(self):
        (self.input / 'group_b').mkdir()
        fixture(self.input / 'group_b' / 'D.nirs')
        fixture(self.input / 'group_b' / 'C.nirs')
        groups = discover_groups(self.input)
        self.assertEqual(groups[1]['files'], ['group_b/C.nirs', 'group_b/D.nirs'])
        result = json.loads(analyze(self.config(), self.input, self.output, lambda _: None).read_text())
        self.assertEqual(len(result['groups']), 2)
        self.assertEqual(result['foi']['unitCount'], 2)

    def test_preprocessed_mat_and_format_error(self):
        path = self.input / 'preprocessed.mat'
        fixture(path, homer=True)
        self.assertEqual(load_input(path, 7).conc.shape, (256, 3, 2))
        path.write_bytes(b'not an HDF5 file')
        with self.assertRaisesRegex(ValueError, 'v7.3/HDF5'):
            load_input(path, 7)

    def test_parameters_and_prompt_parsers(self):
        self.assertEqual(parse_indices('1-3,5'), [1, 2, 3, 5])
        self.assertEqual(parse_connections('1-2,2-1,1-3'), [[1, 2], [1, 3]])
        for text in ['0', '-1', '3-1', 'NaN']:
            with self.assertRaises(ValueError):
                parse_indices(text)
        for kwargs in [{'age': float('nan')}, {'mrs': 4}, {'minFreq': 3}, {'connections': [[1, 3]]}, {'seed': -1}, {'unknown': 1}]:
            with self.assertRaises(ValueError):
                validate_config(self.config(**kwargs), self.input)

    def test_vendor_hashes_are_unchanged(self):
        manifest = json.loads((ROOT / 'ALGORITHM_SOURCE.json').read_text(encoding='utf-8-sig'))
        for entry in manifest['files']:
            self.assertEqual(hashlib.sha256((ROOT / entry['file']).read_bytes()).hexdigest(), entry['sha256'])


if __name__ == '__main__':
    unittest.main()
