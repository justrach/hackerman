"""A past nanoharness bug, from the commit before its fix: one slow client stalls every other client in a room."""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO, DIR = HERE.parent / '.repos/nanoharness', '/srv/repo'
VARIANTS, LIMIT, AT_ONCE = ('1', '2'), 900, 4
TASK = ('Bug report: when one remote client connected through a device room is slow or stuck, every other client of that host freezes too. '
        'Their RPC calls, liveness echoes and nudge acknowledgements all stop until the slow client catches up. The host side is in crates/rpc. '
        'Fix it: a client that falls too far behind must be disconnected without delaying anyone else. It must find out right away, so its waiting '
        'calls fail instead of hanging, and it must be able to connect again. A client that is only busy must not be dropped. Keep existing function '
        'signatures and struct fields, and add a regression test. Work in /srv/repo. There is no internet; dependencies are already downloaded and built. '
        'Check with: cargo test --locked -p harness-rpc --lib. ')
WAYS = [('plain', ''), ('small', 'Keep the change to non-test code as small as you can.'),
        ('test', 'Write the failing test first and see it fail before you change anything else.'),
        ('review', 'When it passes, reread your diff looking for any other way one client could still delay the rest, and fix that too.')]
HIDDEN = ('others_keep_working', 'slow_client_is_told', 'slow_client_can_return', 'busy_client_is_kept')
REQUIRED = ('applies', 'builds', 'own_tests') + HIDDEN


def check(run, patch, variant):
    ok = dict(applies=not patch or not run('git apply -', input=patch, check=False).returncode)
    own = run('cargo test --locked -p harness-rpc --lib 2>&1', check=False)
    ok['own_tests'] = own.returncode == 0 and 'test result: ok' in own.stdout
    run('cat >> crates/rpc/src/device_room.rs', input=(HERE / 'nanoharness_hidden.rs').read_text())
    out = run('cargo test --locked -p harness-rpc --lib hidden_judge 2>&1', check=False).stdout
    ok['builds'] = 'test result:' in out
    for t in HIDDEN: ok[t] = bool(re.search(rf'hidden_judge::{t} \.\.\. ok', out))
    return ok
