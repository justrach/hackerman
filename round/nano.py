"""Minimal client for `harness mcp` on the private engine."""
import json,os,subprocess,threading,itertools
from concurrent.futures import Future
H=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT=os.environ.get('ENGINE_PORT','49790')
class Nano:
    def __init__(s):
        env={k:v for k,v in os.environ.items() if not k.startswith('HARNESS_')}
        env.update(HARNESS_DATA_DIR=H+'/.nano/data',HARNESS_IPC_PORT=PORT)
        s.p=subprocess.Popen([os.environ['CODEGRAFF']+'/harness','mcp'],env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        s.n=itertools.count(1);s.w={};s.l=threading.Lock()
        threading.Thread(target=s._read,daemon=True).start()
        s.rpc('initialize',{'protocolVersion':'2025-06-18','capabilities':{},'clientInfo':{'name':'round','version':'1'}})
    def _read(s):
        for line in s.p.stdout:
            m=json.loads(line);f=s.w.pop(m.get('id'),None)
            if f:f.set_result(m)
    def rpc(s,method,params,timeout=300):
        f=Future()
        with s.l:
            i=next(s.n);s.w[i]=f;s.p.stdin.write(json.dumps({'jsonrpc':'2.0','id':i,'method':method,'params':params})+'\n');s.p.stdin.flush()
        m=f.result(timeout)
        if 'error' in m:raise RuntimeError(m['error'])
        return m['result']
    def call(s,tool,**a):
        r=s.rpc('tools/call',{'name':tool,'arguments':a});t=r['content'][0]['text']
        if r.get('isError'):raise RuntimeError(tool+': '+t)
        try:return json.loads(t)
        except ValueError:return t


def import_session(cwd, session):
    """Make a chat that resumes the graff session saved in CWD. MCP has no tool for this, so it asks the engine directly."""
    from websockets.sync.client import connect
    token = open(H + '/.nano/data/ipc-token-' + PORT).read().strip()
    with connect(f'ws://127.0.0.1:{PORT}/', additional_headers={'Authorization': 'Bearer ' + token}, max_size=None) as ws:
        ws.send(json.dumps({'id': 1, 'method': 'ExternalHistoryImport', 'params': {'cwd': cwd, 'sessions': [{'source': 'graff', 'id': session}]}}))
        while True:
            m = json.loads(ws.recv(timeout=30))
            if m.get('id') == 1: return m
