"""Loopback-only GUI server; the numerical pipeline is shared with the CLI."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit
from uuid import uuid4
import webbrowser

ROOT = Path(__file__).resolve().parent
MAX_FILE_SIZE = 2 * 1024**3


class LocalApp:
    def __init__(self, root=ROOT):
        self.root = Path(root).resolve()
        self.input = self.root / 'input'
        self.output = self.root / 'output'
        self.input.mkdir(exist_ok=True)
        self.output.mkdir(exist_ok=True)
        self.token = secrets.token_urlsafe(32)
        self.lock = threading.Lock()
        self.job = {'state': 'idle', 'lines': [], 'result': None}
        self.process = None

    def snapshot(self):
        with self.lock:
            return json.loads(json.dumps(self.job))

    def import_file(self, name, stream, length):
        # The browser sends a filename, never an arbitrary destination path.
        if (not name or name in {'.', '..'} or any(c in name for c in '/\\:*?"<>|')
                or any(ord(c) < 32 for c in name) or name.endswith((' ', '.'))
                or name.split('.')[0].upper() in {'CON', 'PRN', 'AUX', 'NUL',
                    *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}
                or Path(name).suffix.lower() not in {'.nirs', '.mat'}):
            raise ValueError('请选择 .nirs / .mat 文件，文件名不能包含路径或 Windows 非法字符。')
        if not 0 < length <= MAX_FILE_SIZE:
            raise ValueError('单个文件必须大于 0 且不超过 2 GB。')
        folder = self.input / '.gui' / uuid4().hex
        folder.mkdir(parents=True)
        destination = folder / name
        try:
            with destination.open('xb') as target:
                remaining = length
                while remaining:
                    chunk = stream.read(min(1024**2, remaining))
                    if not chunk:
                        raise ValueError('文件导入中断，请重新选择。')
                    target.write(chunk)
                    remaining -= len(chunk)
        except BaseException:
            assert destination.resolve().is_relative_to(self.input.resolve())
            destination.unlink(missing_ok=True)
            folder.rmdir()
            raise
        return {'path': destination.relative_to(self.input).as_posix(), 'name': name, 'size': length}

    def start(self, config):
        from pipeline import validate_config, write_json
        config = validate_config(config, self.input)
        with self.lock:
            if self.job['state'] == 'running':
                raise ValueError('已有分析正在运行，请等待完成。')
            scratch = self.root / '.runtime'
            scratch.mkdir(exist_ok=True)
            config_path = scratch / f'gui_{uuid4().hex}.local.json'
            write_json(config_path, config)
            self.job = {'state': 'running', 'lines': ['正在启动分析…'], 'result': None}
            worker = threading.Thread(target=self._run, args=(config_path,), daemon=True)
            worker.start()

    def _run(self, config_path):
        result_path = None
        try:
            env = {**os.environ, 'PYTHONUTF8': '1', 'PYTHONDONTWRITEBYTECODE': '1'}
            process = subprocess.Popen([sys.executable, '-u', '-B', str(ROOT / 'main.py'),
                '--config', str(config_path)], cwd=self.root, env=env,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                encoding='utf-8', errors='replace',
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
            self.process = process
            for line in process.stdout:
                line = line.rstrip()
                if line.startswith('Result JSON: '):
                    candidate = Path(line[len('Result JSON: '):]).resolve()
                    if candidate.is_relative_to(self.output.resolve()):
                        result_path = candidate
                with self.lock:
                    self.job['lines'] = (self.job['lines'] + [line])[-150:]
            code = process.wait()
            result = json.loads(result_path.read_text(encoding='utf-8')) if result_path else {}
            with self.lock:
                self.job.update(state='finished' if code == 0 and result.get('status') == 'finished' else 'failed',
                    result=result_path.name if result_path else None,
                    summary={'status': result.get('status'), 'records': result.get('totalRecordCount', 0),
                             'groups': len(result.get('groups', [])), 'foi': result.get('foi', {}).get('status'),
                             'warnings': result.get('warnings', []), 'error': result.get('error')})
        except Exception as exc:
            with self.lock:
                self.job['state'] = 'failed'
                self.job['lines'].append(str(exc))
        finally:
            self.process = None

    def stop(self):
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            self.process.wait(timeout=10)


def make_server(app, port=0):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def respond(self, status, data, content_type='application/json; charset=utf-8'):
            body = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('X-Frame-Options', 'DENY')
            self.end_headers()
            self.wfile.write(body)

        def authorize(self, token=True):
            expected = f'127.0.0.1:{self.server.server_port}'
            if self.headers.get('Host') != expected:
                raise ValueError('Invalid local host.')
            origin = self.headers.get('Origin')
            if origin and origin != f'http://{expected}':
                raise ValueError('External origin is not allowed.')
            if token and not secrets.compare_digest(self.headers.get('X-Local-Token', ''), app.token):
                raise ValueError('请从启动器重新打开本地页面。')

        def do_GET(self):
            try:
                path = urlsplit(self.path).path
                self.authorize(token=path != '/')
                if path == '/':
                    page = (ROOT / 'web' / 'index.html').read_text(encoding='utf-8')
                    self.respond(200, page.replace('__LOCAL_TOKEN__', app.token).encode('utf-8'), 'text/html; charset=utf-8')
                elif path == '/api/status':
                    self.respond(200, app.snapshot())
                elif path == '/api/input':
                    from pipeline import discover_groups
                    self.respond(200, discover_groups(app.input))
                else:
                    self.respond(404, {'error': 'Not found'})
            except ValueError as exc:
                self.respond(403, {'error': str(exc)})

        def do_POST(self):
            try:
                self.authorize()
                path = urlsplit(self.path).path
                length = int(self.headers.get('Content-Length', '0'))
                if path == '/api/import':
                    self.connection.settimeout(120)
                    self.respond(200, app.import_file(unquote(self.headers.get('X-Filename', '')), self.rfile, length))
                elif path == '/api/run':
                    if not 0 < length < 1024**2:
                        raise ValueError('Invalid configuration size.')
                    app.start(json.loads(self.rfile.read(length)))
                    self.respond(200, {'state': 'running'})
                elif path == '/api/open-output':
                    if os.name == 'nt':
                        os.startfile(app.output)
                    self.respond(200, {'ok': True})
                elif path == '/api/quit':
                    if app.snapshot()['state'] == 'running':
                        raise ValueError('分析仍在运行，请完成后再退出。')
                    self.respond(200, {'ok': True})
                    threading.Thread(target=self.server.shutdown, daemon=True).start()
                else:
                    self.respond(404, {'error': 'Not found'})
            except (ValueError, OSError, TypeError) as exc:
                self.close_connection = True
                self.respond(400, {'error': str(exc)})

    return ThreadingHTTPServer(('127.0.0.1', port), Handler)


def main():
    parser = argparse.ArgumentParser(description='Local fNIRS graphical interface')
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--port', type=int, default=0)
    args = parser.parse_args()
    from main import check_environment
    check_environment()
    app = LocalApp()
    server = make_server(app, args.port)
    url = f'http://127.0.0.1:{server.server_port}/'
    print(f'Local fNIRS GUI: {url}', flush=True)
    print('Keep this window open. Use the Quit button after analysis.', flush=True)
    if not args.no_browser and os.environ.get('FNIRS_NO_BROWSER') != '1':
        webbrowser.open(url)
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        app.stop()
        server.server_close()


if __name__ == '__main__':
    main()
