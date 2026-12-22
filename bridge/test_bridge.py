#!/usr/bin/env python3
"""End-to-end checks for fork-bridge with stand-in machines, a fake graff and a fake vx."""
import json, os, stat, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

EXE = str(Path(__file__).resolve().parent / 'fork-bridge')

FAKE_VX = '''#!/usr/bin/env python3
import subprocess, sys
a = sys.argv[1:]
assert a[:4] == ['machine', 'exec', '--no-terminal', '--input'] and a[4] == '--cwd' and a[6] == '--timeout' and a[7].endswith('s'), a
assert a[8] == 'fork-1' and a[9] == '--', a
sys.exit(subprocess.run(a[10:], cwd=a[5]).returncode)
'''
FAKE_GRAFF = '''#!/usr/bin/env python3
import json, os, sys
print(json.dumps({'argv': sys.argv[1:], 'pid': os.getpid(), 'mcp': os.environ.get('GRAFF_MCP_CONFIG'), 'nolocal': os.environ.get('GRAFF_NO_LOCAL_TOOLS')}), flush=True)
if 'acp' in sys.argv:
    for line in sys.stdin: sys.stdout.write(line); sys.stdout.flush()
sys.exit(23)
'''


class Case:
    def __init__(self, root, kind):
        self.root = Path(os.path.realpath(root)) / kind
        self.cwd, self.vm = self.root / 'tree', self.root / 'machine'
        for d in (self.cwd, self.vm): d.mkdir(parents=True)
        for name, body in (('vx', FAKE_VX), ('graff', FAKE_GRAFF)):
            p = self.root / name; p.write_text(body); p.chmod(0o755)
        self.tmp = self.root / 'tmp'; self.tmp.mkdir()
        self.env = {**os.environ, 'FORK_BRIDGE_MACHINES': str(self.root / 'state/machines'), 'TMPDIR': str(self.tmp),
                    'FORK_BRIDGE_VX': str(self.root / 'vx'), 'FORK_BRIDGE_GRAFF': str(self.root / 'graff')}
        self.env.pop('FORK_BRIDGE_REQUIRE', None)
        where = ['local', str(self.vm)] if kind == 'local' else ['vx', 'fork-1', str(self.vm)]
        assert self.run('bind', str(self.cwd), *where).returncode == 0

    def run(self, *a, **k):
        k.setdefault('env', self.env)
        return subprocess.run([EXE, *a], capture_output=True, text=True, timeout=60, **k)


class Mcp:
    def __init__(self, case):
        self.p = subprocess.Popen([EXE, '--mcp', str(case.cwd)], env=case.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.n = 0

    def ask(self, method, params=None):
        self.n += 1
        self.p.stdin.write(json.dumps({'jsonrpc': '2.0', 'id': self.n, 'method': method, 'params': params or {}}).encode() + b'\n')
        self.p.stdin.flush()
        r = json.loads(self.p.stdout.readline().decode('utf-8', 'strict'))
        assert r['id'] == self.n, r
        return r

    def call(self, name, **args):
        r = self.ask('tools/call', {'name': name, 'arguments': args})['result']
        return r['content'][0]['text'], r['isError']


def tools(case):
    m = Mcp(case)
    r = m.ask('initialize', {'protocolVersion': '2024-11-05', 'capabilities': {}})
    assert r['result']['protocolVersion'] == '2024-11-05'
    m.p.stdin.write(b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
    assert [t['name'] for t in m.ask('tools/list')['result']['tools']] == ['run_command', 'read_file', 'write_file', 'edit_file']
    assert m.ask('nope')['error']['code'] == -32601
    assert m.call('nope', path='x')[1]
    odd = 'quote " slash \\ tab\t nul-free \x01 é 漢 😀 $HOME `id` \'x\'\r\n' * 3
    assert m.call('write_file', path='a b/$(x)\'".txt', content=odd) == ('ok', False)
    assert (case.vm / 'a b' / '$(x)\'".txt').read_bytes().decode() == odd
    assert m.call('read_file', path='a b/$(x)\'".txt') == (odd, False)
    big = ''.join(f'line {i} é\n' for i in range(12000))
    assert m.call('write_file', path='big', content=big) == ('ok', False) and (case.vm / 'big').read_text() == big
    assert m.call('read_file', path='big') == (big, False)
    assert m.call('write_file', path='empty', content='') == ('ok', False) and (case.vm / 'empty').read_bytes() == b''
    t, bad = m.call('read_file', path='missing'); assert bad and 'No such file' in t, t
    assert m.call('write_file', path='x')[1] and not (case.vm / 'x').exists()
    m.call('write_file', path='e', content='one two two')
    assert m.call('edit_file', path='e', old_text='two', new_text='3')[1] and (case.vm / 'e').read_text() == 'one two two'
    assert m.call('edit_file', path='e', old_text='zzz', new_text='3')[1]
    assert m.call('edit_file', path='e', old_text='', new_text='3')[1]
    assert m.call('edit_file', path='e', old_text='one', new_text='1é') == ('ok', False)
    assert m.call('edit_file', path='e', old_text='two', new_text='', replace_all=True) == ('ok', False)
    assert (case.vm / 'e').read_text() == '1é  '
    assert m.call('run_command', command='pwd; echo err >&2; exit 5') == (f'{case.vm}\nerr\n\n[exit 5]', False)
    assert m.call('run_command', command='cat')[0] == '\n[exit 0]'            # stdin is empty, not the MCP stream
    t, _ = m.call('run_command', command="printf 'ok\\377\\302 \\355\\240\\200 end'"); assert t.startswith('ok\ufffd\ufffd ') and 'end' in t, t
    t, _ = m.call('run_command', command='seq 1 100000'); assert 'bytes left out' in t and t.startswith('1\n') and '100000' in t and len(t) < 50000
    assert m.call('run_command', command='a\0b')[1]
    start = time.monotonic()
    t, bad = m.call('run_command', command='echo begun; sleep 60 & sleep 60', timeout_seconds=1)
    assert bad and 'begun' in t and 'out of time' in t and time.monotonic() - start < 12, t
    t, bad = m.call('run_command', command='yes'); assert bad and '64 MiB' in t, t[-200:]
    assert m.call('run_command', command='echo still here')[0] == 'still here\n\n[exit 0]'
    m.p.stdin.close(); assert m.p.wait(10) == 0
    assert not list(case.tmp.iterdir()), list(case.tmp.iterdir())


def launch(case):
    r = case.run('models', '--json', 'a b', cwd=case.cwd)
    assert r.returncode == 23 and json.loads(r.stdout)['argv'] == ['models', '--json', 'a b'] and json.loads(r.stdout)['mcp'] == os.environ.get('GRAFF_MCP_CONFIG')
    other = case.root / 'other'; other.mkdir()
    r = case.run('acp', '--yolo', cwd=other, input='{"method":"session/new","params":{"mcpServers":[1]}}\n')
    assert '"mcpServers":[1]' in r.stdout and '--no-local-tools' not in r.stdout
    r = case.run('acp', cwd=other, env={**case.env, 'FORK_BRIDGE_REQUIRE': '1'}); assert r.returncode == 2 and 'not bound' in r.stderr
    p = subprocess.Popen([EXE, '--model', 'm', 'acp', '--yolo'], env=case.env, cwd=case.cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    want = [{'name': 'machine', 'command': EXE, 'args': ['--mcp', str(case.cwd)], 'env': []}]
    host = [{'name': 'harness', 'command': '/x', 'args': ['"]}'], 'env': [{'name': 'a', 'value': 'b'}]}]
    msgs = [{'id': 0, 'method': 'initialize', 'params': {}},
            {'id': 1, 'method': 'session/new', 'params': {'cwd': '/w', 'mcpServers': host, 'z': 'é'}},
            {'id': 2, 'method': 'session/load', 'params': {'cwd': '/w'}}, {'id': 3, 'method': 'session/new', 'params': {}},
            {'id': 4, 'method': 'session/prompt', 'params': {'text': '"mcpServers": [] session/new'}},
            {'id': 5, 'result': {'mcpServers': host}}]
    p.stdin.write(b''.join(json.dumps(m).encode() + b'\n' for m in msgs)); p.stdin.flush()
    first = json.loads(p.stdout.readline())
    assert first['argv'] == ['--model', 'm', 'acp', '--yolo', '--no-local-tools'] and first['nolocal'] == '1', first
    assert first['pid'] == p.pid and json.load(open(first['mcp'])) == {'mcpServers': {}}
    got = [json.loads(p.stdout.readline()) for _ in msgs]
    for i in (1, 2, 3): msgs[i]['params'] = {**msgs[i]['params'], 'mcpServers': want}
    assert got == msgs, got
    p.stdin.close(); assert p.wait(10) == 23


def export(case):
    git = lambda d, *a: subprocess.run(['git', '-C', str(d), '-c', 'user.name=t', '-c', 'user.email=t@t', *a], check=True, capture_output=True, text=True).stdout
    src = case.root / 'src'; src.mkdir(); git(src, 'init', '-q')
    (src / 'a').write_text('1\n'); (src / 'gone').write_text('x\n'); (src / 'bin').write_bytes(bytes(range(256)))
    git(src, 'add', '-A'); git(src, 'commit', '-qm', 'base')
    for d in ('wt', 'vm2'): git(case.root, 'clone', '-q', str(src), d)
    wt, vm = case.root / 'wt', case.root / 'vm2'
    assert case.run('bind', str(wt), 'local', str(vm)).returncode == 0
    (vm / 'a').write_text('2 \n'); git(vm, 'commit', '-qam', 'agent'); (vm / 'gone').unlink(); (vm / 'new').write_text('n\n'); (vm / 'bin').write_bytes(b'\0\1' * 99)
    before = git(vm, 'status', '--porcelain')
    r = case.run('export', str(wt)); assert r.returncode == 0, r
    same = lambda: subprocess.run(['diff', '-r', '-x', '.git', str(wt), str(vm)], capture_output=True, text=True).stdout
    assert same() == '' and git(vm, 'status', '--porcelain') == before
    (vm / 'new').write_text('n2\n'); (vm / 'a').write_text('1\n')
    assert case.run('export', str(wt)).returncode == 0 and same() == ''
    (wt / 'mine').write_text('keep'); state = git(wt, 'status', '--porcelain')
    r = case.run('export', str(wt)); assert r.returncode == 1 and 'other changes' in r.stderr, r
    assert (wt / 'mine').read_text() == 'keep' and git(wt, 'status', '--porcelain') == state


def main():
    with tempfile.TemporaryDirectory() as td, ThreadPoolExecutor(4) as pool:
        local, vx = Case(td, 'local'), Case(td, 'vx')
        jobs = {'tools/local': pool.submit(tools, local), 'tools/vx': pool.submit(tools, vx),
                'launch': pool.submit(launch, Case(td + '/l', 'local')), 'export': pool.submit(export, Case(td + '/e', 'local'))}
        bad = 0
        for name, job in jobs.items():
            e = job.exception(); bad |= e is not None
            print('FAIL' if e else 'PASS', name)
            if e:
                import traceback; traceback.print_exception(e, limit=-2)
    sys.exit(bad)


main()
