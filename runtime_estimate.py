"""Device-calibrated, approximate wall-time estimates; no analysis data is changed."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import itertools
import json
import math
import os
import platform
import statistics
import sys
import time

import h5py
import numpy as np

from compact_ibc import ENGINE_VERSION, _pair, _plans, _prepare
from fhsf.ibc import compute_channel_pair_coherence
from execution import available_memory_mb
from pipeline import validate_config, write_json


def device_info():
    cpu = platform.processor() or platform.machine()
    if os.name == 'nt':
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:
                cpu = winreg.QueryValueEx(key, 'ProcessorNameString')[0].strip()
        except OSError:
            pass
    info = {'cpu': cpu, 'logicalCores': os.cpu_count() or 1,
            'availableMemoryMB': available_memory_mb(), 'engine': 'CPU / float64'}
    info['executionEngine'] = 'reference-uncached' if sys.platform == 'darwin' else ENGINE_VERSION
    identity = [platform.node(), cpu, info['logicalCores'], platform.machine(), np.__version__, info['executionEngine']]
    info['deviceKey'] = hashlib.sha256(json.dumps(identity).encode()).hexdigest()[:20]
    return info


def inspect_input(path):
    """Only read time/layout and HDF5 dimensions, not full intensity arrays."""
    with h5py.File(path, 'r') as source:
        g = source['Homer'] if 'Homer' in source else source
        t = np.asarray(g['t']).reshape(-1)
        if len(t) < 4 or not np.isfinite(t).all() or np.any(np.diff(t) <= 0):
            raise ValueError(f'{path.name}: 时间序列无效。')
        dt = float(np.median(np.diff(t)))
        if not np.allclose(np.diff(t), dt, rtol=1e-3, atol=1e-7):
            raise ValueError(f'{path.name}: 不支持不规则采样。')
        layout = np.asarray(g['SD']['MeasList']).T
        from fhsf.models import SD
        sd = SD(meas_list=layout, lambda_nm=np.asarray(g['SD']['Lambda']).reshape(-1))
        if len(sd.lambda_nm) != 2:
            raise ValueError('需要两个波长。')
        return {'samples': len(t), 'dt': dt, 'channels': sd.channel_count,
                'longChannels': len(sd.long_channels()), 'preprocessed': 'conc' in g}


def workload(config, input_dir):
    cfg = validate_config(config, input_dir)
    groups = []
    for group in cfg['groups']:
        files = [inspect_input(input_dir / name) for name in group['files']]
        ref = files[0]
        if any(not math.isclose(f['dt'], ref['dt'], rel_tol=1e-5) for f in files):
            raise ValueError('同组采样率必须一致。')
        channels = ref['channels'] if cfg['channels'] == 'all' else len(cfg['channels'])
        if cfg['channels'] != 'all' and max(cfg['channels']) > min(f['channels'] for f in files):
            raise ValueError('所选通道超出文件范围。')
        if cfg['maxFreq'] >= .5 / ref['dt']:
            raise ValueError('最高频率必须低于采样率的一半。')
        pairs = list(itertools.combinations(range(1, len(files)+1), 2)) if cfg['connections'] == 'all' else cfg['connections']
        lengths = [min(files[a-1]['samples'], files[b-1]['samples']) for a,b in pairs]
        if min(lengths) - 2*round(cfg['trimSeconds']/ref['dt']) < 4:
            raise ValueError('首尾裁剪后至少需要四个采样点。')
        groups.append({'name': group['name'], 'files': len(files), 'channels': channels,
                       'pairs': len(pairs), 'records': len(pairs)*channels**2, 'lengths': lengths,
                       'samples': max(lengths), 'dt': ref['dt'], 'longChannels': ref['longChannels']})
    return cfg, groups


def work_ratio(n, base):
    # FFT cost is discontinuous at padding boundaries; retain that effect.
    def fft_size(x):
        return 2**math.ceil(math.log2(x))
    a,b = fft_size(n),fft_size(base)
    return .8*a*math.log2(a)/(b*math.log2(b)) + .2*n/base


def calibrate(n, dt, frequency, memory_mb):
    # A short synthetic workload benchmarks only the unchanged computation,
    # never takes patient signal values or writes synthetic analysis results.
    n = min(n, 32768 if memory_mb >= 8192 else 4096)
    rng = np.random.default_rng(128)
    if sys.platform == 'darwin':
        # Benchmark the same uncached library path used by the Mac pipeline;
        # charge signal preparation to every channel pair, just as in that path.
        n = min(n, 4096)
        left, right = rng.normal(size=n), rng.normal(size=n)
        frequencies, _ = compute_channel_pair_coherence(left, right, dt=dt, freq_range=frequency)
        timings = []
        for _ in range(3):
            started = time.perf_counter()
            compute_channel_pair_coherence(left, right, dt=dt, freq_range=frequency)
            timings.append(time.perf_counter() - started)
        return {'samples': n, 'prepareSeconds': 0, 'pairSeconds': statistics.median(timings),
                'workers': 1, 'frequencyCount': len(frequencies), 'cacheMB': 0,
                'bytesPerSignal': 0, 'measuredAt': time.time(), 'engine': 'reference-uncached'}
    transform,smooth,cropped,indices,scale_slice,selected = _plans(n,dt,frequency)
    started=time.perf_counter()
    left=_prepare(rng.normal(size=n),dt,transform,smooth,indices,scale_slice)
    right=_prepare(rng.normal(size=n),dt,transform,smooth,indices,scale_slice)
    prep=(time.perf_counter()-started)/2
    per_worker=(len(transform.scale[scale_slice])*cropped.npad*16*4+len(indices)*n*8*6)/1024**2
    budget=min(8192,max(64,int(memory_mb*.25)))
    workers=max(1,min(6,max(1,(os.cpu_count() or 2)//2),int(max(0,memory_mb*.65-budget-1024)/max(1,per_worker))))
    def task():
        return _pair(left,right,cropped,transform.scale[scale_slice],selected,
                     (1/transform.period)[indices],0,(1,2),(1,1))
    task()  # Warm-up; avoid charging lazy initialization to every channel pair.
    timings=[]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for _ in range(3):
            start=time.perf_counter()
            list(pool.map(lambda _:task(),range(workers)))
            timings.append((time.perf_counter()-start)/workers)
    return {'samples':n,'prepareSeconds':prep,'pairSeconds':statistics.median(timings),
            'workers':workers,'frequencyCount':len(indices),'cacheMB':budget,
            'bytesPerSignal':left.nbytes,'measuredAt':time.time()}


def estimate(config, input_dir, scratch, history=(), refresh=False):
    device=device_info()
    cfg,groups=workload(config,input_dir)
    reference=max(groups,key=lambda g:g['samples'])
    calibration_key=hashlib.sha256(json.dumps([device['deviceKey'],reference['samples'],reference['dt'],
        cfg['minFreq'],cfg['maxFreq'],int(device['availableMemoryMB']/2048)],sort_keys=True).encode()).hexdigest()
    directory=scratch/'calibration'
    directory.mkdir(exist_ok=True,parents=True)
    cache=directory/f'{calibration_key}.json'
    try:
        measured=json.loads(cache.read_text()) if cache.exists() and not refresh else None
    except (OSError, ValueError):
        measured=None
    if refresh or measured is None or time.time()-measured['measuredAt']>900:
        measured=calibrate(reference['samples'],reference['dt'],(cfg['minFreq'],cfg['maxFreq']),device['availableMemoryMB'])
        write_json(cache,measured)
    for group in groups:
        ratio=work_ratio(group['samples'],measured['samples'])
        cache_need=group['files']*group['channels']*measured['bytesPerSignal']*group['samples']/measured['samples']
        # Allow re-preparation on cache pressure and multiple pair-length buckets.
        repeat=max(1,min(group['pairs'],cache_need/max(1,measured['cacheMB']*1024**2)))
        prepare=group['files']*group['channels']*measured['prepareSeconds']*ratio*repeat*len(set(group['lengths']))
        cross=sum(work_ratio(n,measured['samples']) for n in group['lengths'])*group['channels']**2*measured['pairSeconds']
        group['seconds']=max(.2,(prepare+cross)*1.15)
    units=sum(g['pairs'] for g in groups)
    # FOI is CPU-only too; this deliberately broad model is refined by finished runs.
    foi=(cfg['permutations']/500)*max(1,units/2)*measured['frequencyCount']/92*sum(g['pairs']*g['longChannels']**2 for g in groups)/7500*25 if cfg['foi'] else 0
    base=sum(g['seconds'] for g in groups)+foi+2
    signature=hashlib.sha256(json.dumps([groups,cfg['mrs'],cfg['foi'],cfg['permutations'],cfg['minFreq'],cfg['maxFreq']],sort_keys=True,
        default=str).encode()).hexdigest()  # Stored for diagnostics; calibration can vary.
    corrections=[]
    for item in history:
        old=item.get('estimate') or {}
        if item.get('state')=='finished' and old.get('device',{}).get('deviceKey')==device['deviceKey'] and old.get('baseSeconds',0)>0:
            elapsed=(item.get('summary') or {}).get('elapsedSeconds')
            if elapsed and .2 < old['baseSeconds']/base < 5:
                corrections.append(elapsed/old['baseSeconds'])
    correction=min(2.5,max(.4,statistics.median(corrections))) if corrections else 1
    seconds=base*correction
    return {'device':device,'groups':groups,'records':sum(g['records'] for g in groups),
            'seconds':seconds,'lowSeconds':max(1,seconds*.6),'highSeconds':max(2,seconds*1.8),
            'baseSeconds':base,'foiSeconds':foi*correction,'calibration':measured,
            'historySamples':len(corrections),'signature':signature,'config':cfg,
            'note':'基于本机短测与文件规模的近似范围；电源模式、后台任务和内存压力会影响耗时。当前算法不使用 GPU。'}
