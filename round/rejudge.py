#!/usr/bin/env python3
"""Judge a finished round's saved patches again: rejudge.py POINT ROUND_NAME"""
import json, sys, time
from concurrent.futures import ThreadPoolExecutor
from round import OUT, judge_all, report
point, rnd = sys.argv[1:3]
saved = json.loads((OUT / f'{rnd}.json').read_text()); old = saved['attempts']
CHECKS = ('checks', 'passed', 'score', 'lines')
infos = {a['name']: {k: v for k, v in a.items() if k not in ('name', 'why', 'passed', 'lines')} for a in old} if isinstance(old, list) else {n: {k: v for k, v in a.items() if k not in CHECKS} for n, a in old.items()}
patches = {n: (OUT / f'{n}.patch').read_text() for n in infos}; t = time.time()
with ThreadPoolExecutor(10) as pool: judged = judge_all(pool, point, {**patches, f'{rnd}-control': ''})
report(rnd, point, infos, patches, judged, **{k: saved[k] for k in ('seed', 'parent', 'parent_chat_unchanged', 'attempts_secs') if k in saved}, judges_secs=round(time.time() - t, 1))
