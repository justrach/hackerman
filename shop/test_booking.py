"""Every order in which two buyers can look at, then try to book, the last ticket."""
import os
import tempfile

import booking
import schema

SCHEDULES = ["AABB", "ABAB", "ABBA", "BAAB", "BABA", "BBAA"]


def sales(order, stock=1):
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "shop.db")
        schema.create(path, stock).close()
        conns, seen, sold = {b: schema.connect(path) for b in "AB"}, {}, 0
        for buyer in order:
            if buyer not in seen:
                seen[buyer] = booking.look(conns[buyer])
            else:
                sold += booking.book(conns[buyer], buyer, seen[buyer])
        left = booking.look(conns["A"])
        assert left == stock - sold, (left, sold)
        for c in conns.values():
            c.close()
        return sold


if __name__ == "__main__":
    bad = 0
    for order in SCHEDULES:
        for stock, want in ((1, 1), (2, 2), (0, 0)):
            got = sales(order, stock)
            bad += got != want
            print("PASS" if got == want else "FAIL", order, f"stock={stock} sold={got} expected={want}")
    raise SystemExit(bool(bad))
