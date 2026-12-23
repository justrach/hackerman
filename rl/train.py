#!/usr/bin/env python3
"""Train an open model on the hidden checks, and measure it on bugs it never trained on.

  python rl/train.py eval NAME [--rolls N] [--adapter DIR] [--only larger]     pass rate on each set of bugs
  python rl/train.py train NAME [--iters N]                    writes the trained adapter to .nano/adapters/NAME; run it again to carry on after a stop

Run with .venv/bin/python and ROUND_PROJECT=bugs, after rl/bake.py. The method is a plain policy gradient: several attempts
at the same bug, each compared with the average of its group. The only reward is 1 if the hidden checks pass, else 0.
"""
import argparse, json, random, re, statistics, subprocess, time
from concurrent.futures import ThreadPoolExecutor
from bugs import SETS, TASKS, TRAIN
from env import H, Env, room
from local import OUT, Brain, attempt

POINTS = json.loads((H / '.nano/bug-points.json').read_text())
AT_ONCE, LORA, LR, CLIP = 16, dict(rank=16, scale=10.0, dropout=0.0), 2e-5, 0.2
LAYERS = 18  # the last half of the model


def one(brain, name):
    """One attempt at one bug. An attempt that changed nothing cannot pass, so it is not sent to a judge."""
    try:
        with Env.reset(POINTS[name], TASKS[name]) as env:
            r = attempt(brain, env); patch = env.patch()
            r.update(env.score() if patch else dict(reward=0, checks={}), task=name, patch=patch); r['looked'] = looked(r)
        return r
    except Exception as e: return dict(task=name, error=str(e)[-300:])  # a broken run is left out, not counted as a failure


def many(brain, names):
    with ThreadPoolExecutor(AT_ONCE) as pool: runs = list(pool.map(lambda n: one(brain, n), names))
    good = [r for r in runs if 'error' not in r]
    if len(good) < 0.9 * len(runs): raise RuntimeError(f'{len(runs) - len(good)} of {len(runs)} attempts broke: {[r["error"] for r in runs if "error" in r][:2]}')
    return good


def looked(r):
    """Did it open one of the project's own files, one that exists, before its first edit?"""
    real = [f for f in TASKS[r['task']].files if f != 'test.py' and not f.endswith('__init__.py')]
    for tool, arg in r['did']:
        if tool in ('edit_file', 'write_file'): return False
        if any(f in arg for f in real) or tool == 'run_command' and re.search(r'\b(cat|head|tail|grep|sed)\b.*\*', arg): return True
    return False


def share(runs, key): return sum(bool(r[key]) for r in runs) / len(runs) if runs else 0


def evaluate(a):
    brain, t0 = Brain(adapter=a.adapter), time.time()
    sets = {k: v for k, v in SETS.items() if a.only in k}
    runs = many(brain, [n for k, v in sets.items() for n in v for _ in range(a.rolls if 'held' in k else max(1, a.rolls // 2))])
    for label, group in sets.items():
        mine = [r for r in runs if r['task'] in group]
        print(f'{label}: {sum(r["reward"] for r in mine)} of {len(mine)} passed ({share(mine, "reward"):.0%}), looked first {share(mine, "looked"):.0%}')
        print('  ', '  '.join(f'{n} {sum(r["reward"] for r in mine if r["task"] == n)}/{sum(r["task"] == n for r in mine)}' for n in group))
    (OUT / f'{a.name}.eval.json').write_text(json.dumps(runs)); print(f'{len(runs)} attempts, {time.time() - t0:.0f}s')


def learner(brain):
    """Give the model small trainable layers. Returns a function that takes one training step and one that saves them."""
    import mlx.core as mx, mlx.nn as nn, mlx.optimizers as optim
    from mlx.utils import tree_flatten, tree_map
    from mlx_lm.tuner.utils import linear_to_lora_layers
    opt = optim.Adam(learning_rate=LR)

    def prepare(model):
        model.freeze(); linear_to_lora_layers(model, LAYERS, LORA); mx.eval(model.parameters())
        return sum(v.size for _, v in tree_flatten(model.trainable_parameters()))
    print(f'{brain.do(prepare) / 1e6:.1f}M trainable numbers', flush=True)

    @mx.checkpoint
    def chance(words, hidden, chosen):  # in pieces, because every position scores the whole vocabulary
        lp = nn.log_softmax((hidden @ words.T).astype(mx.float32), axis=-1)
        return mx.take_along_axis(lp, mx.stop_gradient(chosen)[:, None], axis=-1)[:, 0]

    def loss(model, tokens, at, old, edge, scale):
        hidden = model.model(tokens[None, :-1])[0][at]  # only where the model wrote the next token
        lp = mx.concatenate([chance(model.model.embed_tokens.weight, hidden[i:i + 256], tokens[1:][at][i:i + 256]) for i in range(0, len(at), 256)]); ratio = mx.exp(lp - old)
        return -mx.minimum(ratio * edge, mx.clip(ratio, 1 - CLIP, 1 + CLIP) * edge).sum() / scale, (old - lp).sum()

    def step(runs):
        def change(model):
            mx.reset_peak_memory(); layer = type(model.layers[0]); plain = layer.__call__
            def saving(self, *args):  # recompute activations on the way back, to save memory
                def inner(params, *args): self.update(params); return plain(self, *args)
                return mx.checkpoint(inner)(self.trainable_parameters(), *args)
            layer.__call__ = saving
            try:
                total, scale, moved, f = None, sum(r['wrote_tokens'] for r in runs), 0.0, nn.value_and_grad(model, loss)
                for r in runs:
                    at = mx.array([i - 1 for i, w in enumerate(r['wrote']) if w]); old = mx.array([l for l, w in zip(r['logprobs'], r['wrote']) if w])
                    (_, d), g = f(model, mx.array(r['tokens']), at, old, r['edge'], scale)
                    total = g if total is None else tree_map(mx.add, total, g); mx.eval(total, d); moved += d.item()
                total, size = optim.clip_grad_norm(total, 1.0); opt.update(model, total); mx.eval(model.trainable_parameters(), opt.state)
                return moved / scale, size.item(), mx.get_peak_memory() / 1e9
            finally: layer.__call__ = plain; mx.clear_cache()
        return brain.do(change)

    def load(d): brain.do(lambda model: (model.load_weights(str(d / 'adapters.safetensors'), strict=False), mx.eval(model.parameters())))

    def save(d, done):
        d.mkdir(parents=True, exist_ok=True)
        (d / 'adapter_config.json').write_text(json.dumps(dict(fine_tune_type='lora', num_layers=LAYERS, lora_parameters=LORA)))
        brain.do(lambda model: mx.save_safetensors(str(d / 'adapters.safetensors'), dict(tree_flatten(model.trainable_parameters()))))
        (d / 'done').write_text(str(done))
    return step, save, load


def train(a):
    random.seed(a.seed); out = H / '.nano/adapters' / a.name; log = OUT / f'{a.name}.train.jsonl'
    brain = Brain(temp=1.0, top_p=1.0); step, save, load = learner(brain); deck = []  # sampled as is, so the probabilities are the model's own
    first = int((out / 'done').read_text()) if (out / 'done').exists() else 0
    if first: load(out); random.seed(a.seed + first); print('carrying on after round', first, flush=True)  # the optimiser's running averages start afresh
    for it in range(first, a.iters):
        room(); t0 = time.time(); names = []
        while len(names) < a.bugs:
            if not deck: deck = random.sample(TRAIN, len(TRAIN))
            names.append(deck.pop())
        for tries in range(5):
            try: runs = many(brain, [n for n in names for _ in range(a.rolls)]); break
            except RuntimeError as e:
                print(e, flush=True); time.sleep(20); subprocess.run(['sh', '-c', '. server/connect.sh'], cwd=H)  # most likely the tunnel dropped
        else: raise SystemExit('attempts keep breaking')
        t1 = time.time()
        for n in set(names):
            group = [r for r in runs if r['task'] == n]; mean = share(group, 'reward')
            for r in group: r['edge'] = r['reward'] - mean
        useful = [r for r in runs if r['edge']]; spread = statistics.pstdev([r['edge'] for r in runs]) or 1; random.shuffle(useful); did = []
        for r in useful: r['edge'] /= spread
        for k in range(2): did += [step(part)] if (part := useful[k::2]) else []
        row = dict(iter=it + 1, passed=share(runs, 'reward'), looked=share(runs, 'looked'), ran=len(runs), useful=len(useful), mean_tokens=statistics.mean(r['wrote_tokens'] for r in runs),
                   kl=[round(d[0], 4) for d in did], grad=[round(d[1], 3) for d in did], peak_gb=round(max([d[2] for d in did] or [0]), 1), roll_secs=round(t1 - t0), step_secs=round(time.time() - t1),
                   bugs={n: [r['reward'] for r in runs if r['task'] == n] for n in names})
        with log.open('a') as f: f.write(json.dumps(row) + '\n')
        print(f'{it + 1:3}  passed {row["passed"]:4.0%}  looked first {row["looked"]:4.0%}  learned from {row["useful"]:2}/{row["ran"]}  kl {row["kl"]}  grad {row["grad"]}  {row["mean_tokens"]:.0f} tokens  {row["peak_gb"]} GB  {row["roll_secs"]}s + {row["step_secs"]}s', flush=True)
        if (it + 1) % 5 == 0 or it + 1 == a.iters: save(out, it + 1)
    print('saved', out)


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('how', choices=['eval', 'train']); p.add_argument('name')
    p.add_argument('--rolls', type=int, default=8); p.add_argument('--bugs', type=int, default=8); p.add_argument('--iters', type=int, default=30)
    p.add_argument('--adapter'); p.add_argument('--only', default=''); p.add_argument('--seed', type=int, default=1)
    a = p.parse_args(); (evaluate if a.how == 'eval' else train)(a)
