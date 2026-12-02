"""Local orchestration of the unchanged fHSF IBC/FOI algorithms."""
from __future__ import annotations

from datetime import datetime, timezone
import itertools
import json
import math
import os
import sys
from pathlib import Path
import time
from typing import Callable
from uuid import uuid4

import h5py
import numpy as np

from fhsf.foi import infer_channel_layout, records_from_payload, run_foi_analysis_from_records
from fhsf.ibc import compute_ibc_channel_level
from fhsf.io import load_homer, load_nirs
from fhsf.preprocessing import preprocess_nirs
from execution import cache_environment, execution_options
from compact_ibc import compute_compact_ibc

ROOT = Path(__file__).resolve().parent
DEFAULTS = {
    'age': 7.0, 'mrs': 1, 'channels': 'all', 'connections': 'all',
    'minFreq': 0.0099, 'maxFreq': 2.01, 'trimSeconds': 0.0,
    'foi': True, 'permutations': 500, 'seed': 42,
}


def discover_groups(input_dir: Path) -> list[dict]:
    """Direct files form one group; each immediate subdirectory forms another."""
    def files(folder):
        return sorted((p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in {'.nirs', '.mat'}), key=lambda p: p.name.casefold())
    groups = []
    folders = [input_dir] + sorted((p for p in input_dir.iterdir() if p.is_dir() and not p.name.startswith('.')), key=lambda p: p.name.casefold())
    for folder in folders:
        found = files(folder)
        if found:
            groups.append({'name': '(input root)' if folder == input_dir else folder.name,
                           'files': [p.relative_to(input_dir).as_posix() for p in found]})
    return groups


def _number(value, name, *, minimum=None, integer=False):
    if isinstance(value, bool):
        raise ValueError(f'{name} must be a number.')
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f'{name} must be a number.') from None
    if not math.isfinite(number) or (minimum is not None and number < minimum) or (integer and not number.is_integer()):
        raise ValueError(f'Invalid {name}: {value!r}')
    return int(number) if integer else number


def validate_config(config: dict, input_dir: Path) -> dict:
    if not isinstance(config, dict):
        raise ValueError('Configuration must be a JSON object.')
    unknown = set(config) - set(DEFAULTS) - {'groups'}
    if unknown:
        raise ValueError(f'Unknown configuration keys: {sorted(unknown)}')
    result = {**DEFAULTS, **config}
    groups = result.get('groups')
    if not isinstance(groups, list) or not groups:
        raise ValueError('No input groups. Put at least two .nirs/.mat files in input or one group subfolder.')
    result['groups'] = []
    names = set()
    input_dir = input_dir.resolve()
    for group in groups:
        if not isinstance(group, dict) or set(group) - {'name', 'files'}:
            raise ValueError('Each group must contain name and files only.')
        name, filenames = group.get('name'), group.get('files')
        if not isinstance(name, str) or not name.strip() or name in names:
            raise ValueError('Group names must be nonempty and unique.')
        names.add(name)
        if not isinstance(filenames, list) or len(filenames) < 2:
            raise ValueError(f'{name}: at least two input files are required.')
        resolved = []
        for filename in filenames:
            if not isinstance(filename, str) or Path(filename).is_absolute():
                raise ValueError('File paths must be relative to input/.')
            path = (input_dir / filename).resolve()
            if not path.is_relative_to(input_dir) or not path.is_file() or path.suffix.lower() not in {'.nirs', '.mat'}:
                raise ValueError(f'Invalid input file: {filename}')
            if path in resolved:
                raise ValueError(f'{name}: duplicate input file {filename}')
            resolved.append(path)
        result['groups'].append({'name': name, 'files': [p.relative_to(input_dir).as_posix() for p in resolved]})
    for field in ('age', 'trimSeconds'):
        result[field] = _number(result[field], field, minimum=0)
    for field in ('mrs', 'permutations', 'seed'):
        result[field] = _number(result[field], field, minimum=0, integer=True)
    if result['mrs'] not in (1, 2, 3):
        raise ValueError('mrs must be 1 (HbO), 2 (HbR) or 3 (HbT).')
    result['minFreq'] = _number(result['minFreq'], 'minFreq', minimum=0)
    result['maxFreq'] = _number(result['maxFreq'], 'maxFreq', minimum=0)
    if not 0 < result['minFreq'] < result['maxFreq']:
        raise ValueError('Require 0 < minFreq < maxFreq.')
    if not isinstance(result['foi'], bool):
        raise ValueError('foi must be true or false.')
    if result['channels'] != 'all':
        if not isinstance(result['channels'], list) or not result['channels']:
            raise ValueError('channels must be "all" or a nonempty integer list.')
        result['channels'] = sorted({_number(x, 'channel', minimum=1, integer=True) for x in result['channels']})
    if result['connections'] != 'all':
        if not isinstance(result['connections'], list) or not result['connections']:
            raise ValueError('connections must be "all" or a nonempty pair list.')
        pairs = []
        for pair in result['connections']:
            if not isinstance(pair, list) or len(pair) != 2:
                raise ValueError('Each connection must be [source, target], e.g. [1, 2].')
            pair = [_number(x, 'Input index', minimum=1, integer=True) for x in pair]
            if pair[0] == pair[1] or any(max(pair) > len(g['files']) for g in result['groups']):
                raise ValueError(f'Connection {pair} must refer to two distinct Inputs present in every group.')
            pair.sort()
            if pair not in pairs:
                pairs.append(pair)
        result['connections'] = pairs
    return result


def json_safe(value):
    if isinstance(value, np.ndarray):
        return json_safe(value.tolist())
    if isinstance(value, np.generic):
        return json_safe(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    return value


def write_json(path: Path, data) -> None:
    """Strict JSON (no NaN/Infinity), atomic replacement inside the output folder."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(json_safe(data), ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    temporary.replace(path)


def load_input(path: Path, age: float):
    if not h5py.is_hdf5(path):
        raise ValueError(f'{path.name}: expected MATLAB v7.3/HDF5 .nirs or .mat; older MAT formats and SNIRF are not supported.')
    with h5py.File(path, 'r') as stream:
        group = stream['Homer'] if 'Homer' in stream else stream
        preprocessed = 'conc' in group
        if not preprocessed and 'Homer' in stream:
            raise ValueError(f'{path.name}: Homer group has no preprocessed conc array.')
    return load_homer(path) if preprocessed else preprocess_nirs(load_nirs(path), age=age)


def _validate_homers(homers, channels, parameters):
    reference = homers[0]
    for h in homers:
        if h.conc is None or h.conc.ndim != 3 or h.conc.shape[0] < 4:
            raise ValueError('Each input needs a concentration array of shape time x 3 x channels, with at least 4 samples.')
        if parameters['mrs'] > h.conc.shape[1]:
            raise ValueError('Selected HbO/HbR/HbT component is absent.')
        if h.conc.shape[0] != len(h.t) or not np.all(np.isfinite(h.t)) or np.any(np.diff(h.t) <= 0):
            raise ValueError('Time must be finite, increasing and match the concentration length.')
        if not np.allclose(np.diff(h.t), 1 / h.fs, rtol=1e-3, atol=1e-7):
            raise ValueError('Irregular sampling is unsupported; resample and align files before analysis.')
        if not math.isclose(h.fs, reference.fs, rel_tol=1e-5):
            raise ValueError('Inputs in a group must have the same sampling rate. Automatic resampling is not performed.')
        if h.sd.meas_list.shape != reference.sd.meas_list.shape or not np.array_equal(h.sd.meas_list, reference.sd.meas_list):
            raise ValueError('Inputs in a group must share the same channel layout.')
        if len(h.sd.lambda_nm) != 2:
            raise ValueError('This pipeline requires two wavelengths.')
        if max(channels) > h.conc.shape[2]:
            raise ValueError(f'Selected channel exceeds input channel count ({h.conc.shape[2]}).')
        if parameters['maxFreq'] >= h.fs / 2:
            raise ValueError(f'maxFreq must be below Nyquist ({h.fs / 2:g} Hz).')
    shortest = min(h.conc.shape[0] for h in homers)
    if shortest - 2 * round(parameters['trimSeconds'] * reference.fs) < 4:
        raise ValueError('trimSeconds leaves fewer than four samples.')


def analyze(config: dict, input_dir: Path, output_dir: Path, progress: Callable[[str], None] = print) -> Path:
    """Compute all IBC records, then the same pooled FOI statistics as the web worker."""
    started = time.perf_counter()
    run_id = datetime.now().strftime('%Y%m%d_%H%M%S') + '_' + uuid4().hex[:8]
    output_file = output_dir / f'result_{run_id}.json'
    result = {'schemaVersion': 1, 'runId': run_id, 'status': 'running',
              'createdAt': datetime.now(timezone.utc).isoformat(), 'parameters': {},
              'groups': [], 'totalRecordCount': 0, 'warnings': [], 'foi': {'status': 'not_started'}}
    try:
        cfg = validate_config(config, input_dir)
        result['parameters'] = cfg
        result['algorithmSource'] = json.loads((ROOT / 'ALGORITHM_SOURCE.json').read_text(encoding='utf-8-sig'))
        all_layout = None
        for group in cfg['groups']:
            progress(f"[{group['name']}] Reading and preprocessing {len(group['files'])} inputs...")
            homers = [load_input(input_dir / name, cfg['age']) for name in group['files']]
            channels = list(range(1, homers[0].sd.channel_count + 1)) if cfg['channels'] == 'all' else cfg['channels']
            _validate_homers(homers, channels, cfg)
            if any(len(h.t) != len(homers[0].t) for h in homers):
                result['warnings'].append(f"{group['name']}: different recording lengths; each pair uses its shorter length.")
            layout = infer_channel_layout(homers[0].sd.meas_list, index_base=1)
            if cfg['foi'] and all_layout is not None and layout != all_layout:
                raise ValueError('FOI pooling requires matching short/long channel layouts across groups.')
            all_layout = layout
            pairs = list(itertools.combinations(range(1, len(homers) + 1), 2)) if cfg['connections'] == 'all' else cfg['connections']
            cells = np.array([[{'conc': h.conc, 'heart': h.heart, 't': h.t, 'SD': {'MeasList': h.sd.meas_list}}] for h in homers], dtype=object)
            progress(f"[{group['name']}] Computing {len(pairs)} connections x {len(channels)} x {len(channels)} channel pairs...")
            # Preserve the original library's array layout and reduction path on
            # macOS, where compact copies can change the last floating-point bit.
            if sys.platform == 'darwin' or os.environ.get('FNIRS_IBC_ENGINE', 'compact') == 'reference':
                execution = execution_options(cells, channels, pairs, cfg['mrs'], 1 / homers[0].fs)
                if sys.platform == 'darwin':
                    execution.update(use_cache=False, shared_cache=False, pair_chunk_size=1, parallel_workers=1)
                with cache_environment(execution['shared_cache']):
                    records = compute_ibc_channel_level(cells, channels=channels, subject_pairs=pairs,
                        mrs=cfg['mrs'], index_base=1, dt=1 / homers[0].fs,
                        freq_range=(cfg['minFreq'], cfg['maxFreq']), trim_seconds=cfg['trimSeconds'],
                        **{k: v for k, v in execution.items() if k != 'shared_cache'})
                execution['engine'] = 'reference'
            else:
                records, execution = compute_compact_ibc(cells, channels=channels, subject_pairs=pairs,
                    mrs=cfg['mrs'], dt=1 / homers[0].fs,
                    freq_range=(cfg['minFreq'], cfg['maxFreq']), trim_seconds=cfg['trimSeconds'],
                    progress=lambda message: progress(f"[{group['name']}] {message}"))
            if not records:
                raise ValueError(f"{group['name']}: no valid IBC records generated. Check signals, channels and frequency range.")
            expected = len(pairs) * len(channels) ** 2
            if len(records) != expected:
                result['warnings'].append(f"{group['name']}: {expected - len(records)} channel pairs produced no valid record.")
            group_result = {'groupName': group['name'], 'files': group['files'],
                'signals': [{'signalName': f'Input_{i}', 'fileName': Path(name).name, 'file': name}
                            for i, name in enumerate(group['files'], 1)],
                'samplingRate': homers[0].fs, 'connections': pairs, 'channels': channels, 'execution': execution,
                'shortChannels': layout[0], 'longChannels': layout[1], 'recordCount': len(records),
                'records': [{'subjectPair': r.subject_pair, 'condition': r.condition,
                    'channelPair': r.channel_pair, 'measure': r.measure,
                    'frequency': r.frequency.tolist(), 'coherence': r.coherence.tolist()} for r in records]}
            result['groups'].append(group_result)
            result['totalRecordCount'] += len(records)
            # Preserve successful groups if a later group/FOI stage fails or is interrupted.
            result['elapsedSeconds'] = round(time.perf_counter() - started, 3)
            write_json(output_file, result)
        if cfg['foi']:
            short, long, sources = all_layout
            if not (set(short) & set(channels)) or not (set(long) & set(channels)):
                raise ValueError('FOI requires selected short AND long channels. Rerun with suitable channels, or disable FOI for IBC-only results.')
            frequency_lengths = {len(record['frequency']) for group in result['groups'] for record in group['records']}
            if len(frequency_lengths) > 1:
                raise ValueError('FOI requires frequency arrays of matching lengths. Use consistent sampling rates and recording lengths, or disable FOI. Completed IBC records remain in this JSON.')
            progress(f"[FOI] Long-minus-short statistics and {cfg['permutations']} sampling repetitions...")
            foi = run_foi_analysis_from_records(records_from_payload(result, source_name=run_id),
                short_channels=short, long_channels=long, channel_sources=sources,
                measure='IBC', alpha=0.05, correction='bonferroni', tail='right',
                n_permutations=cfg['permutations'], seed=cfg['seed'], stability_threshold=0.95)
            result['foi'] = {'status': 'finished', **foi.to_dict(include_arrays=True)}
        else:
            result['foi'] = {'status': 'disabled'}
        result['status'] = 'finished'
    except (Exception, KeyboardInterrupt) as exc:
        result['status'] = 'cancelled' if isinstance(exc, KeyboardInterrupt) else 'failed'
        result['error'] = str(exc) or 'Interrupted by user.'
        if result['foi']['status'] == 'not_started':
            result['foi'] = {'status': 'not_completed'}
        raise
    finally:
        result['elapsedSeconds'] = round(time.perf_counter() - started, 3)
        result['finishedAt'] = datetime.now(timezone.utc).isoformat()
        write_json(output_file, result)
        progress(f'Result JSON: {output_file}')
    return output_file
