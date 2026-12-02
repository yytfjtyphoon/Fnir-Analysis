import unittest
from unittest.mock import patch
import numpy as np

from execution import execution_options


class ExecutionTests(unittest.TestCase):
    def test_parallel_cache_must_fit_one_total_budget(self):
        cells = np.array([[{'conc': np.empty((100, 3, 2))}] for _ in range(4)], dtype=object)
        pairs = [(1, 2), (1, 3), (1, 4), (2, 3), (2, 4), (3, 4)]
        with patch('execution.os.cpu_count', return_value=16):
            result = execution_options(cells, [1, 2], pairs, 1, .1, memory_mb=40000)
        self.assertEqual(result['parallel_workers'], 6)
        self.assertEqual(result['cache_memory_limit_mb'], 24000)
        self.assertTrue(result['use_cache'])

    def test_large_inputs_small_memory_do_not_multiply_caches(self):
        cells = np.array([[{'conc': np.empty((23994, 3, 33))}] for _ in range(2)], dtype=object)
        result = execution_options(cells, list(range(1, 34)), [(1, 2)], 1, .1, memory_mb=1024)
        self.assertEqual(result['parallel_workers'], 1)
        self.assertFalse(result['use_cache'])

    def test_long_recordings_do_not_share_oversized_cache(self):
        cells = np.array([[{'conc': np.empty((23994, 3, 33))}] for _ in range(4)], dtype=object)
        pairs = [(1, 2), (1, 3), (1, 4), (2, 3), (2, 4), (3, 4)]
        result = execution_options(cells, list(range(1, 34)), pairs, 1, .0983, memory_mb=40000)
        self.assertEqual(result['parallel_workers'], 1)
        self.assertFalse(result['shared_cache'])
        self.assertTrue(result['use_cache'])


if __name__ == '__main__':
    unittest.main()
