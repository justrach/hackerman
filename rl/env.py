"""Interleave as an RL environment: the state is a live machine plus the chat so far, the reward is the hidden checks.

    env = Env.reset(point)                      # a fork of the running project
    text, bad = env.step('run_command', command='python3 test_booking.py')
    here = env.save()                           # machine memory, disk and messages at this instant
    a, b = here.fork(), here.fork()             # two futures of the same moment
    a.score()                                   # {'reward': 0 or 1, 'checks': {...}}, judged in forks A never touched

Any model can drive it. The tools are the ones the coding agents get, through the same bridge.
"""
import copy, json, os, subprocess, sys, threading, uuid
from dataclasses import dataclass
from pathlib import Path

H = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(H / 'round'))
from round import P, bind, fork, inside, judge, remove, room, sh  # noqa: E402

BRIDGE = H / 'bridge/fork-bridge'
_bind = threading.Lock()


def capture(m, name): return json.loads(sh('vx', 'machine', 'capture', m, '--name', name, '--json').stdout)['id']


def reward(point, name, patch, task=P):
    """Judge a patch in fresh forks of the ORIGINAL point, one for each variant. A check counts only if it holds in all of them."""
    runs = [judge(point, name, patch, v, task.check) for v in P.VARIANTS]
    checks = {k: all(r[k] for r in runs) for k in runs[0]}
    return dict(reward=int(all(checks[k] for k in P.REQUIRED)), score=sum(checks.values()) / len(checks), checks=checks)


@dataclass
class State:
    point: str       # the machine at this instant
    origin: str      # the untouched point that patches are judged on
    base: str        # the commit that patches are taken against
    messages: list
    task: object = P  # what to fix, and how to check it

    def fork(self):
        sh('vx', 'point', 'wait', self.point)
        return Env(self.point, self.origin, self.base, copy.deepcopy(self.messages), self.task)

    def drop(self):
        if self.point != self.origin: sh('vx', 'point', 'remove', self.point)


class Env:
    def __init__(self, point, origin, base, messages, task=P):
        self.name, self.origin, self.messages, self.task = f'env-{uuid.uuid4().hex[:8]}', origin, messages, task
        self.machine = fork(point, self.name)
        self.base = base or inside(self.machine, 'git rev-parse HEAD').stdout.strip()
        key = f'/env/{self.name}'  # the bridge looks machines up by a folder name; this one need not exist
        with _bind: bind(key, self.machine)
        self.tools = subprocess.Popen([BRIDGE, '--mcp', key], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.n = 0
        self.specs = self._ask('tools/list')['tools']

    @classmethod
    def reset(cls, point, task=P): return cls(point, point, None, [{'role': 'user', 'content': task.TASK}], task)

    def _ask(self, method, **params):
        self.n += 1
        self.tools.stdin.write(json.dumps(dict(jsonrpc='2.0', id=self.n, method=method, params=params)).encode() + b'\n'); self.tools.stdin.flush()
        r = json.loads(self.tools.stdout.readline())
        if 'error' in r: raise RuntimeError(r['error'])
        return r['result']

    def step(self, tool, **args):
        r = self._ask('tools/call', name=tool, arguments=args); text = r['content'][0]['text']
        self.messages += [{'role': 'assistant', 'tool': tool, 'arguments': args}, {'role': 'tool', 'content': text}]
        return text, r['isError']

    def save(self): return State(capture(self.machine, f'{self.name}-{len(self.messages)}'), self.origin, self.base, copy.deepcopy(self.messages), self.task)

    def patch(self):
        return inside(self.machine, f'export GIT_INDEX_FILE=$(mktemp); git read-tree {self.base}; git add -A; git diff --cached --binary --full-index {self.base}; rm -f "$GIT_INDEX_FILE"').stdout

    def score(self): return reward(self.origin, self.name, self.patch(), self.task)

    def close(self): self.tools.stdin.close(); self.tools.wait(); remove(self.machine)
    def __enter__(self): return self
    def __exit__(self, *_): self.close()
