#!/usr/bin/env python3
"""Let a round's unfinished or failed attempts carry on in the same chat and fork, then judge them.

  . server/connect.sh && python3 round/resume.py POINT ROUND_NAME ATTEMPT...
"""
import json, sys, time
from concurrent.futures import ThreadPoolExecutor
from nano import Nano
from round import OUT, P, bind, finish, gather, judge_all, report, sh

point, rnd, names = sys.argv[1], sys.argv[2], sys.argv[3:]
saved = json.loads((OUT / f'{rnd}.json').read_text()); nano = Nano()
listed = nano.call('list_chats'); listed = listed.get('chats', listed)
machines = json.loads(sh('vx', 'machine', 'list', '--json').stdout); machines = machines.get('machines', machines) if isinstance(machines, dict) else machines


def go(name):
    start, tree = time.time(), OUT / name
    m = next(x['id'] for x in machines if x['name'] == name); bind(tree, m)
    cid = next(c['id'] for c in listed if c['title'] == name)
    if nano.call('get_chat', chat=cid)['status'] == 'awaitingInput':  # it only needs its question answered
        info, patch = finish(nano, cid, tree, name, start, since=0)
        return dict(machine=m, answered=True, **info), patch
    failed = [k for k, v in saved['attempts'][name].get('checks', {}).items() if not v]
    nano.call('send_message', chat=cid, mode='run', text='You stopped before the fix was finished. Your work so far is still in ' + P.DIR + '. '
              'You have read enough: make the change now, run the tests, and finish.' + (f' Checks that failed on your work so far: {", ".join(failed)}.' if failed else ''))
    info, patch = finish(nano, cid, tree, name, start)
    return dict(machine=m, resumed=True, **info), patch


t0 = time.time()
with ThreadPoolExecutor(P.AT_ONCE) as pool:
    infos, patches = gather({n: pool.submit(go, n) for n in names}); t1 = time.time()
    for n in saved['attempts']:
        if n not in patches: patches[n] = (OUT / f'{n}.patch').read_text(); infos[n] = saved['attempts'][n]
    judged = judge_all(pool, point, {**patches, f'{rnd}-control': ''})
report(rnd, point, infos, patches, judged, first_attempts_secs=saved.get('attempts_secs'), resumed_secs=round(t1 - t0, 1), judges_secs=round(time.time() - t1, 1))
