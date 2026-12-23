#!/usr/bin/env python3
"""One round: N agents each fix the bug in their own Virtax fork; fresh forks then judge every patch.

  . server/connect.sh && round/round.py POINT ROUND_NAME [HOW_MANY]
"""
import importlib, json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from nano import Nano

H = Path(__file__).resolve().parent.parent
OUT = H / 'attempts'
MODEL = os.environ.get('ROUND_MODEL')
os.environ['FORK_BRIDGE_MACHINES'] = str(H / '.nano/machines')
P = importlib.import_module(os.environ.get('ROUND_PROJECT', 'shop'))  # what to fix, and how to judge it

WHERE = f'Your tools act on a remote machine, and the project is in {P.DIR} there. Your session folder is only a local placeholder: do not use it. '


def sh(*a, check=True, **k):
    r = subprocess.run([str(x) for x in a], capture_output=True, text=True, **k)
    if check and r.returncode: raise RuntimeError(f'{a[:4]}: {r.stderr[-400:] or r.stdout[-400:]}')
    return r


def inside(m, script, input=None, check=True):
    return sh('vx', 'machine', 'exec', '--no-terminal', *(['--input'] if input is not None else []), '--cwd', P.DIR, '--timeout', '600s',
              m, '--', 'sh', '-c', script, input=input, check=check)


def fork(point, name): return sh(H / 'server/fork.sh', point, name).stdout.strip()


def remove(m):
    """For machines nobody needs again: end it at once and take its disks too."""
    sh('vx', 'machine', 'stop', '--force', m, check=False); sh('vx', 'machine', 'wait', m, 'stopped', check=False)
    sh('vx', 'machine', 'remove', '--disks', 'all', m, check=False)


def room():
    """Virtax gives running machines no more disk once its pool is about half full, and they hang. Stop well before that."""
    for n in json.loads(sh('vx', 'node', 'list', '--json').stdout)['members']:
        if n.get('pool') and n['poolFree'] < 0.6 * n['pool']: sys.exit(f'the Virtax pool on {n.get("name")} is {100 - 100 * n["poolFree"] // n["pool"]}% full: remove old machines and points first')


def judge(point, name, patch, order, check=None):
    """Apply the patch to a fork nobody has touched, then check it. Returns {check: passed}."""
    m = fork(point, f'judge-{name}-{order}')
    try:
        ok = (check or P.check)(lambda script, **k: inside(m, script, **k), patch, order)
        return ok
    finally:
        remove(m)


def judge_all(pool, point, patches):
    """Two fresh forks per patch, one for each variant. A check counts only if it holds in both."""
    jobs = {n: [pool.submit(judge, point, n, p, o) for o in P.VARIANTS] for n, p in patches.items() if p or n.endswith('control')}
    out = {}
    for n, p in patches.items():
        runs = [j.result() for j in jobs[n]] if n in jobs else [{}]
        checks = {k: all(r[k] for r in runs) for k in runs[0]}
        out[n] = dict(checks=checks, passed=bool(checks) and all(checks[k] for k in P.REQUIRED), score=sum(checks.values()), lines=changed(p))
    return out


def changed(patch): return sum(l[:1] in ('+', '-') and l[:3] not in ('+++', '---') for l in patch.splitlines())


def best(judged):
    """Most checks passed, then the smallest patch."""
    ok = [n for n, j in judged.items() if j['passed']]
    return min(ok, key=lambda n: (-judged[n]['score'], judged[n]['lines'], n)) if ok else None


def answer(nano, cid, ask):
    """Agents sometimes ask which copy to edit. Answer only that, when exactly one choice names the fork's folder."""
    picks = [(q['id'], [o for o in q.get('options', []) if P.DIR in o]) for q in ask.get('questions', [])]
    if not picks or any(len(o) != 1 for _, o in picks): return False
    nano.call('respond_to_input', chat=cid, request_id=ask['requestId'], answers=[dict(question_id=i, labels=o) for i, o in picks])
    return True


def finish(nano, cid, tree, name, start, since=None):
    """Wait for the chat's reply, then copy the machine's changes out as a patch."""
    since, answered = start * 1000 if since is None else since, set()
    while True:  # wait_for_turn can answer before a new chat's first turn has started, so watch the reply itself
        now = nano.call('get_chat', chat=cid); last = now.get('lastMessage') or {}
        ask = now.get('pendingInput') or {}
        if now['status'] == 'awaitingInput' and ask.get('requestId') not in answered:
            if not answer(nano, cid, ask): break
            answered.add(ask['requestId'])
        if now['status'] == 'errored': break
        if now['status'] not in ('working', 'awaitingInput') and last.get('role') == 'assistant' and last.get('status') != 'streaming' and last['createdAt'] > since: break
        if time.time() - start > P.LIMIT: nano.call('interrupt_chat', chat=cid); now['status'] = 'out of time'; break  # keep whatever it has done
        time.sleep(1)
    sh(H / 'bridge/fork-bridge', 'export', tree)
    patch = sh('git', '-C', tree, 'diff', 'HEAD', '--binary').stdout
    (OUT / f'{name}.patch').write_text(patch)
    return dict(chat=cid, status=now['status'], tools=last.get('tools'), said=(last.get('text') or '')[-600:], secs=round(time.time() - start, 1)), patch


def bind(tree, m): sh(H / 'bridge/fork-bridge', 'bind', tree, 'vx', m, P.DIR)


def attempt(nano, point, rnd, way, extra):
    name, start = f'{rnd}-{way}', time.time()
    tree, m = OUT / name, fork(point, name)
    bind(tree, m)
    chat = nano.call('create_chat', device=nano.call('whoami')['localDeviceId'], harness='graff', model=MODEL, title=name,
                     cwd=str(tree), sandbox='danger-full-access', prompt=P.TASK + WHERE + extra)
    info, patch = finish(nano, chat.get('chatId') or chat.get('id') or chat['chat']['id'], tree, name, start)
    return dict(machine=m, **info), patch


def gather(runs):
    infos, patches = {}, {}
    for n, f in runs.items():
        try: infos[n], patches[n] = f.result()
        except Exception as e: infos[n], patches[n] = dict(error=str(e)[-500:]), ''
    return infos, patches


def report(rnd, point, infos, patches, judged, **more):
    r = dict(round=rnd, point=point, best=best({n: j for n, j in judged.items() if not n.endswith('control')}), **more,
             control=judged.get(f'{rnd}-control'), attempts={n: {**infos.get(n, {}), **judged[n]} for n in patches if not n.endswith('control')})
    (OUT / f'{rnd}.json').write_text(json.dumps(r, indent=1))
    for n, j in judged.items(): print(f'{n:16} {"PASS" if j["passed"] else "fail"} {j["score"]}/{len(j["checks"]) or "?"} {j["lines"]:3} lines  {infos.get(n, {}).get("secs", "")}  failed: {[k for k, v in j["checks"].items() if not v]} {infos.get(n, {}).get("error", "")}')
    print('best:', r['best'], {k: v for k, v in more.items() if k.endswith('secs')})
    return r


def main():
    point, rnd = sys.argv[1:3]; ways = P.WAYS[:int(sys.argv[3]) if len(sys.argv) > 3 else len(P.WAYS)]
    if not MODEL: sys.exit('set ROUND_MODEL in config')
    room()
    OUT.mkdir(exist_ok=True); nano, t0 = Nano(), time.time()
    for way, _ in ways: sh('git', '-C', P.REPO, 'worktree', 'add', '-q', '-b', f'{rnd}-{way}', OUT / f'{rnd}-{way}', 'main')
    with ThreadPoolExecutor(P.AT_ONCE) as pool:
        infos, patches = gather({f'{rnd}-{w}': pool.submit(attempt, nano, point, rnd, w, x) for w, x in ways}); t1 = time.time()
        judged = judge_all(pool, point, {**patches, f'{rnd}-control': ''})
    report(rnd, point, infos, patches, judged, attempts_secs=round(t1 - t0, 1), judges_secs=round(time.time() - t1, 1))


if __name__ == '__main__': main()
