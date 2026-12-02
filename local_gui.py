"""Loopback-only GUI server; the numerical pipeline is shared with the CLI."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import secrets
import re
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit
from uuid import uuid4
import webbrowser

for _key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ.setdefault(_key, '1')

ROOT = Path(__file__).resolve().parent
MAX_FILE_SIZE = 2 * 1024**3
LANGUAGES = {'zh-CN', 'zh-TW', 'en', 'ja', 'th', 'ko'}
ASSETS = {'/assets/' + name for name in ('app.js', 'results.js', 'results.css', 'i18n.js', 'locales.js')}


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
        from run_store import RunStore
        self.store = RunStore(self.root)
        self.estimation = {'state': 'idle'}
        try:
            preferences = json.loads((self.root/'.runtime'/'preferences.json').read_text(encoding='utf-8'))
            language = preferences.get('language', 'zh-CN')
        except (OSError, ValueError, AttributeError):
            language = 'zh-CN'
        self.language = language if isinstance(language, str) and language in LANGUAGES else 'zh-CN'

    def set_language(self, language):
        from pipeline import write_json
        if not isinstance(language, str) or language not in LANGUAGES:
            raise ValueError('Unsupported language.')
        with self.lock:
            write_json(self.root/'.runtime'/'preferences.json', {'language': language})
            self.language = language

    def snapshot(self):
        with self.lock:
            result = json.loads(json.dumps(self.job))
        if result['state'] == 'running':
            elapsed = max(0, time.time() - result.get('startedEpoch', time.time()))
            result['elapsedSeconds'] = elapsed
            estimate = result.get('estimate') or {}
            progress = result.get('progress') or {}
            remaining = max(0, estimate.get('seconds', 0) - elapsed)
            if progress.get('phase') == 'ibc' and progress.get('complete', 0) >= 6:
                group_seconds = progress['elapsed'] / progress['complete'] * progress['total']
                groups = estimate.get('groups', [])
                index = next((i for i,g in enumerate(groups) if g['name'] == progress['group']), 0)
                baseline = groups[index]['seconds'] if groups else group_seconds
                factor = group_seconds/max(.01, baseline)
                remaining = max(0, group_seconds-progress['elapsed']) + sum(g['seconds']*factor for g in groups[index+1:]) + estimate.get('foiSeconds', 0)
                result['etaSource'] = '根据本次实际计算速度更新'
            elif progress.get('phase') == 'foi':
                remaining = max(0, estimate.get('foiSeconds', 0) - (time.time()-progress['startedEpoch']))
                result['etaSource'] = 'FOI 统计阶段，耗时可能波动'
            else:
                result['etaSource'] = '本机预估，等待实际进度校准'
            if estimate and remaining > 0:
                result['remainingSeconds'] = [remaining*.65, remaining*1.5]
            elif estimate:
                result['etaSource'] = '已超过预估范围，仍在计算；请以实际进度为准'
        return result

    def start_estimate(self, config, refresh=False):
        from pipeline import validate_config
        from runtime_estimate import estimate
        config = validate_config(config, self.input)
        with self.lock:
            if self.job['state'] == 'running':
                raise ValueError('分析运行期间不执行设备短测。')
            if self.estimation['state'] == 'running':
                raise ValueError('设备短测正在进行，请稍候再更新。')
            request_id = uuid4().hex
            self.estimation = {'id': request_id, 'state': 'running'}
        def work():
            try:
                value = estimate(config, self.input, self.root/'.runtime', self.store.discover(), refresh=refresh)
                with self.lock:
                    self.estimation = {'id': request_id, 'state': 'finished', 'value': value}
            except Exception as exc:
                with self.lock:
                    self.estimation = {'id': request_id, 'state': 'failed', 'error': str(exc)}
        threading.Thread(target=work, daemon=True).start()
        return {'id': request_id, 'state': 'running'}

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

    def start(self, config, name=None):
        from pipeline import validate_config, write_json
        from run_store import utc_now
        config = validate_config(config, self.input)
        if any(item['state'] == 'running' for item in self.store.discover()):
            raise ValueError('本目录已有分析运行，请等待完成。')
        with self.lock:
            if self.job['state'] == 'running':
                raise ValueError('已有分析正在运行，请等待完成。')
            if self.estimation['state'] == 'running':
                raise ValueError('请等待设备短测完成再开始分析。')
            scratch = self.root / '.runtime'
            scratch.mkdir(exist_ok=True)
            config_path = scratch / f'gui_{uuid4().hex}.local.json'
            write_json(config_path, config)
            estimated = self.estimation.get('value')
            if estimated and estimated.get('config') != config:
                estimated = None
            self.job = {'id': uuid4().hex, 'name': str(name or '本地分析').strip()[:100] or '本地分析',
                        'state': 'running', 'lines': ['正在启动分析…'], 'result': None,
                        'createdAt': utc_now(), 'startedEpoch': time.time(), 'ownerPid': os.getpid(),
                        'parameters': config, 'estimate': estimated,
                        'configFile': config_path.name,
                        'summary': {'groups': len(config['groups']), 'records': 0, 'foi': 'not_started'}}
            self.store.save(self.job)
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
            with self.lock:
                self.job['ownerPid'] = process.pid
                self.store.save(self.job)
            for line in process.stdout:
                line = line.rstrip()
                if line.startswith('Result JSON: '):
                    candidate = Path(line[len('Result JSON: '):]).resolve()
                    if candidate.is_relative_to(self.output.resolve()):
                        result_path = candidate
                with self.lock:
                    self.job['lines'] = (self.job['lines'] + [line])[-150:]
                    match = re.search(r'^\[(.*)\] IBC (\d+)/(\d+).*elapsed ([\d.]+)s', line)
                    if match:
                        group, complete, total, elapsed = match.groups()
                        self.job['progress'] = {'phase': 'ibc', 'group': group, 'complete': int(complete),
                                                'total': int(total), 'elapsed': float(elapsed)}
                    elif line.startswith('[FOI]'):
                        self.job['progress'] = {'phase': 'foi', 'startedEpoch': time.time()}
                    self.store.save(self.job)
            code = process.wait()
            result = json.loads(result_path.read_text(encoding='utf-8')) if result_path else {}
            with self.lock:
                self.job.update(state='finished' if code == 0 and result.get('status') == 'finished' else 'failed',
                    result=result_path.name if result_path else None,
                    summary=self.store.summary(result))
        except Exception as exc:
            with self.lock:
                self.job['state'] = 'failed'
                self.job['lines'].append(str(exc))
        finally:
            from run_store import utc_now
            with self.lock:
                self.job['finishedAt'] = utc_now()
                self.store.save(self.job)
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
                self.authorize(token=path != '/' and path not in ASSETS)
                if path == '/':
                    page = (ROOT / 'web' / 'index.html').read_text(encoding='utf-8')
                    page = page.replace('lang="zh-CN"', f'lang="{app.language}"', 1)
                    self.respond(200, page.replace('__LOCAL_TOKEN__', app.token).encode('utf-8'), 'text/html; charset=utf-8')
                elif path in ASSETS:
                    kind = 'text/javascript' if path.endswith('.js') else 'text/css'
                    data = b'window.FNIRS_LOCALES = ' + (ROOT/'web'/'locales.json').read_bytes() + b';' if path.endswith('/locales.js') else (ROOT/'web'/Path(path).name).read_bytes()
                    self.respond(200, data, kind+'; charset=utf-8')
                elif path == '/api/preferences':
                    self.respond(200, {'language': app.language})
                elif path == '/api/status':
                    self.respond(200, app.snapshot())
                elif path == '/api/input':
                    from pipeline import discover_groups
                    self.respond(200, discover_groups(app.input))
                elif path == '/api/estimate':
                    with app.lock:
                        value = dict(app.estimation)
                    self.respond(200, value)
                elif path == '/api/runs':
                    self.respond(200, app.store.listing())
                elif path.startswith('/api/runs/'):
                    self.respond(200, app.store.get(path.removeprefix('/api/runs/')))
                elif path.startswith('/api/results/'):
                    self.respond(200, app.store.preview(path.removeprefix('/api/results/')))
                elif path.startswith('/api/curve/'):
                    query = parse_qs(urlsplit(self.path).query)
                    values = [int(query[key][0]) for key in ('group','a','b','x','y')]
                    self.respond(200, app.store.curve(path.removeprefix('/api/curve/'), *values))
                elif path.startswith('/api/export/'):
                    file = app.store.result_path(app.store.get(path.removeprefix('/api/export/')))
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json; charset=utf-8')
                    self.send_header('Content-Disposition', f'attachment; filename="{file.name}"')
                    self.send_header('Content-Length', str(file.stat().st_size))
                    self.send_header('Cache-Control', 'no-store')
                    self.end_headers()
                    with file.open('rb') as source:
                        while chunk := source.read(1024**2):
                            self.wfile.write(chunk)
                else:
                    self.respond(404, {'error': 'Not found'})
            except (ValueError, OSError, KeyError, TypeError) as exc:
                self.respond(403, {'error': str(exc)})

        def do_POST(self):
            try:
                self.authorize()
                path = urlsplit(self.path).path
                length = int(self.headers.get('Content-Length', '0'))
                if path == '/api/import':
                    self.connection.settimeout(120)
                    self.respond(200, app.import_file(unquote(self.headers.get('X-Filename', '')), self.rfile, length))
                elif path in ('/api/run', '/api/estimate', '/api/delete', '/api/preferences'):
                    if not 0 < length < 1024**2:
                        raise ValueError('Invalid configuration size.')
                    body = json.loads(self.rfile.read(length))
                    if not isinstance(body, dict):
                        raise ValueError('请求内容必须是 JSON 对象。')
                    if path == '/api/preferences':
                        app.set_language(body.get('language'))
                        self.respond(200, {'language': app.language})
                    elif path == '/api/run':
                        app.start(body.get('config', body), body.get('name'))
                        self.respond(200, {'state': 'running'})
                    elif path == '/api/estimate':
                        self.respond(200, app.start_estimate(body.get('config', body), bool(body.get('refresh', False))))
                    else:
                        with app.lock:
                            if app.job.get('id') == body['id'] and app.job['state'] == 'running':
                                raise ValueError('分析尚未完成结果保存，不能删除。')
                        app.store.delete(body['id'])
                        with app.lock:
                            if app.job.get('id') == body['id']:
                                app.job = {'state': 'idle', 'lines': [], 'result': None}
                        self.respond(200, {'ok': True})
                elif path == '/api/open-output':
                    if os.name == 'nt':
                        os.startfile(app.output)
                    elif sys.platform == 'darwin':
                        subprocess.run(['/usr/bin/open', str(app.output)], check=True, timeout=15)
                    else:
                        raise ValueError('Open the output folder in your file manager.')
                    self.respond(200, {'ok': True})
                elif path == '/api/quit':
                    if app.snapshot()['state'] == 'running':
                        raise ValueError('分析仍在运行，请完成后再退出。')
                    self.respond(200, {'ok': True})
                    threading.Thread(target=self.server.shutdown, daemon=True).start()
                else:
                    self.respond(404, {'error': 'Not found'})
            except (ValueError, OSError, TypeError, KeyError, subprocess.SubprocessError) as exc:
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
