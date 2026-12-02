"""Start the real platform launcher and quit its loopback GUI (no analysis/data)."""
import json
import os
from pathlib import Path
import queue
import re
import signal
import subprocess
import sys
import threading
import time
from urllib.request import Request, urlopen

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
root = Path(__file__).resolve().parents[1]
command = (['cmd.exe', '/d', '/c', str(root / 'Run-FNIRS.bat')] if os.name == 'nt'
           else ['/bin/bash', str(root / 'Run-FNIRS.command')])
env = {**os.environ, 'FNIRS_NO_BROWSER': '1', 'FNIRS_NO_PAUSE': '1', 'PYTHONUTF8': '1'}
process = subprocess.Popen(command, cwd=root, env=env, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, encoding='utf-8',
                           errors='replace', start_new_session=os.name != 'nt')
lines = queue.Queue()


def read_output():
    for line in process.stdout:
        lines.put(line)


thread = threading.Thread(target=read_output, daemon=True)
thread.start()
try:
    deadline = time.monotonic() + 60
    base = None
    while time.monotonic() < deadline:
        try:
            line = lines.get(timeout=.5)
        except queue.Empty:
            if process.poll() is not None:
                break
            continue
        print(line.rstrip(), flush=True)
        match = re.search(r'Local fNIRS GUI: (http://127\.0\.0\.1:\d+/)', line)
        if match:
            base = match[1].rstrip('/')
            break
    if not base:
        raise RuntimeError('The real launcher did not start a GUI within 60 seconds.')
    with urlopen(base + '/', timeout=10) as response:
        page = response.read().decode('utf-8')
    token = re.search(r"const TOKEN='([^']+)';", page).group(1)
    headers = {'X-Local-Token': token}
    with urlopen(Request(base + '/api/status', headers=headers), timeout=10) as response:
        assert json.load(response)['state'] == 'idle'
    with urlopen(Request(base + '/api/quit', data=b'', headers=headers), timeout=10) as response:
        assert json.load(response)['ok']
    assert process.wait(timeout=15) == 0
    print('Real launcher / local GUI / clean shutdown: PASS', flush=True)
finally:
    if process.poll() is None:
        if os.name == 'nt':
            subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], capture_output=True)
        else:
            os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=10)
    thread.join(timeout=5)
    process.stdout.close()
