#!/usr/bin/env python3
"""Put each bug in its own Virtax point, then check the judge on the server: no fix must earn 0 and the reference fix 1.

  . server/connect.sh && ROUND_PROJECT=bugs PYTHONPATH=rl python3 rl/bake.py        writes .nano/bug-points.json
"""
import io, json, subprocess, tarfile, tempfile
from concurrent.futures import ThreadPoolExecutor
from bugs import BUGS, DIR
from env import H, capture, fork, remove, reward, room, sh


def vx(*a, **k): return json.loads(sh('vx', *a, '--json', **k).stdout)


def push(m, bug):
    with tempfile.TemporaryDirectory() as d:
        bug.write(d); b = io.BytesIO()
        with tarfile.open(fileobj=b, mode='w') as t: t.add(d, arcname='.')
    r = subprocess.run(['vx', 'machine', 'exec', '--no-terminal', '--input', m, '--', 'sh', '-ec', f'mkdir -p {DIR}; cd {DIR}; tar xf - --no-same-owner; chmod 755 .; echo __pycache__/ > .gitignore; '
                        'git init -q -b main; git add -A; git -c user.name=interleave -c user.email=interleave@localhost commit -qm start'], input=b.getvalue(), capture_output=True)
    if r.returncode: raise RuntimeError(r.stderr.decode()[-300:])


def patch_of(bug):
    with tempfile.TemporaryDirectory() as d:
        g = lambda *a: subprocess.run(['git', '-C', d, '-c', 'user.name=x', '-c', 'user.email=x@localhost', *a], capture_output=True, text=True, check=True).stdout
        bug.write(d); g('init', '-q'); g('add', '-A'); g('commit', '-qm', 'x'); bug.write(d, fixed=True); return g('diff')


def bake(base, bug):
    m = fork(base, f'bug-{bug.name}')
    try: push(m, bug); point = capture(m, f'bug-{bug.name}'); sh('vx', 'point', 'wait', point)
    finally: remove(m)
    return bug.name, point, reward(point, f'{bug.name}-none', '', bug), reward(point, f'{bug.name}-fix', patch_of(bug), bug)


room(); saved = H / '.nano/bug-points.json'; have = json.loads(saved.read_text()) if saved.exists() else {}
todo = [b for b in BUGS if b.name not in have]  # bugs that already have a point keep it
disk = vx('disk', 'from-image', 'docker.io/library/python:3.13', '--name', 'bugs-boot')['id']; sh('vx', 'disk', 'wait', disk)
m = json.loads(sh('vx', 'machine', 'create', disk, '--name', 'bugs-source', '--cpus', '1', '--memory', '512M', '--json', '--', 'sleep', 'infinity').stdout)['id']
sh('vx', 'machine', 'wait', m, 'running'); base = capture(m, 'bugs-base'); sh('vx', 'point', 'wait', base)
try:
    with ThreadPoolExecutor(12) as pool: done = list(pool.map(lambda b: bake(base, b), todo))
finally: remove(m)
wrong = [(n, a, b) for n, _, a, b in done if (a['reward'], b['reward']) != (0, 1)]; bad = {n for n, *_ in wrong}
saved.write_text(json.dumps(have | {n: p for n, p, *_ in done if n not in bad}, indent=1))
print(len(done), 'new points,', len(wrong), 'judged wrongly', *wrong, sep='\n' if wrong else ' ')
