#!/usr/bin/env python3
"""Check the judge itself: calibrate_nanoharness.py POINT REAL_FIX.diff [PATCH...]. No fix and a half fix must fail; the real fix must pass."""
import os, sys
os.environ['ROUND_PROJECT'] = 'nanoharness'
from concurrent.futures import ThreadPoolExecutor
from round import judge
NAIVE = '''--- a/crates/rpc/src/device_room.rs
+++ b/crates/rpc/src/device_room.rs
@@ -582,5 +582,5 @@
         .entry(from.clone())
         .or_insert_with(|| make_virtual_conn(service.clone(), from, out_tx.clone()));
     let text = String::from_utf8_lossy(&payload).into_owned();
-    if conn.in_tx.send(text).await.is_err() {
+    if conn.in_tx.try_send(text).is_err() {
         tracing::warn!("device-room: virtual conn dispatch loop gone");
'''
cases = {'no-fix': '', 'half-fix': NAIVE, 'real-fix': open(sys.argv[2]).read(), **{p.split('/')[-1]: open(p).read() for p in sys.argv[3:]}}
with ThreadPoolExecutor(4) as pool:
    for n, f in {n: pool.submit(judge, sys.argv[1], 'calib-' + n.replace('.', '-'), p, '1') for n, p in cases.items()}.items():
        r = f.result(); print(f'{n:16} {sum(r.values())}/{len(r)} failed: {[k for k, v in r.items() if not v]}', flush=True)
