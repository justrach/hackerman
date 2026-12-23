#!/usr/bin/env python3
"""Which step of an attempt won it, or lost it?

  python3 rl/values.py record POINT NAME [HOW_MANY]           agents work from POINT; every step is captured; every patch is judged
  python3 rl/values.py branch POINT ATTEMPT [ROLLS] [STEP..]  from each step, restart ROLLS agents with the machine and chat as they were

The value of a step is the share of its restarts that end in a patch passing the hidden checks.
"""
import json, os, sys, time, uuid
from concurrent.futures import ThreadPoolExecutor
from env import H, P, bind, remove, reward, room, sh
from nano import Nano, import_session
from round import MODEL, OUT, WHERE, finish, fork
from round2 import session_of

STEPS, CARRY_ON = H / '.nano/steps', 'Carry on.'
AT_ONCE = int(os.environ.get('ROLLS_AT_ONCE', P.AT_ONCE))


def worktree(name): sh('git', '-C', P.REPO, 'worktree', 'add', '-q', '-b', name, OUT / name, 'main'); return OUT / name


def new_chat(nano, tree, name, prompt):
    c = nano.call('create_chat', device=nano.call('whoami')['localDeviceId'], harness='graff', model=MODEL, title=name,
                  cwd=str(tree), sandbox='danger-full-access', prompt=prompt)
    return c.get('chatId') or c.get('id') or c['chat']['id']


def record(nano, point, name):
    tree, start, m = OUT / name, time.time(), fork(point, name)
    STEPS.mkdir(exist_ok=True); (STEPS / f'{m}.jsonl').touch(); bind(tree, m)
    info, patch = finish(nano, new_chat(nano, tree, name, P.TASK + WHERE), tree, name, start)
    r = dict(name=name, machine=m, origin=point, **info, **reward(point, name, patch))
    (OUT / f'{name}.json').write_text(json.dumps(r, indent=1)); return r


def steps_of(name):
    """Line the captures up with the chat: one entry per assistant turn that used tools, with the machine right after it."""
    r = json.loads((OUT / f'{name}.json').read_text()); src = OUT / name
    msgs = json.loads((src / f'.graff/sessions/{session_of(src)}.session.json').read_text())['messages']
    log = [json.loads(l) for l in (STEPS / f'{r["machine"]}.jsonl').read_text().splitlines()]
    at, point, out = 0, r['origin'], []
    for i, m in enumerate(msgs):
        uses = [b for b in m['content'] if b['type'] == 'tool_use'] if m['role'] == 'assistant' and isinstance(m['content'], list) else []
        if not uses: continue
        did, due = [], []
        for u in uses:
            tool, args = u['name'].split('__')[-1], u['input']; arg = args.get('command') or args.get('path')
            due += [(k, arg) for k in dict(run_command=['run'], read_file=['read'], write_file=['write'], edit_file=['read', 'write']).get(tool, [])]
            did.append(f'{tool} {arg}')
        while at < len(log) and (log[at]['kind'], log[at]['arg']) in due:  # calls made in one turn can run in any order
            if log[at]['point'] == 'failed': raise RuntimeError(f'{name}: a capture failed at {log[at]["arg"]}')
            due.remove((log[at]['kind'], log[at]['arg'])); point = log[at]['point'] or point; at += 1
        got = {b.get('tool_use_id') for b in msgs[i + 1]['content'] if b['type'] == 'tool_result'}
        if got != {u['id'] for u in uses}: raise RuntimeError(f'{name}: message {i + 1} does not answer every tool call')
        out.append(dict(step=len(out) + 1, keep=i + 2, point=point, did=did))
    if at != len(log): raise RuntimeError(f'{name}: {len(log) - at} captures do not match the chat')
    return r, out


def rewind(src, keep, tree, name):
    """Copy the chat's first KEEP messages into TREE as a new session. Nothing later goes with it."""
    old, new, a, b = session_of(src), f'{name}-{uuid.uuid4().hex[:8]}', src / '.graff/sessions', tree / '.graff/sessions'
    b.mkdir(parents=True)
    s = json.loads((a / f'{old}.session.json').read_text())
    s.update(parent=old, title=name, workspace=str(tree), cache_key=str(uuid.uuid4()), prompt_cache_key=str(uuid.uuid4()), messages=s['messages'][:keep], todos=[], goal=None)
    (b / f'{new}.session.json').write_text(json.dumps(s))
    for end in ('.transcript.jsonl', '.transcript.idx.jsonl'):
        (b / (new + end)).write_text(''.join((a / (old + end)).read_text().splitlines(True)[:keep]))
    r = import_session(str(tree), new)
    if 'ok' not in r: raise RuntimeError(str(r)[:300])
    return f'ext-graff-{new}'


def roll(nano, src, origin, step, name):
    """One restart: fork the machine at STEP, rewind a copy of the chat to match, let the agent finish, judge what it made."""
    start, tree, m = time.time(), OUT / name, None
    try:
        m = fork(step['point'], name); bind(tree, m)
        if step['step'] == 0: cid, since = new_chat(nano, tree, name, P.TASK + WHERE), None
        else:
            cid = rewind(src, step['keep'], tree, name)
            for tries in range(50):  # an imported chat can take a moment to appear
                try: last = nano.call('get_chat', chat=cid).get('lastMessage') or {}; break
                except RuntimeError:
                    if tries == 49: raise
                    time.sleep(0.2)
            since = max(start * 1000, last.get('createdAt', 0))
            nano.call('send_message', chat=cid, text=CARRY_ON, mode='run')
        info, patch = finish(nano, cid, tree, name, start, since)
        if info['status'] == 'errored': raise RuntimeError(info['said'] or 'the agent stopped with an error')
        return dict(name=name, **info, **reward(origin, name, patch))
    except Exception as e: return dict(name=name, error=str(e)[-400:])  # a broken run is not a failed one, so it is left out of the value
    finally:
        if m: remove(m)


def main():
    how, point, name, *rest = sys.argv[1:]; OUT.mkdir(exist_ok=True); room(); nano, t0 = Nano(), time.time()
    if how == 'record':
        names = [f'{name}-{i + 1}' for i in range(int(rest[0]) if rest else 4)]
        for n in names: worktree(n)
        with ThreadPoolExecutor(AT_ONCE) as pool:
            for r in pool.map(lambda n: record(nano, point, n), names):
                print(r['name'], 'PASS' if r['reward'] else 'fail', f'{r["score"]:.2f}', f'{len(steps_of(r["name"])[1])} steps', f'{r["secs"]}s', r['status'], [k for k, v in r['checks'].items() if not v], flush=True)
        return print(f'{time.time() - t0:.0f}s')
    got, steps = steps_of(name); rolls = int(rest[0]) if rest else 4
    steps = [s for s in [dict(step=0, point=point, did=[])] + steps if len(rest) < 2 or str(s['step']) in rest[1:]]
    tag = uuid.uuid4().hex[:4]
    jobs = [(s, f'{name}-s{s["step"]}-{tag}{i}') for i in range(rolls) for s in steps]
    for _, n in jobs: worktree(n)
    for p in {s['point'] for s in steps}: sh('vx', 'point', 'wait', p)
    with ThreadPoolExecutor(AT_ONCE) as pool: done = list(pool.map(lambda j: roll(nano, OUT / name, point, *j), jobs))
    for s in steps:
        s['rolls'] = [d for (t, _), d in zip(jobs, done) if t is s]; ok = [d['reward'] for d in s['rolls'] if 'reward' in d]
        s.update(ran=len(ok), won=sum(ok), value=sum(ok) / len(ok) if ok else None)
        print(f'step {s["step"]:2}  {s["won"]}/{s["ran"]}  {"; ".join(s["did"])[:110]!r}', *{d['error'][:160] for d in s['rolls'] if 'error' in d})
    f = OUT / f'{name}-values-{tag}.json'; f.write_text(json.dumps(dict(attempt=name, reward=got['reward'], checks=got['checks'], secs=round(time.time() - t0, 1), steps=steps), indent=1))
    print(f'{time.time() - t0:.0f}s', f)


if __name__ == '__main__': main()
