"""Persistent local run catalogue and read-only views of full result JSONs."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
from uuid import uuid4

from pipeline import write_json


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def recycle_file(path):
    """Use the system trash; never fall back to permanent deletion."""
    if sys.platform == 'darwin':
        script = ('on run argv\n'
                  'set targetFile to POSIX file (item 1 of argv)\n'
                  'tell application "Finder" to delete targetFile\n'
                  'end run')
        try:
            subprocess.run(['/usr/bin/osascript', '-e', script, '--', str(path.resolve())],
                           check=True, capture_output=True, timeout=60)
        except (OSError, subprocess.SubprocessError) as exc:
            raise ValueError(f'无法将 {path.name} 移到回收站。请检查文件是否被占用，或此位置是否支持回收站。') from exc
        return
    if os.name != 'nt':
        raise ValueError('此删除按钮需要 Windows 回收站；请在文件管理器中处理。')
    script = ("$ErrorActionPreference = 'Stop'; Add-Type -AssemblyName Microsoft.VisualBasic; "
              '[Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile('
              '$env:FNIRS_RECYCLE_TARGET, '
              '[Microsoft.VisualBasic.FileIO.UIOption]::OnlyErrorDialogs, '
              '[Microsoft.VisualBasic.FileIO.RecycleOption]::SendToRecycleBin, '
              '[Microsoft.VisualBasic.FileIO.UICancelOption]::ThrowException)')
    try:
        subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script],
                       env={**os.environ, 'FNIRS_RECYCLE_TARGET': str(path)}, check=True,
                       capture_output=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
    except subprocess.SubprocessError as exc:
        raise ValueError(f'无法将 {path.name} 移到回收站。请检查文件是否被占用，或此位置是否支持回收站。') from exc


def process_alive(pid):
    if not pid:
        return False
    if os.name == 'nt':
        import ctypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel.OpenProcess(0x1000, False, int(pid))
        if handle:
            kernel.CloseHandle(handle)
            return True
        return ctypes.get_last_error() == 5  # Access denied is not proof of exit.
    try:
        os.kill(int(pid), 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


class RunStore:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.output = self.root / 'output'
        self.folder = self.root / '.runtime' / 'runs'
        self.folder.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.cache = None  # At most one large result in memory.

    def path(self, run_id):
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}', run_id):
            raise ValueError('无效的运行编号。')
        return self.folder / f'{run_id}.json'

    def save(self, item):
        with self.lock:
            write_json(self.path(item['id']), item)

    def get(self, run_id):
        with self.lock:
            path = self.path(run_id)
            if not path.is_file():
                raise ValueError('运行记录不存在或已删除。')
            return json.loads(path.read_text(encoding='utf-8'))

    def result_path(self, item):
        name = item.get('result')
        if not name or Path(name).name != name or '/' in name or '\\' in name:
            raise ValueError('此运行尚无可查看的结果文件。')
        path = (self.output / name).resolve()
        if path.parent != self.output.resolve() or not path.is_file():
            raise ValueError('结果文件不存在。')
        return path

    @staticmethod
    def summary(result):
        return {'status': result.get('status'), 'records': result.get('totalRecordCount', 0),
                'groups': len(result.get('groups', [])), 'foi': result.get('foi', {}).get('status'),
                'warnings': result.get('warnings', []), 'error': result.get('error'),
                'elapsedSeconds': result.get('elapsedSeconds')}

    def discover(self):
        """Index older CLI/GUI results without changing their contents."""
        with self.lock:
            items = []
            for path in self.folder.glob('*.json'):
                try:
                    item = json.loads(path.read_text(encoding='utf-8'))
                    if isinstance(item, dict) and 'id' in item and 'state' in item:
                        items.append(item)
                except (OSError, ValueError):
                    continue  # Leave damaged files untouched; other runs remain usable.
            known = {item.get('result') for item in items}
            # Do not mislabel an atomic checkpoint of an active GUI process as a legacy run.
            active = any(item.get('state') == 'running' and process_alive(item.get('ownerPid')) for item in items)
            if not active:
                for path in self.output.glob('result_*.json'):
                    if path.name in known:
                        continue
                    try:
                        result = json.loads(path.read_text(encoding='utf-8'))
                        run_id = uuid4().hex
                        item = {'id': run_id, 'name': '已有分析 · ' + result.get('runId', path.stem),
                                'state': result.get('status', 'failed'), 'createdAt': result.get('createdAt'),
                                'finishedAt': result.get('finishedAt'), 'result': path.name, 'lines': [],
                                'summary': self.summary(result), 'parameters': result.get('parameters', {})}
                        if item['state'] == 'running':
                            item['state'] = 'interrupted'
                        self.save(item)
                        items.append(item)
                    except (ValueError, OSError, AttributeError):
                        continue
            for item in items:
                if item['state'] == 'running' and not process_alive(item.get('ownerPid')):
                    item['state'] = 'interrupted'
                    self.save(item)
            return items

    def listing(self):
        items = self.discover()
        return sorted([{k: v for k, v in item.items() if k not in ('parameters', 'lines', 'estimate')}
                       for item in items], key=lambda x: x.get('createdAt') or '', reverse=True)

    def result(self, run_id):
        with self.lock:
            item = self.get(run_id)
            path = self.result_path(item)
            key = (str(path), path.stat().st_mtime_ns)
            if self.cache is None or self.cache[0] != key:
                self.cache = (key, json.loads(path.read_text(encoding='utf-8')))
            return item, self.cache[1]

    def preview(self, run_id):
        item, result = self.result(run_id)
        frequency_counts = {len(r['frequency']) for g in result.get('groups', []) for r in g.get('records', [])}
        return {'run': {k: v for k, v in item.items() if k != 'parameters'},
                **{k: v for k, v in result.items() if k not in ('groups', 'algorithmSource')},
                'frequencyCount': next(iter(frequency_counts)) if len(frequency_counts) == 1 else None,
                'groups': [{k: v for k, v in g.items() if k != 'records'} for g in result.get('groups', [])]}

    def curve(self, run_id, group, a, b, x, y):
        _, result = self.result(run_id)
        groups = result.get('groups', [])
        if not 0 <= group < len(groups):
            raise ValueError('Group 不存在。')
        for record in groups[group]['records']:
            if record['subjectPair'] == [a, b] and record['channelPair'] == [x, y]:
                return record
        raise ValueError('该人员 / 通道组合没有有效曲线。')

    def delete(self, run_id):
        with self.lock:
            item = self.get(run_id)
            if item['state'] == 'running' and process_alive(item.get('ownerPid')):
                raise ValueError('分析仍在运行，不能删除。')
            if item.get('result'):
                try:
                    path = self.result_path(item)
                except ValueError:
                    path = None  # Already moved/deleted externally.
                if path is not None:
                    recycle_file(path)
            config_name = item.get('configFile', '')
            if re.fullmatch(r'gui_[0-9a-f]{32}\.local\.json', config_name):
                config = (self.root / '.runtime' / config_name).resolve()
                if config.parent == (self.root / '.runtime').resolve() and config.is_file():
                    recycle_file(config)
            recycle_file(self.path(run_id))
            self.cache = None
