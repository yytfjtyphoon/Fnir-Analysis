"""Choose existing fHSF cache/worker options without changing numerical methods."""
import ctypes
from contextlib import contextmanager
import itertools
import os

import numpy as np

from fhsf.ibc import _estimate_shared_wtc_cache_bytes, _estimate_wtc_cache_bytes

# Real long recordings retain padded FFT arrays and may prepare the same
# shared signal concurrently. The source estimate does not include all of
# those allocations. Keep a conservative multiplier around that estimate.
PEAK_FACTOR = 3.0


def available_memory_mb():
    if os.name == 'nt':
        class MemoryStatus(ctypes.Structure):
            _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong),
                        *[(name, ctypes.c_ulonglong) for name in
                          ('totalPhysical', 'availablePhysical', 'totalPage', 'availablePage',
                           'totalVirtual', 'availableVirtual', 'availableExtended')]]
        status = MemoryStatus()
        status.length = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return int(status.availablePhysical / 1024**2)
    elif hasattr(os, 'sysconf'):
        try:
            return int(os.sysconf('SC_AVPHYS_PAGES') * os.sysconf('SC_PAGE_SIZE') / 1024**2)
        except (ValueError, OSError):
            pass
    return 1024


def execution_options(cells, channels, pairs, mrs, dt, *, memory_mb=None):
    """Budget at most 60% of currently free RAM, capped at 24 GiB.

    Multiple workers are enabled only when the source algorithm estimates that
    their *shared* cache and simultaneous pair buffers all fit this budget.
    Otherwise use one worker to avoid multiplying independent caches.
    """
    available = available_memory_mb() if memory_mb is None else memory_mb
    budget_mb = max(64, min(24576, int(available * 0.60)))
    indices = np.asarray(channels, dtype=int) - 1
    normalized = [(tuple(pair), (pair[0] - 1, pair[1] - 1)) for pair in pairs]
    max_workers = min(len(pairs), 6, max(1, (os.cpu_count() or 2) // 2))
    args = (cells, normalized, indices, mrs - 1, dt)
    for workers, chunk in itertools.product(range(max_workers, 0, -1), (2, 1)):
        required = _estimate_shared_wtc_cache_bytes(*args, chunk, {}, active_chunks=workers)
        if required * PEAK_FACTOR <= budget_mb * 1024**2:
            return {'cache_memory_limit_mb': budget_mb, 'pair_chunk_size': chunk,
                    'parallel_workers': workers, 'use_cache': True, 'shared_cache': True}
    required = _estimate_wtc_cache_bytes(*args, 1, {})
    return {'cache_memory_limit_mb': budget_mb, 'pair_chunk_size': 1,
            'parallel_workers': 1, 'use_cache': required * PEAK_FACTOR <= budget_mb * 1024**2,
            'shared_cache': False}


@contextmanager
def cache_environment(shared):
    """Configure the source's existing cache switch for this worker process."""
    key = 'FHSF_DISABLE_SHARED_WTC_CACHE'
    previous = os.environ.get(key)
    os.environ[key] = '0' if shared else '1'
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = previous
