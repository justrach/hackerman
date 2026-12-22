#!/usr/bin/env python3
"""Show what each chat of a round is doing: peek.py ROUND_NAME"""
import sys
from nano import Nano
n = Nano(); chats = n.call('list_chats')
for c in chats.get('chats', chats):
    if c['title'].startswith(sys.argv[1]) or c['id'].startswith('ext-graff-' + sys.argv[1]):
        m = n.call('get_chat', chat=c['id']).get('lastMessage') or {}; t = m.get('tools') or []
        print(f"{c['title'][:16]:16} {m.get('status')} {len(t)} calls, last: {[x[:110] for x in t[-1:]]} | {(m.get('text') or '')[-240:]!r}\n")
