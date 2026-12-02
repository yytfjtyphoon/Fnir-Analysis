"""Interactive console entry; no web server, account or remote storage required."""
from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent


def check_environment() -> None:
    if not (3, 10) <= sys.version_info[:2] <= (3, 13) or sys.maxsize <= 2**32:
        raise RuntimeError('Use 64-bit Python 3.10-3.13 (recommended: Python 3.11).')
    for line in (ROOT / 'requirements.txt').read_text().splitlines():
        if not line.strip() or line.startswith('#'):
            continue
        name, version = line.split('==')
        if importlib.metadata.version(name) != version:
            raise RuntimeError(f'Install the pinned dependencies: {name}=={version}')


def parse_indices(text: str):
    if text.strip().lower() in ('', 'all'):
        return 'all'
    values = set()
    for part in re.split(r'[,，\s]+', text.strip()):
        if re.fullmatch(r'\d+-\d+', part):
            start, end = map(int, part.split('-'))
            if start < 1 or end < start or end - start > 10000:
                raise ValueError('Use positive ascending ranges, e.g. 1-5.')
            values.update(range(start, end + 1))
        elif part.isdigit() and int(part) > 0:
            values.add(int(part))
        else:
            raise ValueError('Use all, 1,2,5 or 1-5. Indices start at 1.')
    return sorted(values)


def parse_connections(text: str):
    if text.strip().lower() in ('', 'all'):
        return 'all'
    pairs = []
    for part in re.split(r'[,，;；\s]+', text.strip()):
        if not re.fullmatch(r'[1-9]\d*-[1-9]\d*', part):
            raise ValueError('Use all or pairs such as 1-2,1-3.')
        pair = sorted(map(int, part.split('-')))
        if pair[0] == pair[1]:
            raise ValueError('A connection needs two different Inputs.')
        if pair not in pairs:
            pairs.append(pair)
    return pairs


def ask(label, default, convert=str):
    while True:
        answer = input(f'{label} [{default}]: ').strip()
        if answer.lower() == 'q':
            raise KeyboardInterrupt
        try:
            return convert(answer or str(default))
        except (ValueError, TypeError) as exc:
            print(f'Invalid input / 輸入無效: {exc}')


def yes_no(value):
    if value.lower() in ('y', 'yes'):
        return True
    if value.lower() in ('n', 'no'):
        return False
    raise ValueError('Enter y or n.')


def bounded_number(minimum=0, maximum=None, integer=False):
    from pipeline import _number
    def convert(value):
        number = _number(value, 'value', minimum=minimum, integer=integer)
        if maximum is not None and number > maximum:
            raise ValueError(f'Maximum is {maximum}.')
        return number
    return convert


def interactive_config(input_dir: Path) -> dict:
    from pipeline import DEFAULTS, discover_groups
    groups = discover_groups(input_dir)
    if not groups:
        raise ValueError('No .nirs/.mat files found. Place at least two files in input/ or a group subfolder.')
    print('\nfNIRS Hyperscanning | Local IBC + FOI analysis')
    print('Press Enter for defaults; type q to cancel. / 按 Enter 使用預設值，輸入 q 取消。')
    print('Files must already be time-aligned. No trigger alignment or automatic resampling is performed.\n')
    for index, group in enumerate(groups, 1):
        print(f"Group {index}: {group['name']}")
        for number, filename in enumerate(group['files'], 1):
            print(f'  Input_{number}: {filename}')
    def select_groups(value):
        selected = parse_indices(value)
        if selected == 'all':
            return groups
        if max(selected) > len(groups):
            raise ValueError('Group index out of range.')
        return [groups[i - 1] for i in selected]
    selected = ask('Groups / 選擇組別 (all or 1,2)', 'all', select_groups)
    if any(len(group['files']) < 2 for group in selected):
        raise ValueError('Each selected group needs at least two files. Add the missing file or choose different groups.')
    config = {**DEFAULTS, 'groups': selected}
    config['age'] = ask('Age in years for DPF / DPF 年齡（歲）', 7, bounded_number())
    config['mrs'] = ask('Chromophore / 血紅蛋白類型 (1=HbO, 2=HbR, 3=HbT)', 1, bounded_number(1, 3, True))
    def connections(value):
        pairs = parse_connections(value)
        if pairs != 'all' and max(max(p) for p in pairs) > min(len(g['files']) for g in selected):
            raise ValueError('Every selected Input must exist in every group.')
        return pairs
    config['connections'] = ask('Connections / 人員配對 (all or 1-2,1-3)', 'all', connections)
    config['channels'] = ask('Channels / 通道 (all or 1,2,5 or 1-5)', 'all', parse_indices)
    config['foi'] = ask('Run long-minus-short FOI? / 執行長短通道 FOI 分析？ (y/n)', 'y', yes_no)
    if config['foi']:
        print('FOI needs BOTH short and long channels with matching sources. IBC-only: choose n above.')
    if ask('Advanced settings? / 修改進階參數？ (y/n)', 'n', yes_no):
        config['minFreq'] = ask('Minimum frequency / 最低頻率 (Hz)', 0.0099, bounded_number())
        config['maxFreq'] = ask('Maximum frequency / 最高頻率 (Hz)', 2.01, bounded_number())
        config['trimSeconds'] = ask('Trim EACH end / 首尾各裁剪秒數', 0, bounded_number())
        if config['foi']:
            config['permutations'] = ask('Sampling repetitions / 隨機抽樣次數 (0=off)', 500, bounded_number(0, integer=True))
            config['seed'] = ask('Random seed / 隨機種子', 42, bounded_number(0, integer=True))
    print('\nConfiguration / 分析設定:\n' + json.dumps(config, ensure_ascii=False, indent=2))
    if not ask('Start analysis? / 開始分析？ (y/n)', 'y', yes_no):
        raise KeyboardInterrupt
    return config


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Local fNIRS hyperscanning: input files -> IBC/FOI JSON.')
    parser.add_argument('--config', type=Path, help='JSON configuration, skips interactive prompts')
    parser.add_argument('--list', action='store_true', help='List discovered input groups without analyzing')
    parser.add_argument('--check-env', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        check_environment()
    except Exception as exc:
        if not args.check_env:
            print(f'Environment not ready: {exc}\nRun Run-FNIRS.bat (Windows), Run-FNIRS.command (macOS), or: python bootstrap.py', file=sys.stderr)
        return 2
    if args.check_env:
        return 0
    for name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
        os.environ.setdefault(name, '1')
    os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    from pipeline import analyze, discover_groups
    input_dir, output_dir = ROOT / 'input', ROOT / 'output'
    input_dir.mkdir(exist_ok=True)
    output_dir.mkdir(exist_ok=True)
    try:
        if args.list:
            print(json.dumps(discover_groups(input_dir), ensure_ascii=False, indent=2))
            return 0
        config = json.loads(args.config.read_text(encoding='utf-8-sig')) if args.config else interactive_config(input_dir)
        analyze(config, input_dir, output_dir)
        print('FINISHED / 分析完成。Open the result JSON in output/.')
        return 0
    except (KeyboardInterrupt, EOFError):
        print('\nCANCELLED / 已取消。Existing input files were preserved.')
        return 130
    except Exception as exc:
        print(f'FAILED / 分析失敗: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
