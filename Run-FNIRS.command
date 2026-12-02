#!/bin/bash
# macOS Finder/Terminal launcher; compatible with Apple's bundled Bash 3.2.
set -u
project_dir="$(cd -- "$(dirname -- "$0")" && pwd -P)" || exit 1
cd "$project_dir" || exit 1
finish() {
    local code="$1"
    if [[ -t 0 && -z "${FNIRS_NO_PAUSE:-}" ]]; then
        printf '\nPress Return to close this window...'
        read -r _ || true
    fi
    exit "$code"
}
if [[ "$(uname -s)" != Darwin ]]; then
    printf 'This launcher is for macOS. On Windows, use Run-FNIRS.bat.\n'
    finish 1
fi
export PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1
probe='import sys,sysconfig; ok=(3,10)<=sys.version_info[:2]<=(3,13) and sys.maxsize>2**32 and not sysconfig.get_config_var("Py_GIL_DISABLED"); print(sys.executable) if ok else None; sys.exit(0 if ok else 1)'
python_path=''
try_python() {
    local candidate="$1" found
    # Avoid Apple's /usr/bin/python3 stub, which may prompt to install Xcode.
    [[ "$candidate" == /usr/bin/python3 || ! -x "$candidate" ]] && return 1
    if found="$("$candidate" -I -X utf8 -c "$probe" 2>/dev/null)" && [[ -n "$found" ]]; then
        python_path="$found"
        return 0
    fi
    return 1
}
try_python "$project_dir/.venv/bin/python3" || true
if [[ -z "$python_path" ]]; then
    for name in python3 python3.11 python3.12 python3.13 python3.10; do
        candidate="$(command -v "$name" 2>/dev/null || true)"
        [[ -n "$candidate" ]] && try_python "$candidate" && break
    done
fi
if [[ -z "$python_path" ]]; then
    for version in 3.11 3.12 3.13 3.10; do
        for candidate in "/Library/Frameworks/Python.framework/Versions/$version/bin/python$version" \
            "/opt/homebrew/bin/python$version" "/usr/local/bin/python$version"; do
            try_python "$candidate" && break 2
        done
    done
fi
if [[ -z "$python_path" ]]; then
    printf '%s\n' 'Python 3.10-3.13 (64-bit, standard build) is needed once on this Mac.' \
        'Install the Python 3.13.17 macOS universal2 package from:' \
        'https://www.python.org/downloads/release/python-31317/' \
        'Then run /Applications/Python 3.13/Install Certificates.command and reopen this launcher.' \
        'Do not use sudo pip. See README.md for Terminal instructions.'
    finish 1
fi
printf '[Check] Python: %s\n' "$python_path"
"$python_path" -B "$project_dir/bootstrap.py" "$@"
finish "$?"
