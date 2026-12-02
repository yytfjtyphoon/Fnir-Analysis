"""Prepare a private, reusable Python environment, then start the local app."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import sysconfig
from urllib.request import getproxies, urlopen
from uuid import uuid4

ROOT = Path(__file__).resolve().parent
PIP_WHEEL_URL = 'https://files.pythonhosted.org/packages/3f/06/3e4420302363fbb71be3c7f35ce042f54bfca330e3e66b3a2e3c4cca579f/pip-26.2.2-py3-none-any.whl'
PIP_WHEEL_HASH = 'fd7f4dfa8190e014013b9f08f3e973f4e4c26ffd179a204895533a7254813a70'
PROBE = """import json,sys,sysconfig
print(json.dumps({'version':list(sys.version_info[:2]),'bits':64 if sys.maxsize>2**32 else 32,
'prefix':sys.prefix,'gilDisabled':bool(sysconfig.get_config_var('Py_GIL_DISABLED'))}))
"""
DEPENDENCIES = """import importlib,importlib.metadata,json,sys
report=[]
for name,expected in json.loads(sys.argv[1]):
    item={'name':name,'expected':expected,'state':'ready'}
    try:
        actual=importlib.metadata.version(name)
        if actual!=expected:
            item.update(state='version',actual=actual)
        else:
            importlib.import_module(name)
    except importlib.metadata.PackageNotFoundError:
        item['state']='missing'
    except Exception as exc:
        item.update(state='broken',detail=str(exc))
    report.append(item)
print(json.dumps(report))
"""


def run(args, **kwargs):
    return subprocess.run([str(arg) for arg in args], check=True, **kwargs)


def requirements(path):
    result = []
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if line and not line.startswith('#'):
            name, version = line.split('==')
            result.append((name, version))
    return result


def compatible(info):
    return ((3, 10) <= tuple(info['version']) <= (3, 13)
            and info['bits'] == 64 and not info['gilDisabled'])


def inspect_python(python):
    try:
        response = run([python, '-I', '-c', PROBE], capture_output=True, text=True,
                       encoding='utf-8', timeout=20)
        return json.loads(response.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def environment_python(folder):
    return folder / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python3')


def package_environment():
    # Normalize Windows' configured proxy via stdlib rather than old pip/SSL
    # guessing an HTTPS proxy transport. Preserve explicitly supplied settings.
    env = dict(os.environ)
    if os.name == 'nt':
        proxies = getproxies()
        # In WinINet, "https=host:port" selects HTTPS destinations, but still
        # denotes an HTTP CONNECT proxy unless a transport scheme is explicit.
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r'Software\Microsoft\Windows\CurrentVersion\Internet Settings') as key:
                enabled = winreg.QueryValueEx(key, 'ProxyEnable')[0]
                server = winreg.QueryValueEx(key, 'ProxyServer')[0]
            if enabled and server:
                for entry in server.split(';'):
                    schemes, endpoint = entry.split('=', 1) if '=' in entry else ('http,https', entry)
                    endpoint = endpoint.strip()
                    if endpoint:
                        for scheme in schemes.split(','):
                            proxies[scheme.strip()] = endpoint if '://' in endpoint else 'http://' + endpoint
        except OSError:
            pass
        for scheme, url in proxies.items():
            if scheme in ('http', 'https'):
                key = scheme + '_proxy'
                if key not in env and key.upper() not in env:
                    env[key.upper()] = url
    return env


def managed_folder(root, name):
    """Never move or write a managed directory redirected outside this checkout."""
    path = root / name
    if path.is_symlink() or path.resolve() != path:
        raise RuntimeError(f'{path} is a link or redirected folder; use a normal project folder.')
    return path


def ensure_installer(python, runtime, needs_packages):
    pip = [python, '-m', 'pip']
    if subprocess.run(pip + ['--version'], capture_output=True).returncode:
        run([python, '-m', 'ensurepip', '--upgrade'])
    if not needs_packages:
        return
    version = run([python, '-I', '-c', 'import importlib.metadata; print(importlib.metadata.version("pip"))'],
                  capture_output=True, text=True).stdout.strip()
    parts = version.split('.')
    if all(part.isdigit() for part in parts) and tuple(map(int, parts)) >= (26, 2, 2):
        return
    # Old bundled pip versions can fail with modern proxies or wheel metadata.
    # Bootstrap from a pinned official wheel, without asking broken pip to download it.
    print('[Setup] Updating the project package installer...', flush=True)
    downloads = runtime / 'downloads'
    downloads.mkdir(exist_ok=True)
    wheel = downloads / 'pip-26.2.2-py3-none-any.whl'
    if not wheel.exists() or hashlib.sha256(wheel.read_bytes()).hexdigest() != PIP_WHEEL_HASH:
        with urlopen(PIP_WHEEL_URL, timeout=60) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != PIP_WHEEL_HASH:
            raise RuntimeError('Package installer checksum mismatch. Nothing was installed.')
        wheel.write_bytes(data)
    code = "import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); runpy.run_module('pip',run_name='__main__')"
    run([python, '-I', '-c', code, wheel, 'install', '--no-index', '--no-deps', wheel])


@contextmanager
def setup_lock(runtime):
    # The lock is released by the OS even after an interrupted installation.
    with (runtime / 'setup.lock').open('a+b') as handle:
        handle.seek(0)
        if os.name == 'nt':
            import msvcrt
            if os.fstat(handle.fileno()).st_size == 0:
                handle.write(b'0'); handle.flush()
            handle.seek(0)
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise RuntimeError('Another launcher is preparing dependencies. Wait for it to finish.') from exc
        else:
            import fcntl
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise RuntimeError('Another launcher is preparing dependencies. Wait for it to finish.') from exc
        try:
            yield
        finally:
            if os.name == 'nt':
                handle.seek(0); msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)


def prepare_environment(root=ROOT):
    root = Path(root).resolve()
    runtime = managed_folder(root, '.runtime')
    runtime.mkdir(exist_ok=True)
    os.environ.update(PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1',
                      PIP_DISABLE_PIP_VERSION_CHECK='1', PIP_CACHE_DIR=str(runtime / 'pip-cache'),
                      TEMP=str(runtime), TMP=str(runtime), TMPDIR=str(runtime))
    with setup_lock(runtime):
        folder = managed_folder(root, '.venv')
        python = environment_python(folder)
        info = inspect_python(python)
        usable = info and compatible(info) and Path(info['prefix']).resolve() == folder
        if not usable:
            if folder.exists():
                # Both resolved paths are inside the checkout before this directory move.
                backup = runtime / ('venv-backup-' + uuid4().hex[:12])
                if not folder.is_dir() or not backup.resolve().is_relative_to(root):
                    raise RuntimeError('Cannot safely rebuild .venv; check the project folder.')
                folder.rename(backup)
                print(f'[Setup] Previous environment preserved in {backup.name}', flush=True)
            print('[Setup] Creating the project Python environment...', flush=True)
            run([sys.executable, '-m', 'venv', folder])
            info = inspect_python(python)
            if not info or not compatible(info) or Path(info['prefix']).resolve() != folder:
                raise RuntimeError('Could not create a compatible .venv.')

        pins = requirements(root / 'requirements.txt')
        response = run([python, '-I', '-c', DEPENDENCIES, json.dumps(pins)],
                       capture_output=True, text=True, encoding='utf-8')
        report = json.loads(response.stdout)
        for item in report:
            print(f"[Check] {item['name']}=={item['expected']}: {item['state']}", flush=True)
        missing = [f"{x['name']}=={x['expected']}" for x in report if x['state'] in ('missing', 'version')]
        broken = [f"{x['name']}=={x['expected']}" for x in report if x['state'] == 'broken']
        pip = [python, '-m', 'pip']
        ensure_installer(python, runtime, bool(missing or broken))
        install = pip + ['install', '--only-binary=:all:', '--retries', '3', '--timeout', '45']
        if missing:
            print('[Setup] Installing missing or mismatched packages (Internet may be needed)...', flush=True)
            run(install + ['--no-deps'] + missing, env=package_environment())
        if broken:
            print('[Setup] Repairing packages that failed to import...', flush=True)
            run(install + ['--force-reinstall', '--no-deps'] + broken, env=package_environment())
        run(pip + ['check'])
        response = run([python, '-I', '-c', DEPENDENCIES, json.dumps(pins)],
                       capture_output=True, text=True, encoding='utf-8')
        if any(item['state'] != 'ready' for item in json.loads(response.stdout)):
            raise RuntimeError('Dependencies did not pass the final import check.')
        print('[Ready] Dependencies verified. Future launches skip installation when ready.', flush=True)
        return python


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--setup-only', action='store_true')
    parser.add_argument('--console', action='store_true')
    args, app_args = parser.parse_known_args(argv)
    try:
        info = {'version': sys.version_info[:2], 'bits': 64 if sys.maxsize > 2**32 else 32,
                'gilDisabled': bool(sysconfig.get_config_var('Py_GIL_DISABLED'))}
        if not compatible(info):
            raise RuntimeError('Use standard 64-bit Python 3.10-3.13. Free-threaded builds are not supported.')
        python = prepare_environment()
        if args.setup_only:
            return 0
        entry = ROOT / ('main.py' if args.console else 'local_gui.py')
        return subprocess.call([str(python), '-B', str(entry), *app_args], cwd=ROOT)
    except KeyboardInterrupt:
        print('\nStartup interrupted. Run the launcher again to retry.', file=sys.stderr)
        return 130
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f'STARTUP FAILED: {exc}\nCheck the connection and folder permissions, then run the launcher again. See README.md.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
