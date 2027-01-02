#!/usr/bin/env python3
"""Run the test modules, each in its own process.

usage: python3 tests/run.py [-j N] [REGEX]
The modules listed in tests/needs-game.txt need your own copy of the original game in game/app and are left out when it is not there.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]


def workers():
    """Half of the processors, but no more than the free memory allows: a module can need well over 1 GB."""
    count = (os.cpu_count() or 2) // 2
    try:
        free = next(int(line.split()[1]) for line in open('/proc/meminfo') if line.startswith('MemAvailable'))
        count = min(count, free // (3 * 1024 * 1024))
    except (OSError, StopIteration):
        count = min(count, 2)
    return max(1, count)


NEEDS, RESERVE = 3 * 1024 * 1024, 3 * 1024 * 1024        # KiB: one large module, and what stays free for the rest of the PC
guard = threading.Condition()
running = 0


def available():
    try:
        return next(int(line.split()[1]) for line in open('/proc/meminfo') if line.startswith('MemAvailable'))
    except (OSError, StopIteration):
        return None


def run(name):
    """One module, started only when there is memory for it: a module that runs already may still grow to its full size."""
    global running
    with guard:
        end = None                                          # the time limit counts only while nothing runs that could free memory
        while (free := available()) is not None and free < (RESERVE + NEEDS * (1 + running / 2) if running else NEEDS):
            end = None if running else end or time.monotonic() + 600
            if end and time.monotonic() > end:
                return name, 1, f'Not run: only {free // 1024} MB of memory are free.'
            guard.wait(2)
        running += 1
    try:
        return module(name)
    finally:
        with guard:
            running -= 1
            guard.notify_all()


def module(name):
    done = subprocess.run([sys.executable, '-B', '-m', 'unittest', 'tests.' + name], cwd=ROOT, capture_output=True, text=True)
    return name, done.returncode, done.stderr


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('-j', type=int, default=workers(), help='modules at a time (default: by processors and free memory)')
    ap.add_argument('regex', nargs='?', default='')
    a = ap.parse_args()
    needs_game = set((ROOT / 'tests/needs-game.txt').read_text().split())
    names = [path.stem for path in sorted((ROOT / 'tests').glob('test_*.py')) if re.search(a.regex, path.stem)]
    if not (ROOT / 'game/app/BOS.exe').is_file():
        left = [name for name in names if name in needs_game]
        names = [name for name in names if name not in needs_game]
        print(f'No game in game/app: {len(left)} modules left out.')
    failed = []
    with ThreadPoolExecutor(a.j) as pool:
        killed = []
        for name, code, text in pool.map(run, names):
            if code == -9:                                  # most likely out of memory: once more, alone
                killed.append(name)
                continue
            print(('ok      ' if code == 0 else 'FAILED  ') + name, flush=True)
            if code:
                failed.append(name)
                print(text[-3000:])
    for name in killed:
        name, code, text = run(name)
        print(('ok      ' if code == 0 else 'FAILED  ') + name + ' (second try, alone)', flush=True)
        if code:
            failed.append(name)
            print(text[-3000:])
    print(f'{len(names)} modules, {len(failed)} failed' + (': ' + ', '.join(failed) if failed else ''))
    return bool(failed)


if __name__ == '__main__':
    raise SystemExit(main())
