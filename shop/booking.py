"""Ticket booking. A buyer first sees the stock, and may try to book later."""


def can_book(observed: int, remaining: int) -> bool:
    return observed > 0


def look(db) -> int:
    return db.execute("SELECT remaining FROM event WHERE id = 1").fetchone()[0]


def book(db, buyer: str, observed: int) -> bool:
    db.execute("BEGIN IMMEDIATE")
    try:
        remaining = look(db)
        ok = can_book(observed, remaining)
        if ok:
            db.execute("UPDATE event SET remaining = remaining - 1 WHERE id = 1")
            db.execute("INSERT INTO ticket (buyer) VALUES (?)", (buyer,))
        db.execute("COMMIT")
        return ok
    except BaseException:
        db.execute("ROLLBACK")
        raise
