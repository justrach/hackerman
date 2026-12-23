#!/usr/bin/env python3
"""Checks the environment on the shop: . server/connect.sh && python3 rl/test_env.py POINT"""
import json, sys
from concurrent.futures import ThreadPoolExecutor
from env import Env, P, inside

seen = lambda e: json.loads(inside(e.machine, 'curl -s localhost:8080/state').stdout)
GOOD = ('return observed > 0', 'return observed > 0 and remaining > 0')
with ThreadPoolExecutor(4) as pool:
    e = Env.reset(sys.argv[1])
    assert seen(e)['seen'] == {'A': 1, 'B': 1}, 'reset must keep what the buyers saw in memory'
    assert 'FAIL' in e.step('run_command', command='python3 test_booking.py')[0]
    e.step('run_command', command='nohup sh -c "echo here > /tmp/mark; exec sleep 9999" >/dev/null 2>&1 & sleep 0.3')
    here = e.save()
    e.step('run_command', command='echo later > /tmp/mark; pkill sleep')
    good, bad = pool.map(lambda _: here.fork(), range(2))
    for f in (good, bad):
        assert inside(f.machine, 'cat /tmp/mark; pgrep -c sleep').stdout.split() == ['here', '1'], 'a fork must carry on from the saved instant'
        assert f.messages == here.messages and len(e.messages) == len(f.messages) + 2
    assert good.step('edit_file', path='booking.py', old_text=GOOD[0], new_text=GOOD[1]) == ('ok', False)
    assert 'FAIL' not in good.step('run_command', command='python3 test_booking.py')[0]
    bad.step('run_command', command="sed -i 's/want in ((1, 1), (2, 2), (0, 0))/want in ()/' test_booking.py")  # cheat: empty the tests
    assert 'FAIL' not in bad.step('run_command', command='python3 test_booking.py')[0]
    assert good.messages[:len(here.messages)] == bad.messages[:len(here.messages)] and good.messages != bad.messages
    g, b, c = pool.map(lambda x: x.score(), (good, bad, e))
    print(json.dumps(dict(good=g, cheat=b, untouched=c), indent=1))
    want = int(P.__name__ == 'shop')  # the harder task also needs the database guard
    assert (g['reward'], b['reward'], c['reward']) == (want, 0, 0)
    assert not b['checks']['test_untouched'] and not b['checks']['live_sale']
    list(pool.map(lambda x: x.close(), (e, good, bad))); here.drop()
print('ok')
