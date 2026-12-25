#!/usr/bin/env python3
"""Second round: branch the best attempt (machine and chat) into three children, and let one failed attempt retry.

  . server/connect.sh && python3 round/round2.py POINT FIRST_ROUND NEW_ROUND [FAILED_ATTEMPT]
"""
import json, sys, time, uuid
from concurrent.futures import ThreadPoolExecutor
from nano import Nano, import_session
from round import P, OUT, bind, finish, fork, gather, judge_all, report, sh

RULES = ('Only the changes to files in /srv/shop are shipped, as a patch onto a copy of this shop as it was before you started. That copy '
         'is already running with its existing /var/lib/shop.db, and it reloads booking.py on every booking but no other file. Anything you '
         'change by hand in the live database is not shipped. Do not change test_booking.py, do not call /book, and do not restart the shop. '
         'A buyer who saw no tickets must still be refused, and existing rows must be kept.')
NEXT = ('Your last fix passed every check, so keep it. New requirement: the database itself must also refuse to take event.remaining below '
        'zero, both in a newly created shop and in the one already running, from its next booking on. ' + RULES + ' ')
WAYS = [('open', ''),
        ('small', 'Keep the patch as small as you can.'),
        ('test', 'Prove it first: in a temporary copy of the database in its old form, show that the guard gets added and that no rows are lost.')]
RETRY = ('Your patch was applied to an untouched copy of the shop. It passed test_booking.py, but both waiting buyers were still sold the last '
         'ticket and remaining went to -1, because the running database there never got your constraint: you had added it by hand here. Fix it so '
         'the patch alone is enough. The database must refuse to go below zero, in a new shop and in the running one from its next booking on. ' + RULES)


def session_of(tree):
    files = sorted((tree / '.graff/sessions').glob('*.session.json'), key=lambda p: p.stat().st_mtime)
    return files[-1].name.removesuffix('.session.json')


def branch_chat(nano, src, tree, name):
    """Copy the saved session into the child's worktree under a new name, and make a nanoharness chat that resumes it."""
    old, new, a, b = session_of(src), f'{name}-{uuid.uuid4().hex[:8]}', src / '.graff/sessions', tree / '.graff/sessions'
    b.mkdir(parents=True)
    s = json.loads((a / f'{old}.session.json').read_text())
    s.update(parent=old, title=name, workspace=str(tree), cache_key=str(uuid.uuid4()), prompt_cache_key=str(uuid.uuid4()))
    (b / f'{new}.session.json').write_text(json.dumps(s))
    for end in ('.transcript.jsonl', '.transcript.idx.jsonl'): (b / (new + end)).write_bytes((a / (old + end)).read_bytes())
    r = import_session(str(tree), new)
    if 'ok' not in r: raise RuntimeError(str(r)[:300])
    for tries in range(50):  # an imported chat can take a moment to appear
        try: nano.call('get_chat', chat=f'ext-graff-{new}'); break
        except RuntimeError:
            if tries == 49: raise
            time.sleep(0.2)
    return f'ext-graff-{new}', new, len(s['messages'])


def child(nano, seed, src, name, extra):
    start, tree, m = time.time(), OUT / name, fork(seed, name)
    bind(tree, m)
    cid, session, had = branch_chat(nano, src, tree, name)
    copied = (nano.call('get_chat', chat=cid).get('lastMessage') or {}).get('createdAt')  # importing stamps the parent's messages with the current time, so wait for a reply after them
    nano.call('send_message', chat=cid, text=NEXT + extra, mode='run')
    info, patch = finish(nano, cid, tree, name, start, copied)
    a = json.loads((src / f'.graff/sessions/{session_of(src)}.session.json').read_text())['messages']
    kids = tree / '.graff/sessions'
    b = json.loads((kids / f'{session}.session.json').read_text())['messages']
    return dict(machine=m, session=session, inherited=had, now=len(b), history_kept=b[:had] == a[:had] and len(b) > had,
                only_session=[p.name for p in kids.glob('*.session.json')] == [f'{session}.session.json'], **info), patch


def retry(nano, old, name):
    start = time.time(); nano.call('send_message', chat=old['chat'], text=RETRY, mode='run')
    info, patch = finish(nano, old['chat'], OUT / name.replace('+', ''), name, start)
    return dict(machine=old['machine'], **info), patch


def main():
    point, first, rnd = sys.argv[1:4]; failed = sys.argv[4] if len(sys.argv) > 4 else None
    old, nano, t0 = json.loads((OUT / f'{first}.json').read_text()), Nano(), time.time()
    top = old['best']; src = OUT / top
    seed = json.loads(sh('vx', 'machine', 'capture', old['attempts'][top]['machine'], '--name', f'best-of-{first}', '--json').stdout)['id']
    sh('vx', 'point', 'wait', seed)
    before = (src / f'.graff/sessions/{session_of(src)}.session.json').read_bytes()
    for w, _ in WAYS: sh('git', '-C', P.REPO, 'worktree', 'add', '-q', '-b', f'{rnd}-{w}', OUT / f'{rnd}-{w}', 'main')
    with ThreadPoolExecutor(12) as pool:
        runs = {f'{rnd}-{w}': pool.submit(child, nano, seed, src, f'{rnd}-{w}', x) for w, x in WAYS}
        if failed: runs[failed + '+'] = pool.submit(retry, nano, old['attempts'][failed], failed + '+')
        infos, patches = gather(runs); t1 = time.time()
        # The previous best competes too, so a round that improves nothing keeps it.
        judged = judge_all(pool, point, {top: (OUT / f'{top}.patch').read_text(), **patches, f'{rnd}-control': ''})
    infos[top] = {k: v for k, v in old['attempts'][top].items() if k in ('machine', 'chat')}
    report(rnd, point, infos, {top: '', **patches}, judged, seed=seed, parent=top,
           parent_chat_unchanged=(src / f'.graff/sessions/{session_of(src)}.session.json').read_bytes() == before,
           attempts_secs=round(t1 - t0, 1), judges_secs=round(time.time() - t1, 1))
    for n, i in infos.items(): print(n, {k: i.get(k) for k in ('inherited', 'now', 'history_kept', 'only_session') if k in i}, '|', (i.get('said') or '')[-220:].replace('\n', ' '))


if __name__ == '__main__': main()
