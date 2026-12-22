import sqlite3

SCHEMA = """
CREATE TABLE event (id INTEGER PRIMARY KEY, remaining INTEGER NOT NULL);
CREATE TABLE ticket (id INTEGER PRIMARY KEY, buyer TEXT NOT NULL);
INSERT INTO event VALUES (1, {stock});
"""


def connect(path):
    return sqlite3.connect(path, isolation_level=None, check_same_thread=False)


def create(path, stock=1):
    db = connect(path)
    db.executescript(SCHEMA.format(stock=stock))
    return db
