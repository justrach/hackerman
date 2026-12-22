#!/usr/bin/env python3
"""Time the nanoharness point: measure.py POINT [FORKS] [COLD_BUILDS]. One machine at a time; removes what it makes."""
import json, os, re, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'round'))
os.environ['ROUND_PROJECT'] = 'nanoharness'
from statistics import median
from round import fork, inside, sh

point, forks, colds = sys.argv[1], int((sys.argv + ['5'])[2]), int((sys.argv + ['', '3'])[3])
TEST = 'cargo test --locked -p harness-rpc --lib 2>&1'
out = {'fork': [], 'tests_in_fork': [], 'cold_build_and_tests': []}


def timed(kind, f):
    t = time.time(); r = f(); out[kind].append(round(time.time() - t, 2)); print(kind, out[kind][-1], flush=True); return r


def tests(m, env=''):
    r = inside(m, env + TEST, check=False)
    assert re.search(r'test result: ok\. [1-9]', r.stdout), r.stdout[-500:]


for i in range(max(forks, colds)):
    m = timed('fork', lambda: fork(point, f'judge-time-{i}'))
    try:
        if i < forks: timed('tests_in_fork', lambda: tests(m))
        if i < colds: timed('cold_build_and_tests', lambda: tests(m, 'CARGO_TARGET_DIR=/srv/cold '))
    finally:
        sh('vx', 'machine', 'stop', m, check=False); sh('vx', 'machine', 'wait', m, 'stopped', check=False)
        sh('vx', 'machine', 'remove', '--disks', 'all', m, check=False)
print(json.dumps({**out, 'median': {k: median(v) for k, v in out.items() if v}}, indent=1))
