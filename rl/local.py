#!/usr/bin/env python3
"""Let an open model on this Mac work in the environment, and see how often it passes.

  .venv/bin/python rl/local.py POINT NAME [ATTEMPTS] [--think] [--read-first FILE] [--adapter DIR]

--read-first makes opening FILE the first step and leaves the rest to the model, to see what that one step is worth.

Every attempt is saved with its exact tokens, which ones the model wrote, and their log-probabilities: what a trainer needs.
"""
import json, os, queue, re, sys, threading, time
from concurrent.futures import Future, ThreadPoolExecutor
from env import Env, P, room
from round import OUT

MODEL = os.environ.get('LOCAL_MODEL', 'Qwen/Qwen3-4B')
TURNS, PER_TURN, TOTAL, SHOWN = 12, dict(think=3000, plain=800), 20000, 6000  # tool turns; tokens per turn; tokens in all; characters of tool output shown
CALL = re.compile(r'<tool_call>\s*(.*?)\s*</tool_call>', re.S)


class Brain:
    """One model, many attempts at once. Attempts join and leave the batch as their turns start and finish."""

    def __init__(self, model=MODEL, adapter=None, temp=0.8, top_p=0.95):
        self.q, self.ready = queue.Queue(), Future(); self.temp, self.top_p = temp, top_p
        threading.Thread(target=self._run, args=(model, adapter), daemon=True).start()
        self.tok = self.ready.result()

    def write(self, tokens, limit, cache=None):
        f = Future(); self.q.put((tokens, limit, cache, f)); return f.result()

    def do(self, change):
        """Run CHANGE(model) on the model's own thread, once nothing is being written."""
        f = Future(); self.q.put((change, None, None, f)); return f.result()

    def _run(self, name, adapter):
        try:
            import mlx.core as mx
            from mlx_lm import load
            from mlx_lm.generate import BatchGenerator
            from mlx_lm.sample_utils import make_sampler
            mx.set_cache_limit(8 << 30); mx.set_memory_limit(64 << 30)  # else MLX keeps every buffer it frees, and a long run fills the Mac
            model, tok = load(name, adapter_path=adapter)
            gen = BatchGenerator(model, stop_tokens=[[t] for t in tok.eos_token_ids], sampler=make_sampler(self.temp, self.top_p))
        except Exception as e: return self.ready.set_exception(e)
        self.ready.set_result(tok); busy = {}
        while True:
            while not busy or not self.q.empty():
                tokens, limit, cache, f = self.q.get()
                if callable(tokens):
                    assert not busy, 'the model can only be changed between attempts'
                    try: f.set_result(tokens(model))
                    except Exception as e: f.set_exception(e)
                    continue
                kept, past = cache or (None, [])
                uid, = gen.insert([tokens[len(past):]], [limit], caches=[kept] if kept else None, all_tokens=[past] if kept else None)
                busy[uid] = ([], [], f)
            try: answers = gen.next_generated()
            except Exception as e:
                for *_, f in busy.values(): f.set_exception(e)
                return
            chances = mx.stack([r.logprobs[r.token] for r in answers]).tolist() if answers else []  # one read for the whole batch: reading each alone is 4 times slower
            for r, lp in zip(answers, chances):
                toks, lps, f = busy[r.uid]; toks.append(r.token); lps.append(lp)  # the stop token counts: ending a turn is a choice too
                if r.finish_reason: del busy[r.uid]; f.set_result((toks, lps, r.finish_reason, (r.prompt_cache, r.all_tokens)))


def calls_in(text):
    for raw in CALL.findall(text):
        try: c = json.loads(raw); yield c['name'], dict(c.get('arguments') or {})
        except (ValueError, KeyError, TypeError): yield None, raw


def attempt(brain, env, think=False, first=None):
    """Run until the model stops calling tools. The token list only ever grows, so what is trained on is what the model saw."""
    tok, start = brain.tok, time.time()
    tools = [dict(type='function', function=dict(name=t['name'], description=t['description'], parameters=t['inputSchema'])) for t in env.specs]
    tokens = tok.apply_chat_template(env.messages[:1], tools=tools, add_generation_prompt=True, enable_thinking=think)
    wrote, lps, cache, why, did = [0] * len(tokens), [0.0] * len(tokens), None, 'turns', []
    turns, ever = [], set()
    opening = '<|im_start|>assistant\n' + ('' if think else '<think>\n\n</think>\n\n')
    for turn in range(TURNS):
        room = min(PER_TURN['think' if think else 'plain'], TOTAL - len(tokens))
        if room < 50: why = 'tokens'; break
        given = turn == 0 and first
        if given: new = tok.encode('<tool_call>\n' + json.dumps(dict(name='read_file', arguments=dict(path=first))) + '\n</tool_call><|im_end|>', add_special_tokens=False); lp, end = [0.0] * len(new), 'stop'
        else: new, lp, end, cache = brain.write(tokens, room, cache)
        tokens += new; wrote += [0 if given else 1] * len(new); lps += lp  # a step it was given is not one it chose
        said = tok.decode(new); out = []
        if end == 'length': why = 'turn too long'; break
        for name, args in calls_in(said.split('</think>')[-1]):
            if name is None: out.append('That tool call was not valid JSON.'); continue
            did.append([name, str(args.get('command') or args.get('path') or '')])
            try: text, _ = env.step(name, **args)
            except TypeError: text = 'The arguments must be a JSON object.'
            out.append(text if len(text) <= SHOWN else text[:SHOWN // 2] + '\n[... cut ...]\n' + text[-SHOWN // 2:])
        if not out: why = 'done'; break
        if said not in ever and any(o == 'ok' for o in out): turns = []  # a new edit that worked is progress, so running the tests again is not a loop
        ever.add(said); turns.append((said, *out))
        if turns.count(turns[-1]) >= 3: why = 'stuck'; break  # the same words and the same answer for the third time
        reply = tok.encode('\n<|im_start|>user\n' + '\n'.join(f'<tool_response>\n{o}\n</tool_response>' for o in out) + '<|im_end|>\n' + opening, add_special_tokens=False)
        tokens += reply; wrote += [0] * len(reply); lps += [0.0] * len(reply)
    return dict(tokens=tokens, wrote=wrote, logprobs=lps, turns=turn + 1, ended=why, did=did, wrote_tokens=sum(wrote), secs=round(time.time() - start, 1))


def run(brain, point, name, think=False, first=None):
    with Env.reset(point) as env:
        r = attempt(brain, env, think, first); patch = env.patch(); r.update(env.score(), name=name, patch=patch)
    (OUT / f'{name}.local.json').write_text(json.dumps(r)); return r


def main():
    args = sys.argv[1:]; think = '--think' in args; first = adapter = None
    if think: args.remove('--think')
    if '--read-first' in args: i = args.index('--read-first'); first = args[i + 1]; del args[i:i + 2]
    if '--adapter' in args: i = args.index('--adapter'); adapter = args[i + 1]; del args[i:i + 2]
    point, name = args[:2]; n = int(args[2]) if len(args) > 2 else 1
    OUT.mkdir(exist_ok=True); room(); brain, t0 = Brain(adapter=adapter), time.time()
    with ThreadPoolExecutor(min(n, P.AT_ONCE)) as pool:
        jobs = [pool.submit(run, brain, point, f'{name}-{i + 1}', think, first) for i in range(n)]; won = ran = 0
        for i, j in enumerate(jobs):
            try: r = j.result()
            except Exception as e: print(f'{name}-{i + 1} did not run: {str(e)[-200:]}', flush=True); continue
            ran += 1; won += r['reward']
            print(r['name'], 'PASS' if r['reward'] else 'fail', f'{sum(r["checks"].values())}/{len(r["checks"])}', f'{r["turns"]} turns, {r["wrote_tokens"]} tokens written, {r["secs"]}s, {r["ended"]}',
                  'missed:', [k for k in P.REQUIRED if not r['checks'][k]], 'no change' if not r['patch'] else '', flush=True)
    print(f'{won} of {ran} passed, {time.time() - t0:.0f}s')


if __name__ == '__main__': main()
