import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from local_gui import LocalApp, make_server, ROOT
from pipeline import analyze
from test_pipeline import fixture


class LocalGuiTests(unittest.TestCase):
    def setUp(self):
        scratch = (ROOT / '.runtime' / 'tests').resolve()
        scratch.mkdir(exist_ok=True, parents=True)
        self.temp = tempfile.TemporaryDirectory(dir=scratch)
        self.root = Path(self.temp.name).resolve()
        assert self.root.is_relative_to(scratch)
        self.app = LocalApp(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def test_import_preserves_file_bytes_and_avoids_name_collisions(self):
        a = self.app.import_file('record.nirs', io.BytesIO(b'first'), 5)
        b = self.app.import_file('record.nirs', io.BytesIO(b'other'), 5)
        self.assertNotEqual(a['path'], b['path'])
        self.assertEqual((self.app.input / a['path']).read_bytes(), b'first')
        for name in ['../record.nirs', 'folder\\record.nirs', 'record.txt', 'CON.nirs']:
            with self.assertRaises(ValueError):
                self.app.import_file(name, io.BytesIO(b'x'), 1)

    def test_interrupted_import_removes_partial_file(self):
        for length in (20, 24 * 1024**3):
            with self.subTest(length=length):
                with self.assertRaisesRegex(ValueError, '中断'):
                    self.app.import_file('partial.mat', io.BytesIO(b'x'), length)
                self.assertFalse(list(self.app.input.rglob('*.mat')))

    def test_import_rejects_empty_or_negative_lengths(self):
        for length in (0, -1):
            with self.subTest(length=length):
                with self.assertRaises(ValueError):
                    self.app.import_file('empty.nirs', io.BytesIO(), length)
        self.assertFalse((self.app.input / '.gui').exists())

    def test_import_preserves_bytes_across_chunk_boundaries(self):
        payload = bytes(range(256)) * 8192 + b'final partial chunk'
        imported = self.app.import_file('record.mat', io.BytesIO(payload), len(payload))
        self.assertEqual(imported['size'], len(payload))
        self.assertEqual((self.app.input / imported['path']).read_bytes(), payload)

    def test_large_import_uses_bounded_reads_and_preserves_64_bit_size(self):
        # Exercise a complete 24 GiB stream without allocating that much RAM or disk.
        length = 24 * 1024**3 + 17
        chunk = b'x' * 1024**2

        class VirtualStream:
            remaining = length
            largest_read = 0

            def read(stream, size):
                self.assertGreater(size, 0)
                self.assertLessEqual(size, len(chunk))
                stream.largest_read = max(stream.largest_read, size)
                count = min(size, stream.remaining)
                stream.remaining -= count
                return chunk if count == len(chunk) else chunk[:count]

        class CountingSink:
            total = 0
            last_write = 0

            def __enter__(sink):
                return sink

            def __exit__(sink, *args):
                return False

            def write(sink, data):
                sink.total += len(data)
                sink.last_write = len(data)
                return len(data)

        stream, sink = VirtualStream(), CountingSink()
        with patch.object(Path, 'open', return_value=sink):
            imported = self.app.import_file('large.nirs', stream, length)
        self.assertEqual(imported['size'], length)
        self.assertEqual(sink.total, length)
        self.assertEqual(sink.last_write, 17)
        self.assertEqual(stream.remaining, 0)
        self.assertEqual(stream.largest_read, 1024**2)

    def test_http_import_accepts_64_bit_content_length(self):
        server = make_server(self.app)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        length = 24 * 1024**3 + 17
        imported = {'path': '.gui/test/large.nirs', 'name': 'large.nirs', 'size': length}
        try:
            # Isolate HTTP header parsing; the complete virtual stream is tested above.
            with patch.object(self.app, 'import_file', return_value=imported) as importer:
                request = Request(f'http://127.0.0.1:{server.server_port}/api/import', data=b'',
                                  headers={'X-Local-Token': self.app.token,
                                           'X-Filename': 'large.nirs',
                                           'Content-Length': str(length)})
                with urlopen(request, timeout=5) as response:
                    self.assertEqual(json.load(response), imported)
                self.assertEqual(importer.call_args.args[0], 'large.nirs')
                self.assertEqual(importer.call_args.args[2], length)
        finally:
            server.shutdown()
            worker.join(timeout=5)
            server.server_close()

    def test_gui_file_order_is_the_signal_order_in_json(self):
        fixture(self.app.input / 'Z.nirs')
        fixture(self.app.input / 'A.nirs', 2)
        result = analyze({'groups': [{'name': 'CH004', 'files': ['Z.nirs', 'A.nirs']}], 'foi': False},
                         self.app.input, self.app.output, lambda _: None)
        signals = json.loads(result.read_text())['groups'][0]['signals']
        self.assertEqual([(s['signalName'], s['fileName']) for s in signals],
                         [('Input_1', 'Z.nirs'), ('Input_2', 'A.nirs')])

    def test_local_http_import_auth_and_config(self):
        server = make_server(self.app)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        base = f'http://127.0.0.1:{server.server_port}'
        def request(path, data=None, headers=None):
            return urlopen(Request(base + path, data=data, headers=headers or {}), timeout=5)
        try:
            with request('/') as response:
                self.assertIn(self.app.token, response.read().decode())
            with self.assertRaises(HTTPError) as denied:
                request('/api/status')
            self.assertEqual(denied.exception.code, 403)
            headers = {'X-Local-Token': self.app.token}
            with self.assertRaises(HTTPError):
                request('/api/status', headers={**headers, 'Origin': 'https://external.example'})
            paths = []
            for name in ['b.nirs', 'a.nirs']:
                with request('/api/import', b'example', {**headers, 'X-Filename': name}) as response:
                    paths.append(json.load(response)['path'])
            cfg = {'groups': [{'name': 'Group_1', 'files': paths}], 'foi': False}
            with patch.object(self.app, '_run') as run:
                with request('/api/run', json.dumps(cfg).encode(), headers) as response:
                    self.assertEqual(json.load(response)['state'], 'running')
                for _ in range(100):
                    if run.called:
                        break
                    threading.Event().wait(.01)
                run.assert_called_once()
                with self.assertRaises(HTTPError):
                    request('/api/run', json.dumps(cfg).encode(), headers)
                with self.assertRaises(HTTPError):
                    request('/api/quit', b'', headers)
        finally:
            server.shutdown()
            worker.join(timeout=5)
            server.server_close()


if __name__ == '__main__':
    unittest.main()
