"""Larger bugs: longer files, deeper nesting, more than one file, some SQL. Same rules as the small ones in bugs.py.

None of them is about selling the same thing twice, so the ticket shop stays a fair test.
"""


def add(bug):
    # --- trained on ---
    bug('expenses', 'The monthly report also counts what was spent on the first day of the next month.', {'expenses/store.py': '''
        """Expenses in SQLite. Dates are text, like 2026-03-31."""
        import sqlite3

        SCHEMA = """
        CREATE TABLE expense (id INTEGER PRIMARY KEY, day TEXT NOT NULL, kind TEXT NOT NULL, cents INTEGER NOT NULL);
        CREATE INDEX by_day ON expense (day);
        """


        def create():
            db = sqlite3.connect(":memory:")
            db.executescript(SCHEMA)
            return db


        def add(db, day, kind, cents):
            if cents <= 0:
                raise ValueError("an expense must be more than nothing")
            with db:
                db.execute("INSERT INTO expense (day, kind, cents) VALUES (?, ?, ?)", (day, kind, cents))


        def between(db, start, end):
            """Total per kind from START up to END."""
            rows = db.execute(
                "SELECT kind, SUM(cents) FROM expense"
                " WHERE day >= ? AND day <= ?"
                " GROUP BY kind ORDER BY kind",
                (start, end),
            )
            return dict(rows.fetchall())
        ''', 'expenses/report.py': '''
        from expenses import store


        def next_month(year, month):
            return (year + 1, 1) if month == 12 else (year, month + 1)


        def first_day(year, month):
            return f"{year:04}-{month:02}-01"


        def monthly(db, year, month):
            """Total per kind for one month."""
            return store.between(db, first_day(year, month), first_day(*next_month(year, month)))


        def largest(db, year, month):
            totals = monthly(db, year, month)
            return max(totals, key=totals.get) if totals else None
        ''', 'expenses/__init__.py': ''}, '''from expenses import store, report
def month(y, m, *rows):
    db = store.create()
    for r in rows: store.add(db, *r)
    return report.monthly(db, y, m), report.largest(db, y, m)''',
        [('month(2026, 3, ("2026-03-31", "food", 500), ("2026-04-01", "rent", 900))', '({"food": 500}, "food")')],
        ['month(2026, 3, ("2026-03-31", "food", 500), ("2026-04-01", "rent", 900))', 'month(2026, 12, ("2026-12-01", "a", 1), ("2027-01-01", "a", 5))', 'month(2026, 3, ("2026-03-01", "a", 2), ("2026-02-28", "a", 9), ("2026-03-15", "b", 1))', 'month(2026, 5)'],
        ('expenses/store.py', 'day <= ?', 'day < ?'))

    bug('library', 'Books that were already brought back are still listed as overdue.', {'library.py': '''
        """Who has which book. Days are whole numbers."""
        import sqlite3

        SCHEMA = """
        CREATE TABLE book (id INTEGER PRIMARY KEY, title TEXT NOT NULL UNIQUE);
        CREATE TABLE loan (
            id INTEGER PRIMARY KEY,
            book INTEGER NOT NULL REFERENCES book (id),
            reader TEXT NOT NULL,
            due INTEGER NOT NULL,
            returned INTEGER
        );
        """
        LOAN_DAYS = 14


        class Library:
            def __init__(self, *titles):
                self.db = sqlite3.connect(":memory:")
                self.db.executescript(SCHEMA)
                self.db.executemany("INSERT INTO book (title) VALUES (?)", [(t,) for t in titles])

            def _book(self, title):
                row = self.db.execute("SELECT id FROM book WHERE title = ?", (title,)).fetchone()
                if row is None:
                    raise KeyError(title)
                return row[0]

            def lend(self, title, reader, today):
                with self.db:
                    self.db.execute(
                        "INSERT INTO loan (book, reader, due) VALUES (?, ?, ?)",
                        (self._book(title), reader, today + LOAN_DAYS),
                    )

            def give_back(self, title, today):
                with self.db:
                    self.db.execute(
                        "UPDATE loan SET returned = ? WHERE book = ? AND returned IS NULL",
                        (today, self._book(title)),
                    )

            def overdue(self, today):
                """(title, reader) for every book that should be back by now."""
                return self.db.execute(
                    "SELECT book.title, loan.reader FROM loan JOIN book ON book.id = loan.book"
                    " WHERE loan.due < ?"
                    " ORDER BY loan.due, book.title",
                    (today,),
                ).fetchall()
        '''}, '''from library import *
def late(today, *steps):
    lib = Library("Emma", "Dune", "Ulysses")
    for step, *args in steps: getattr(lib, step)(*args)
    return lib.overdue(today)''',
        [('late(30, ("lend", "Emma", "ann", 1), ("give_back", "Emma", 5), ("lend", "Dune", "bob", 2))', '[("Dune", "bob")]')],
        ['late(30, ("lend", "Emma", "ann", 1), ("give_back", "Emma", 5), ("lend", "Dune", "bob", 2))', 'late(15, ("lend", "Emma", "ann", 1))', 'late(16, ("lend", "Emma", "ann", 1))', 'late(99, ("lend", "Emma", "ann", 1), ("give_back", "Emma", 5), ("lend", "Emma", "cat", 6))', 'late(99, ("lend", "Dune", "a", 3), ("lend", "Emma", "b", 1))'],
        ('library.py', 'WHERE loan.due < ?', 'WHERE loan.due < ? AND loan.returned IS NULL'))

    bug('blog', 'Deleting a post leaves its comments behind, and they still count towards the total.', {'blog/db.py': '''
        import sqlite3

        SCHEMA = """
        CREATE TABLE post (id INTEGER PRIMARY KEY, title TEXT NOT NULL);
        CREATE TABLE comment (id INTEGER PRIMARY KEY, post INTEGER NOT NULL, author TEXT NOT NULL, body TEXT NOT NULL);
        """


        def connect():
            db = sqlite3.connect(":memory:", isolation_level=None)
            db.executescript(SCHEMA)
            return db
        ''', 'blog/posts.py': '''
        def create(db, title):
            return db.execute("INSERT INTO post (title) VALUES (?)", (title,)).lastrowid


        def delete(db, post):
            """True if there was such a post."""
            db.execute("BEGIN")
            try:
                gone = db.execute("DELETE FROM post WHERE id = ?", (post,)).rowcount
                db.execute("COMMIT")
                return gone > 0
            except BaseException:
                db.execute("ROLLBACK")
                raise


        def titles(db):
            return [row[0] for row in db.execute("SELECT title FROM post ORDER BY id")]
        ''', 'blog/comments.py': '''
        def write(db, post, author, body):
            if not body.strip():
                raise ValueError("empty comment")
            db.execute("INSERT INTO comment (post, author, body) VALUES (?, ?, ?)", (post, author, body))


        def count(db, author=None):
            """How many comments there are, or how many AUTHOR wrote."""
            if author is None:
                return db.execute("SELECT COUNT(*) FROM comment").fetchone()[0]
            return db.execute("SELECT COUNT(*) FROM comment WHERE author = ?", (author,)).fetchone()[0]
        ''', 'blog/__init__.py': ''}, '''from blog import db, posts, comments
def after(*gone):
    d = db.connect(); a, b = posts.create(d, "a"), posts.create(d, "b")
    for p, who in ((a, "ann"), (a, "bob"), (b, "ann")): comments.write(d, p, who, "hi")
    return [posts.delete(d, g) for g in gone], posts.titles(d), comments.count(d), comments.count(d, "ann")''',
        [('after(1)', '([True], ["b"], 1, 1)')], ['after(1)', 'after()', 'after(2)', 'after(1, 2)', 'after(9)', 'after(1, 1)'],
        ('blog/posts.py', '        gone = db', '        db.execute("DELETE FROM comment WHERE post = ?", (post,))\n        gone = db'))

    bug('boards', 'Moving a task to a list that does not exist makes the task disappear. It should raise KeyError and leave the task where it was.', {'boards.py': '''
        """A board has named lists, and every list has tasks in order."""


        class Board:
            def __init__(self, *names):
                self.lists = {name: [] for name in names}

            def add(self, name, task):
                if self.where(task) is not None:
                    raise ValueError(f"{task} is already on the board")
                self.lists[name].append(task)

            def where(self, task):
                for name, tasks in self.lists.items():
                    if task in tasks:
                        return name
                return None

            def move(self, task, name, position=None):
                """Move TASK to the list NAME, at the end unless there is a POSITION."""
                source = self.where(task)
                if source is None:
                    raise KeyError(task)
                self.lists[source].remove(task)
                target = self.lists[name]
                if position is None:
                    target.append(task)
                else:
                    target.insert(position, task)

            def progress(self, done="done"):
                """Share of the tasks that are done, as a whole percentage."""
                total = sum(len(tasks) for tasks in self.lists.values())
                if not total:
                    return 0
                return 100 * len(self.lists.get(done, [])) // total
        '''}, '''from boards import *
def moved(*args):
    b = Board("todo", "done")
    for t in "abc": b.add("todo", t)
    try: b.move(*args); error = None
    except KeyError as e: error = "KeyError"
    return error, b.lists, b.progress()''',
        [('moved("a", "nowhere")', '("KeyError", {"todo": ["a", "b", "c"], "done": []}, 0)')],
        ['moved("a", "nowhere")', 'moved("b", "done")', 'moved("x", "done")', 'moved("c", "todo", 0)', 'moved("b", "nope", 1)', 'moved("a", "done", 5)'],
        ('boards.py', '        self.lists[source].remove(task)\n        target = self.lists[name]\n', '        target = self.lists[name]\n        self.lists[source].remove(task)\n'))

    bug('calc', 'The calculator gives 9 for 10 - 4 - 3. Chains of minus or divide are worked out from the wrong end.', {'calc/tokens.py': '''
        import re

        TOKEN = re.compile(r"\\s*(?:([0-9]+)|(.))")


        def tokens(text):
            """Numbers as int, everything else as one character."""
            out = []
            for number, sign in TOKEN.findall(text.strip()):
                if number:
                    out.append(int(number))
                elif sign in "+-*/()":
                    out.append(sign)
                else:
                    raise ValueError(f"unexpected {sign}")
            return out
        ''', 'calc/parse.py': '''
        """Works out sums. Division drops the remainder."""
        from calc.tokens import tokens

        LEVELS = [
            {"+": lambda a, b: a + b, "-": lambda a, b: a - b},
            {"*": lambda a, b: a * b, "/": lambda a, b: a // b},
        ]


        class Parser:
            def __init__(self, text):
                self.left = tokens(text)

            def peek(self):
                return self.left[0] if self.left else None

            def value(self):
                token = self.left.pop(0)
                if token == "(":
                    inside = self.level(0)
                    self.left.pop(0)
                    return inside
                return token

            def level(self, n):
                if n == len(LEVELS):
                    return self.value()
                result = self.level(n + 1)
                if self.peek() in LEVELS[n]:
                    apply = LEVELS[n][self.left.pop(0)]
                    return apply(result, self.level(n))
                return result


        def calculate(text):
            return Parser(text).level(0)
        ''', 'calc/__init__.py': ''}, 'from calc.parse import calculate', [('calculate("10 - 4 - 3")', '3'), ('calculate("2 + 3 * 4")', '14')],
        ['calculate("10 - 4 - 3")', 'calculate("100 / 10 / 2")', 'calculate("2 + 3 * 4")', 'calculate("10 - (4 - 3)")', 'calculate("7")', 'calculate("20 - 2 * 3 - 4 + 1")', 'calculate("8 / 2 * 3")'],
        ('calc/parse.py', '        if self.peek() in LEVELS[n]:\n            apply = LEVELS[n][self.left.pop(0)]\n            return apply(result, self.level(n))\n', '        while self.peek() in LEVELS[n]:\n            apply = LEVELS[n][self.left.pop(0)]\n            result = apply(result, self.level(n + 1))\n'))

    bug('pageview', 'Names with < or & in them break the web page, because values are put in as they are.', {'views/escape.py': '''
        def escape(text):
            """Safe to put in HTML."""
            text = str(text)
            for sign, name in (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;")):
                text = text.replace(sign, name)
            return text
        ''', 'views/template.py': '''
        """Small templates: {name} puts in a value, {!name} puts in HTML that is already safe."""
        import re

        from views.escape import escape

        SLOT = re.compile(r"\\{(!?)([a-z_]+)\\}")


        class Template:
            def __init__(self, source):
                self.source = source

            def names(self):
                return sorted({name for _, name in SLOT.findall(self.source)})

            def render(self, **values):
                def fill(match):
                    safe, name = match.groups()
                    if name not in values:
                        raise KeyError(name)
                    value = values[name]
                    if value is None:
                        return ""
                    return str(value)

                return SLOT.sub(fill, self.source)


        def rows(template, items):
            """TEMPLATE once for every item, one per line."""
            return " ".join(template.render(**item) for item in items)
        ''', 'views/__init__.py': ''}, 'from views.template import *', [('Template("<b>{name}</b>").render(name="a<b")', '"<b>a&lt;b</b>"'), ('Template("{!body}").render(body="<i>x</i>")', '"<i>x</i>"')],
        ['Template("<b>{name}</b>").render(name="a<b")', 'Template("{!body}").render(body="<i>x</i>")', 'Template("{a}{!b}").render(a="&", b="&")', 'Template("{a}").render(a=None)', 'Template("{a}").render(a=5)', 'rows(Template("{n}"), [dict(n="<"), dict(n=">")])', 'Template("{a}{!b}").names()'],
        ('views/template.py', 'return str(value)', 'return str(value) if safe else escape(value)'))

    bug('router', 'The address /users/new opens the page for a user called new. A route that matches exactly should win over one with a placeholder, whatever order they were added in.', {'router.py': '''
        """Finds the handler for an address. <name> in a route stands for one part of it."""


        class Router:
            def __init__(self):
                self.routes = []

            def add(self, route, handler):
                self.routes.append((self.parts(route), handler))

            @staticmethod
            def parts(address):
                return [part for part in address.split("/") if part]

            @staticmethod
            def match(route, address):
                """The placeholders' values, or None if ADDRESS does not fit."""
                if len(route) != len(address):
                    return None
                values = {}
                for expected, given in zip(route, address):
                    if expected.startswith("<") and expected.endswith(">"):
                        values[expected[1:-1]] = given
                    elif expected != given:
                        return None
                return values

            def find(self, address):
                """(handler, values), or (None, {})."""
                wanted = self.parts(address)
                for route, handler in self.routes:
                    values = self.match(route, wanted)
                    if values is not None:
                        return handler, values
                return None, {}
        '''}, '''from router import *
def go(address, *routes):
    r = Router()
    for route in routes: r.add(route, route)
    return r.find(address)''',
        [('go("/users/new", "/users/<id>", "/users/new")', '("/users/new", {})'), ('go("/users/7", "/users/<id>", "/users/new")', '("/users/<id>", {"id": "7"})')],
        ['go("/users/new", "/users/<id>", "/users/new")', 'go("/users/new", "/users/new", "/users/<id>")', 'go("/users/7", "/users/<id>", "/users/new")', 'go("/x", "/users/<id>")', 'go("/", "/")', 'go("/a/b", "/<x>/<y>", "/a/b")', 'go("/a/b/", "/<x>", "/a/<y>")'],
        ('router.py', 'for route, handler in self.routes:', 'for route, handler in sorted(self.routes, key=lambda r: any(p.startswith("<") for p in r[0])):'))

    bug('timetable', 'After the last bus of the day the timetable says there is no next bus. It should give the first one of the next day.', {'transit/times.py': '''
        DAY = 24 * 60


        def parse(text):
            """'07:30' as minutes after midnight."""
            hours, minutes = text.split(":")
            return int(hours) * 60 + int(minutes)


        def show(minutes):
            hours, minutes = divmod(minutes % DAY, 60)
            return f"{hours:02}:{minutes:02}"
        ''', 'transit/timetable.py': '''
        from transit.times import DAY, parse, show


        class Timetable:
            def __init__(self, *departures):
                self.departures = sorted(parse(d) for d in departures)

            def next(self, now):
                """The first departure at or after NOW."""
                now = parse(now)
                for departure in self.departures:
                    if departure >= now:
                        return show(departure)
                return None

            def wait(self, now):
                """Minutes until the next departure."""
                following = self.next(now)
                if following is None:
                    return None
                return (parse(following) - parse(now)) % DAY

            def per_hour(self):
                counts = {}
                for departure in self.departures:
                    hour = departure // 60
                    counts[hour] = counts.get(hour, 0) + 1
                return counts
        ''', 'transit/__init__.py': ''}, 'from transit.timetable import *\nT = Timetable("07:30", "12:00", "22:15")', [('T.next("23:00")', '"07:30"'), ('T.next("08:00")', '"12:00"')],
        ['T.next("23:00")', 'T.next("08:00")', 'T.wait("23:30")', 'T.wait("12:00")', 'Timetable().next("10:00")', 'Timetable().wait("10:00")', 'T.per_hour()', 'T.next("00:00")'],
        ('transit/timetable.py', '                return show(departure)\n        return None', '                return show(departure)\n        return show(self.departures[0]) if self.departures else None'))

    bug('editor', 'After undoing something and then typing, redo brings back the old text over the new text. Typing should clear what can be redone.', {'editor/history.py': '''
        class History:
            """Remembers earlier states, up to a limit."""

            def __init__(self, limit=100):
                self.limit = limit
                self.past = []
                self.future = []

            def record(self, state):
                self.past.append(state)
                if len(self.past) > self.limit:
                    self.past.pop(0)

            def back(self, now):
                if not self.past:
                    return now
                self.future.append(now)
                return self.past.pop()

            def forward(self, now):
                if not self.future:
                    return now
                self.past.append(now)
                return self.future.pop()
        ''', 'editor/buffer.py': '''
        from editor.history import History


        class Buffer:
            def __init__(self, text="", limit=100):
                self.text = text
                self.history = History(limit)

            def type(self, text):
                self.history.record(self.text)
                self.text += text

            def erase(self, count=1):
                if count <= 0 or not self.text:
                    return
                self.history.record(self.text)
                self.text = self.text[:-count]

            def undo(self):
                self.text = self.history.back(self.text)

            def redo(self):
                self.text = self.history.forward(self.text)
        ''', 'editor/__init__.py': ''}, '''from editor.buffer import *
def play(*steps, limit=100):
    b = Buffer(limit=limit)
    for s in steps:
        if s in ("undo", "redo", "erase"): getattr(b, s)()
        else: b.type(s)
    return b.text''',
        [('play("a", "b", "undo", "c", "redo")', '"ac"'), ('play("a", "b", "undo", "redo")', '"ab"')],
        ['play("a", "b", "undo", "c", "redo")', 'play("a", "b", "undo", "redo")', 'play("a", "undo", "undo", "redo")', 'play("a", "b", "undo", "erase", "redo")', 'play("a", "b", "c", "undo", "undo", "redo", "redo")', 'play("a", "b", "c", "undo", "undo", "undo", limit=2)', 'play("a", "b", "undo", "c", "undo", "redo")'],
        ('editor/history.py', '        self.past.append(state)\n', '        self.future.clear()\n        self.past.append(state)\n'))

    bug('limiter', 'Someone who keeps trying while blocked is never let in again, because refused requests count towards the limit too.', {'gate/limiter.py': '''
        """At most LIMIT requests per person in any WINDOW seconds."""
        from collections import defaultdict, deque


        class Limiter:
            def __init__(self, limit, window):
                if limit < 1:
                    raise ValueError("the limit must be at least 1")
                self.limit = limit
                self.window = window
                self.seen = defaultdict(deque)

            def _forget(self, person, now):
                times = self.seen[person]
                while times and times[0] <= now - self.window:
                    times.popleft()
                return times

            def allow(self, person, now):
                times = self._forget(person, now)
                times.append(now)
                if len(times) > self.limit:
                    return False
                return True

            def left(self, person, now):
                """How many more requests PERSON may make now."""
                return max(0, self.limit - len(self._forget(person, now)))
        ''', 'gate/__init__.py': ''}, '''from gate.limiter import *
def tries(limit, window, *times):
    l = Limiter(limit, window)
    return [l.allow("ann", t) for t in times], l.left("ann", times[-1]), l.left("bob", 0)''',
        [('tries(1, 10, 0, 5, 11)', '([True, False, True], 0, 1)')],
        ['tries(1, 10, 0, 5, 11)', 'tries(2, 10, 0, 1, 2, 3, 10, 11)', 'tries(3, 5, 0, 1)', 'tries(1, 10, 0, 9, 10)', 'tries(1, 2, 0, 1, 2, 3, 4)'],
        ('gate/limiter.py', '        times.append(now)\n        if len(times) > self.limit:\n            return False\n        return True', '        if len(times) >= self.limit:\n            return False\n        times.append(now)\n        return True'))

    bug('build', 'When two steps need each other, the build plan quietly leaves one of them in the wrong order. It should raise ValueError.', {'build/plan.py': '''
        """Works out the order to run build steps in."""


        class Plan:
            def __init__(self):
                self.needs = {}

            def step(self, name, *needs):
                self.needs[name] = list(needs)
                for other in needs:
                    self.needs.setdefault(other, [])
                return self

            def order(self):
                """Every step, each one after the steps it needs."""
                done, started, out = set(), set(), []

                def visit(name):
                    if name in done or name in started:
                        return
                    started.add(name)
                    for other in self.needs[name]:
                        visit(other)
                    done.add(name)
                    out.append(name)

                for name in sorted(self.needs):
                    visit(name)
                return out

            def before(self, name):
                """Everything that has to run before NAME."""
                found, todo = set(), list(self.needs[name])
                while todo:
                    other = todo.pop()
                    if other not in found:
                        found.add(other)
                        todo.extend(self.needs[other])
                return sorted(found)
        ''', 'build/__init__.py': ''}, '''from build.plan import *
def order(**needs):
    p = Plan()
    for name, others in needs.items(): p.step(name, *others)
    try: return p.order()
    except ValueError: return "ValueError"''',
        [('order(a="b", b="a")', '"ValueError"'), ('order(a="bc", b="c")', '["c", "b", "a"]')],
        ['order(a="b", b="a")', 'order(a="bc", b="c")', 'order(a="a")', 'order(a="b", b="c", c="a")', 'order()', 'order(a="bc", b="d", c="d")', 'Plan().step("x", "y").step("y", "z").before("x")'],
        ('build/plan.py', '            if name in done or name in started:\n                return\n', '            if name in done:\n                return\n            if name in started:\n                raise ValueError(name)\n'))

    bug('ini', 'A # inside a quoted value cuts the value off, as if it started a comment.', {'conf/reader.py': '''
        """Reads settings: [section] lines, then name = value. # starts a comment."""


        class Settings:
            def __init__(self, lines):
                self.sections = {"": {}}
                current = ""
                for number, line in enumerate(lines, 1):
                    line = self.without_comment(line).strip()
                    if not line:
                        continue
                    if line.startswith("[") and line.endswith("]"):
                        current = line[1:-1].strip()
                        self.sections.setdefault(current, {})
                        continue
                    name, equals, value = line.partition("=")
                    if not equals:
                        raise ValueError(f"line {number} has no =")
                    self.sections[current][name.strip()] = self.value(value.strip())

            @staticmethod
            def without_comment(line):
                for position, c in enumerate(line):
                    if c == "#":
                        return line[:position]
                return line

            @staticmethod
            def value(text):
                if len(text) >= 2 and text[0] == text[-1] == '"':
                    return text[1:-1]
                if text in ("yes", "no"):
                    return text == "yes"
                return int(text) if text.isdigit() else text

            def get(self, section, name, default=None):
                return self.sections.get(section, {}).get(name, default)
        ''', 'conf/__init__.py': ''}, 'from conf.reader import *', [('Settings([\'color = "#fff" # white\']).get("", "color")', '"#fff"'), ('Settings(["[a]", "n = 5 # five"]).get("a", "n")', '5')],
        ['Settings([\'color = "#fff" # white\']).get("", "color")', 'Settings(["[a]", "n = 5 # five"]).get("a", "n")', 'Settings(["# all", "", "x = yes"]).sections', 'Settings([\'x = "a # b # c"\']).sections', 'Settings([\'a = "1" # "2"\']).sections', 'Settings(["x = a#b"]).sections', 'Settings([]).get("q", "r", 3)'],
        ('conf/reader.py', '        for position, c in enumerate(line):\n            if c == "#":', '        quoted = False\n        for position, c in enumerate(line):\n            if c == \'"\':\n                quoted = not quoted\n            if c == "#" and not quoted:'))

    bug('sheet', 'Columns after Z are read wrong: AA should be the 27th column.', {'sheet/refs.py': '''
        """Cell names, like B3. Columns and rows count from 1."""
        import re

        CELL = re.compile(r"([A-Z]+)([1-9][0-9]*)")


        def column_number(letters):
            total = 0
            for c in letters:
                total += ord(c) - ord("A") + 1
            return total


        def cell(name):
            """(column, row)"""
            match = CELL.fullmatch(name)
            if not match:
                raise ValueError(f"{name} is not a cell")
            letters, row = match.groups()
            return column_number(letters), int(row)
        ''', 'sheet/table.py': '''
        from sheet.refs import cell


        class Sheet:
            def __init__(self, **cells):
                self.cells = {cell(name): value for name, value in cells.items()}

            def get(self, name):
                return self.cells.get(cell(name), 0)

            def total(self, corner, opposite):
                """Sum of the rectangle between two cells."""
                (c1, r1), (c2, r2) = cell(corner), cell(opposite)
                left, right = sorted((c1, c2))
                top, bottom = sorted((r1, r2))
                return sum(
                    value for (c, r), value in self.cells.items()
                    if left <= c <= right and top <= r <= bottom
                )
        ''', 'sheet/__init__.py': ''}, 'from sheet.table import *', [('cell("AA1")', '(27, 1)'), ('cell("B3")', '(2, 3)')],
        ['cell("AA1")', 'cell("B3")', 'cell("AZ10")', 'cell("BA2")', 'cell("ZZ1")', 'cell("AAA1")', 'Sheet(A1=1, B1=2, AA1=5).total("A1", "Z9")', 'Sheet(A1=1, AB2=7).get("AB2")'],
        ('sheet/refs.py', 'total += ord(c)', 'total = total * 26 + ord(c)'))

    bug('columns', 'Tables come out crooked when a heading is longer than everything under it.', {'console/table.py': '''
        """Plain text tables. Numbers go to the right, text to the left."""


        class Table:
            def __init__(self, *headings):
                self.headings = headings
                self.rows = []

            def add(self, *values):
                if len(values) != len(self.headings):
                    raise ValueError("wrong number of values")
                self.rows.append(values)
                return self

            def widths(self):
                out = []
                for i, heading in enumerate(self.headings):
                    out.append(max((len(str(row[i])) for row in self.rows), default=0))
                return out

            @staticmethod
            def pad(value, width):
                if isinstance(value, (int, float)):
                    return str(value).rjust(width)
                return str(value).ljust(width)

            def lines(self):
                widths = self.widths()
                out = []
                for row in [self.headings, *self.rows]:
                    cells = [self.pad(value, width) for value, width in zip(row, widths)]
                    out.append(" | ".join(cells).rstrip())
                return out
        ''', 'console/__init__.py': ''}, 'from console.table import *', [('Table("name", "n").add("al", 5).lines()', '["name | n", "al   | 5"]')],
        ['Table("name", "n").add("al", 5).lines()', 'Table("a", "count").add("long", 12).lines()', 'Table("x", "yy").lines()', 'Table("a", "b").add("one", "two").add("three", 4).widths()', 'Table("total").add(1).add(100).lines()'],
        ('console/table.py', 'out.append(max((len(str(row[i])) for row in self.rows), default=0))', 'out.append(max([len(str(heading))] + [len(str(row[i])) for row in self.rows]))'))

    bug('signals', 'When a listener removes itself while a signal is being sent, the listener after it is skipped.', {'signals.py': '''
        """Listeners for named signals."""


        class Signals:
            def __init__(self):
                self.listeners = {}

            def on(self, name, listener):
                """Listen until the returned function is called."""
                self.listeners.setdefault(name, []).append(listener)

                def stop():
                    if listener in self.listeners[name]:
                        self.listeners[name].remove(listener)

                return stop

            def once(self, name, listener):
                """Listen for one signal only."""
                def first(*args):
                    stop()
                    return listener(*args)

                stop = self.on(name, first)
                return stop

            def send(self, name, *args):
                """Tell every listener. Returns what they answered."""
                answers = []
                for listener in self.listeners.get(name, []):
                    answers.append(listener(*args))
                return answers

            def count(self, name):
                return len(self.listeners.get(name, []))
        '''}, '''from signals import *
def sent(kinds, times=2):
    s = Signals()
    for i, kind in enumerate(kinds): getattr(s, kind)("x", lambda v, i=i: (i, v))
    return [s.send("x", t) for t in range(times)], s.count("x")''',
        [('sent(["once", "on"])', '([[(0, 0), (1, 0)], [(1, 1)]], 1)')],
        ['sent(["once", "on"])', 'sent(["once", "once", "once"])', 'sent(["on", "on"])', 'sent([])', 'sent(["on", "once", "on"], 3)'],
        ('signals.py', 'for listener in self.listeners.get(name, []):', 'for listener in list(self.listeners.get(name, [])):'))

    bug('unread', 'Your own messages are counted as unread.', {'chat/room.py': '''
        """A chat room. Every message gets the next number."""


        class Room:
            def __init__(self, *people):
                self.messages = []
                self.read_up_to = {person: 0 for person in people}

            def _known(self, person):
                if person not in self.read_up_to:
                    raise KeyError(person)

            def say(self, author, text):
                self._known(author)
                self.messages.append((len(self.messages) + 1, author, text))
                return len(self.messages)

            def read(self, person, number=None):
                """PERSON has read everything up to NUMBER, or everything."""
                self._known(person)
                newest = len(self.messages) if number is None else number
                self.read_up_to[person] = max(self.read_up_to[person], newest)

            def unread(self, person):
                self._known(person)
                last = self.read_up_to[person]
                return [text for number, author, text in self.messages if number > last]

            def badge(self, person):
                """What to show on the icon."""
                count = len(self.unread(person))
                if count > 9:
                    return "9+"
                return str(count) if count else ""
        ''', 'chat/__init__.py': ''}, '''from chat.room import *
def talk(person, *steps):
    r = Room("ann", "bob")
    for who, what in steps: r.read(who, what) if what is None or isinstance(what, int) else r.say(who, what)
    return r.unread(person), r.badge(person)''',
        [('talk("ann", ("ann", "hi"), ("bob", "yo"))', '(["yo"], "1")')],
        ['talk("ann", ("ann", "hi"), ("bob", "yo"))', 'talk("ann", ("ann", "hi"))', 'talk("bob", ("ann", "1"), ("bob", None), ("ann", "2"), ("bob", "3"))', 'talk("bob", ("ann", "1"), ("ann", "2"), ("bob", 1))', 'talk("bob", *[("ann", "x")] * 12)', 'talk("ann")'],
        ('chat/room.py', 'if number > last]', 'if number > last and author != person]'))

    bug('invoice', 'The tax on an invoice is a few cents off, because it is rounded for every line. It should be worked out once per tax rate, on the sum of those lines.', {'billing/money.py': '''
        def percent(cents, rate):
            """RATE percent of CENTS, with half a cent rounded up."""
            return (cents * rate * 2 + 100) // 200


        def show(cents):
            return f"{cents // 100}.{cents % 100:02}"
        ''', 'billing/invoice.py': '''
        from billing.money import percent, show


        class Invoice:
            def __init__(self, customer):
                self.customer = customer
                self.lines = []

            def add(self, name, cents, count=1, rate=20):
                if count < 1:
                    raise ValueError("count must be at least 1")
                self.lines.append((name, cents * count, rate))
                return self

            def net(self):
                return sum(cents for _, cents, _ in self.lines)

            def taxes(self):
                """Tax for each rate."""
                out = {}
                for _, cents, rate in self.lines:
                    out[rate] = out.get(rate, 0) + percent(cents, rate)
                return out

            def total(self):
                return self.net() + sum(self.taxes().values())

            def summary(self):
                return f"{self.customer}: {show(self.total())}"
        ''', 'billing/__init__.py': ''}, '''from billing.invoice import *
def bill(*lines):
    i = Invoice("Ann")
    for l in lines: i.add(*l)
    return i.taxes(), i.total(), i.summary()''',
        [('bill(("a", 3), ("b", 3))', '({20: 1}, 7, "Ann: 0.07")')],
        ['bill(("a", 3), ("b", 3))', 'bill(("a", 1000, 2), ("b", 999, 1, 5))', 'bill()', 'bill(*[("x", 2)] * 10)', 'bill(("a", 7, 1, 7), ("b", 7, 1, 7), ("c", 3))'],
        ('billing/invoice.py', '            out[rate] = out.get(rate, 0) + percent(cents, rate)\n        return out', '            out[rate] = out.get(rate, 0) + cents\n        return {rate: percent(cents, rate) for rate, cents in out.items()}'))

    bug('logs', 'The last entry in a log never shows up in the results.', {'logs/entries.py': '''
        """Reads a log. An entry starts with a level and a colon; lines after it that start with a space belong to it."""

        LEVELS = ("DEBUG", "INFO", "WARN", "ERROR")


        def start_of(line):
            """(level, text) if LINE starts an entry, else None."""
            level, colon, text = line.partition(":")
            if colon and level in LEVELS:
                return level, text.strip()
            return None


        def entries(lines):
            """Every (level, text)."""
            out = []
            level, text = None, []
            for line in lines:
                started = start_of(line)
                if started:
                    if level:
                        out.append((level, " ".join(text)))
                    level, text = started[0], [started[1]]
                elif level and line.startswith(" "):
                    text.append(line.strip())
            return out


        def at_least(lines, lowest):
            """Entries of the level LOWEST or worse."""
            limit = LEVELS.index(lowest)
            return [text for level, text in entries(lines) if LEVELS.index(level) >= limit]


        def counts(lines):
            out = dict.fromkeys(LEVELS, 0)
            for level, _ in entries(lines):
                out[level] += 1
            return out
        ''', 'logs/__init__.py': ''}, 'from logs.entries import *', [('entries(["INFO: up", "ERROR: bad", "  line 3"])', '[("INFO", "up"), ("ERROR", "bad line 3")]')],
        ['entries(["INFO: up", "ERROR: bad", "  line 3"])', 'entries([])', 'entries(["  lost", "noise"])', 'at_least(["INFO: a", "WARN: b", "DEBUG: c", "ERROR: d"], "WARN")', 'counts(["INFO: a", "INFO: b"])', 'entries(["WARN: x: y", "noise", " more"])'],
        ('logs/entries.py', '            text.append(line.strip())\n    return out', '            text.append(line.strip())\n    if level:\n        out.append((level, " ".join(text)))\n    return out'))

    bug('roles', 'An admin who gets the editor role through another role cannot do what editors can. Rights should be passed on through any number of roles.', {'auth/roles.py': '''
        """Roles have rights of their own, and can include other roles."""


        class Roles:
            def __init__(self):
                self.rights = {}
                self.includes = {}

            def define(self, role, rights=(), includes=()):
                self.rights[role] = set(rights)
                self.includes[role] = list(includes)
                return self

            def rights_of(self, role):
                """Every right that comes with ROLE."""
                found = set(self.rights.get(role, ()))
                for other in self.includes.get(role, ()):
                    found |= self.rights.get(other, set())
                return found
        ''', 'auth/people.py': '''
        class People:
            def __init__(self, roles):
                self.roles = roles
                self.given = {}

            def give(self, person, role):
                self.given.setdefault(person, set()).add(role)

            def take(self, person, role):
                self.given.get(person, set()).discard(role)

            def can(self, person, right):
                return any(right in self.roles.rights_of(role) for role in self.given.get(person, ()))
        ''', 'auth/__init__.py': ''}, '''from auth.roles import *
from auth.people import *
R = Roles().define("reader", ["read"]).define("editor", ["write"], ["reader"]).define("admin", ["ban"], ["editor"]).define("owner", [], ["admin"])
def can(role, right):
    p = People(R); p.give("ann", role)
    return p.can("ann", right)''',
        [('can("admin", "read")', 'True'), ('can("reader", "write")', 'False')],
        ['can("admin", "read")', 'can("reader", "write")', 'sorted(R.rights_of("owner"))', 'sorted(R.rights_of("editor"))', 'R.rights_of("nobody")', 'can("owner", "fly")', '(R.rights_of("admin"), sorted(R.rights["admin"]))[1]'],
        ('auth/roles.py', 'found |= self.rights.get(other, set())', 'found |= self.rights_of(other)'))

    bug('freetime', 'The calendar never offers the free time at the end of the day.', {'planner/spans.py': '''
        def merge(spans):
            """Overlapping or touching (start, end) spans joined together, in order."""
            out = []
            for start, end in sorted(spans):
                if out and start <= out[-1][1]:
                    out[-1] = (out[-1][0], max(end, out[-1][1]))
                else:
                    out.append((start, end))
            return out
        ''', 'planner/day.py': '''
        from planner.spans import merge


        class Day:
            """Times are minutes after midnight."""

            def __init__(self, opens=540, closes=1020):
                self.opens = opens
                self.closes = closes
                self.busy = []

            def book(self, start, end):
                if end <= start:
                    raise ValueError("it must end after it starts")
                self.busy.append((start, end))
                return self

            def free(self, minutes=1):
                """Free spans of at least MINUTES during opening hours."""
                out, position = [], self.opens
                for start, end in merge(self.busy):
                    if start - position >= minutes:
                        out.append((position, start))
                    position = max(position, end)
                return out

            def first_free(self, minutes):
                spans = self.free(minutes)
                return spans[0][0] if spans else None
        ''', 'planner/__init__.py': ''}, '''from planner.day import *
def free(minutes, *spans):
    d = Day(0, 100)
    for s in spans: d.book(*s)
    return d.free(minutes), d.first_free(minutes)''',
        [('free(1, (20, 40))', '([(0, 20), (40, 100)], 0)')],
        ['free(1, (20, 40))', 'free(1)', 'free(1, (0, 100))', 'free(30, (10, 50), (40, 60))', 'free(50, (0, 60))', 'free(1, (90, 100), (0, 10))', 'free(41, (0, 60))'],
        ('planner/day.py', '            position = max(position, end)\n        return out', '            position = max(position, end)\n        if self.closes - position >= minutes:\n            out.append((position, self.closes))\n        return out'))

    # --- held back: never trained on ---
    bug('playlist', 'Removing a song that comes before the one playing makes the player jump ahead by one song.', {'player/playlist.py': '''
        """Songs in order, and which one is playing."""


        class Playlist:
            def __init__(self, *songs):
                self.songs = list(songs)
                self.position = 0

            def playing(self):
                if not self.songs:
                    return None
                return self.songs[self.position]

            def skip(self, count=1):
                if self.songs:
                    self.position = (self.position + count) % len(self.songs)
                return self.playing()

            def insert_next(self, song):
                self.songs.insert(self.position + 1, song)

            def remove(self, song):
                """Take SONG out. If it is playing, the one after it starts."""
                index = self.songs.index(song)
                del self.songs[index]
                if self.position >= len(self.songs):
                    self.position = 0

            def upcoming(self):
                return self.songs[self.position + 1:]
        ''', 'player/__init__.py': ''}, '''from player.playlist import *
def after(skip, *gone):
    p = Playlist("a", "b", "c", "d"); p.skip(skip)
    for g in gone: p.remove(g)
    return p.playing(), p.upcoming()''',
        [('after(2, "a")', '("c", ["d"])')], ['after(2, "a")', 'after(2, "c")', 'after(1, "d")', 'after(3, "d")', 'after(3, "a", "b")', 'after(0, "a", "b", "c", "d")', 'after(3, "a")'],
        ('player/playlist.py', '        del self.songs[index]\n', '        del self.songs[index]\n        if index < self.position:\n            self.position -= 1\n'), held=True)

    bug('ranking', 'Players with the same score get different places. They should share a place, and the next player should come after all of them: 1, 1, 3.', {'scores/board.py': '''
        """High scores."""


        class Board:
            def __init__(self):
                self.best = {}

            def record(self, player, score):
                """Keep the best score of every player."""
                if score > self.best.get(player, -1):
                    self.best[player] = score
                return self

            def ordered(self):
                return sorted(self.best.items(), key=lambda item: (-item[1], item[0]))

            def places(self):
                """(place, player, score) from first to last."""
                out = []
                for place, (player, score) in enumerate(self.ordered(), 1):
                    out.append((place, player, score))
                return out

            def place_of(self, player):
                for place, name, _ in self.places():
                    if name == player:
                        return place
                return None

            def podium(self):
                """Everyone in the first three places."""
                return [player for place, player, _ in self.places() if place <= 3]
        ''', 'scores/__init__.py': ''}, '''from scores.board import *
def places(**scores):
    b = Board()
    for p, s in scores.items(): b.record(p, s)
    return b.places(), b.podium()''',
        [('places(ann=5, bob=5, cat=3)', '([(1, "ann", 5), (1, "bob", 5), (3, "cat", 3)], ["ann", "bob", "cat"])')],
        ['places(ann=5, bob=5, cat=3)', 'places(a=9, b=8, c=7, d=6)', 'places(a=9, b=8, c=8, d=8, e=1)', 'places()', 'places(a=1, b=1, c=1, d=1)', 'Board().record("a", 3).place_of("b")', 'places(a=9, b=9, c=5, d=5, e=2)'],
        ('scores/board.py', '            out.append((place, player, score))', '            if out and out[-1][2] == score:\n                place = out[-1][0]\n            out.append((place, player, score))'), held=True)

    bug('lookup', 'Paths that go through a list, like users.0.name, always give the default.', {'data/paths.py': '''
        """Reads and changes nested data by path, like user.address.city."""


        def step(value, key):
            """(True, what is at KEY), or (False, None)."""
            if isinstance(value, dict) and key in value:
                return True, value[key]
            return False, None


        def get(data, path, default=None):
            value = data
            for key in path.split("."):
                found, value = step(value, key)
                if not found:
                    return default
            return value


        def put(data, path, new):
            """Set the value at PATH, making dictionaries on the way."""
            *parents, last = path.split(".")
            for key in parents:
                data = data.setdefault(key, {})
            data[last] = new


        def pick(data, *paths):
            """Only these paths, as a flat dictionary. Missing ones are left out."""
            missing = object()
            out = {}
            for path in paths:
                value = get(data, path, missing)
                if value is not missing:
                    out[path] = value
            return out
        ''', 'data/__init__.py': ''}, 'from data.paths import *\nD = {"users": [{"name": "ann"}, {"name": "bob", "tags": ["x", "y"]}], "n": 0, "0": "zero"}',
        [('get(D, "users.0.name")', '"ann"'), ('get(D, "users.9.name", "none")', '"none"')],
        ['get(D, "users.0.name")', 'get(D, "users.9.name", "none")', 'get(D, "users.1.tags.1")', 'get(D, "users.x", 5)', 'get(D, "n", 7)', 'get(D, "0")', 'pick(D, "users.1.name", "users.2.name", "n")', 'get(D, "n.0", "d")'],
        ('data/paths.py', '        return True, value[key]\n', '        return True, value[key]\n    if isinstance(value, list) and key.isdigit() and int(key) < len(value):\n        return True, value[int(key)]\n'), held=True)

    bug('bills', 'A bill that is due on the 31st crashes in shorter months. It should be due on the last day of those months.', {'bills/schedule.py': '''
        """Bills that come back every month."""
        import calendar
        from datetime import date


        def add_months(year, month, count):
            index = year * 12 + month - 1 + count
            return index // 12, index % 12 + 1


        class Bill:
            def __init__(self, name, cents, first, every=1):
                """EVERY is the number of months between two payments."""
                self.name = name
                self.cents = cents
                self.first = first
                self.every = every

            def due(self, number):
                """The date of payment NUMBER, counting from 0."""
                year, month = add_months(self.first.year, self.first.month, number * self.every)
                return date(year, month, self.first.day)

            def between(self, start, end):
                """Every payment date from START to END, both included."""
                out, number = [], 0
                while self.due(number) <= end:
                    if self.due(number) >= start:
                        out.append(self.due(number))
                    number += 1
                return out

            def cost(self, start, end):
                return self.cents * len(self.between(start, end))
        ''', 'bills/__init__.py': ''}, '''from bills.schedule import *
def dates(first, count, every=1):
    b = Bill("rent", 100, date.fromisoformat(first), every)
    return [str(b.due(n)) for n in range(count)]''',
        [('dates("2026-01-31", 3)', '["2026-01-31", "2026-02-28", "2026-03-31"]')],
        ['dates("2026-01-31", 3)', 'dates("2028-01-30", 2)', 'dates("2026-11-15", 3)', 'dates("2026-08-31", 4, 3)', 'Bill("x", 50, date(2026, 1, 31)).cost(date(2026, 2, 1), date(2026, 4, 30))', 'dates("2027-12-31", 3)'],
        ('bills/schedule.py', 'return date(year, month, self.first.day)', 'return date(year, month, min(self.first.day, calendar.monthrange(year, month)[1]))'), held=True)

    bug('contacts', 'Searching contacts for % or _ finds everyone. Those characters should be searched for like any others.', {'contacts/store.py': '''
        """Contacts in SQLite."""
        import sqlite3

        SCHEMA = "CREATE TABLE contact (id INTEGER PRIMARY KEY, name TEXT NOT NULL, note TEXT NOT NULL DEFAULT '')"


        class Contacts:
            def __init__(self):
                self.db = sqlite3.connect(":memory:")
                self.db.execute(SCHEMA)

            def add(self, name, note=""):
                name = name.strip()
                if not name:
                    raise ValueError("a contact needs a name")
                with self.db:
                    self.db.execute("INSERT INTO contact (name, note) VALUES (?, ?)", (name, note))
                return self

            def rename(self, old, new):
                with self.db:
                    changed = self.db.execute("UPDATE contact SET name = ? WHERE name = ?", (new, old))
                return changed.rowcount

            def search(self, text):
                """Names of contacts with TEXT in their name or note. Upper and lower case are the same."""
                pattern = f"%{text}%"
                rows = self.db.execute(
                    "SELECT name FROM contact"
                    " WHERE name LIKE ? OR note LIKE ?"
                    " ORDER BY name",
                    (pattern, pattern),
                )
                return [name for name, in rows]

            def count(self):
                return self.db.execute("SELECT COUNT(*) FROM contact").fetchone()[0]
        ''', 'contacts/__init__.py': ''}, 'from contacts.store import *\nC = Contacts().add("Ann", "gets 10% off").add("Bob_2").add("Cat", "ann knows them")',
        [('C.search("%")', '["Ann"]'), ('C.search("ann")', '["Ann", "Cat"]')],
        ['C.search("%")', 'C.search("ann")', 'C.search("_")', 'C.search("")', 'C.search("0% o")', 'C.search("b_2")', 'C.search("zzz")', 'C.search("a_n")'],
        ('contacts/store.py', '" WHERE name LIKE ? OR note LIKE ?"\n            " ORDER BY name",\n            (pattern, pattern),', '" WHERE instr(lower(name), lower(?)) OR instr(lower(note), lower(?))"\n            " ORDER BY name",\n            (text, text),'), held=True)

    bug('brackets', 'The checker says (] is fine. A closing bracket has to match the one that was opened last.', {'lint/brackets.py': '''
        """Checks the brackets in a piece of source code."""

        PAIRS = {")": "(", "]": "[", "}": "{"}


        class Problem:
            def __init__(self, position, message):
                self.position = position
                self.message = message

            def __repr__(self):
                return f"{self.position}: {self.message}"


        def check(source):
            """The first problem, or None. Brackets inside double quotes do not count."""
            opened = []
            quoted = False
            for position, c in enumerate(source):
                if c == '"':
                    quoted = not quoted
                elif quoted:
                    continue
                elif c in PAIRS.values():
                    opened.append((position, c))
                elif c in PAIRS:
                    if not opened:
                        return Problem(position, f"{c} was never opened")
                    opened.pop()
            if opened:
                position, c = opened[-1]
                return Problem(position, f"{c} is never closed")
            return None


        def depth(source):
            """How deep the brackets go."""
            level = deepest = 0
            for c in source:
                if c in PAIRS.values():
                    level += 1
                    deepest = max(deepest, level)
                elif c in PAIRS:
                    level -= 1
            return deepest
        ''', 'lint/__init__.py': ''}, 'from lint.brackets import *\ndef where(source):\n    p = check(source)\n    return p and p.position',
        [('where("(]")', '1'), ('where("([])")', 'None')],
        ['where("(]")', 'where("([])")', 'where("([)]")', 'where("{(})")', 'where(\'("]")\')', 'where(")")', 'where("(()")', 'where("")', 'depth("([])")'],
        ('lint/brackets.py', '            opened.pop()\n', '            if opened.pop()[1] != PAIRS[c]:\n                return Problem(position, f"{c} does not match")\n'), held=True)

    bug('runoff', 'When a voter\'s first choice is knocked out, their vote is lost. It should go to their next choice that is still in.', {'election/count.py': '''
        """Ranked voting. Every ballot lists options, best first. The option with the fewest votes is
        knocked out until one has more than half of the votes that still count."""


        def tally(ballots, remaining):
            """Votes for each remaining option."""
            votes = {option: 0 for option in remaining}
            for ballot in ballots:
                if ballot and ballot[0] in remaining:
                    votes[ballot[0]] += 1
            return votes


        def weakest(votes):
            """The option to knock out. If several have the fewest votes, the last in the alphabet goes."""
            fewest = min(votes.values())
            return max(option for option, count in votes.items() if count == fewest)


        def rounds(ballots):
            """The votes in every round."""
            remaining = {option for ballot in ballots for option in ballot}
            out = []
            while remaining:
                votes = tally(ballots, remaining)
                out.append(dict(sorted(votes.items())))
                if max(votes.values()) * 2 > sum(votes.values()) or len(remaining) == 1:
                    break
                remaining.remove(weakest(votes))
            return out


        def winner(ballots):
            history = rounds(ballots)
            if not history:
                return None
            last = history[-1]
            return max(last, key=last.get)
        ''', 'election/__init__.py': ''}, 'from election.count import *', [('winner(["a", "a", "b", "b", "cb"])', '"b"')],
        ['winner(["a", "a", "b", "b", "cb"])', 'rounds(["a", "a", "b", "b", "cb"])', 'winner([])', 'winner(["ab", "ab", "b"])', 'rounds(["dcb", "cb", "b", "b", "a", "a", "a"])', 'winner(["", "a"])', 'rounds(["c", "a", "a", "b", "b"])'],
        ('election/count.py', '        if ballot and ballot[0] in remaining:\n            votes[ballot[0]] += 1\n', '        for option in ballot:\n            if option in remaining:\n                votes[option] += 1\n                break\n'), held=True)

    bug('visits', 'Days without any visits are missing from the weekly report. They should be there with 0.', {'visits/store.py': '''
        import sqlite3


        def create(visits):
            """VISITS are (day, page). Days are whole numbers."""
            db = sqlite3.connect(":memory:")
            db.execute("CREATE TABLE visit (day INTEGER NOT NULL, page TEXT NOT NULL)")
            db.executemany("INSERT INTO visit VALUES (?, ?)", visits)
            return db


        def per_day(db, start, end):
            """(day, visits) from START to END, both included."""
            return db.execute(
                "SELECT day, COUNT(*) FROM visit"
                " WHERE day BETWEEN ? AND ?"
                " GROUP BY day ORDER BY day",
                (start, end),
            ).fetchall()


        def top_pages(db, count):
            return db.execute(
                "SELECT page, COUNT(*) AS visits FROM visit"
                " GROUP BY page ORDER BY visits DESC, page LIMIT ?",
                (count,),
            ).fetchall()
        ''', 'visits/report.py': '''
        from visits import store


        def week(db, last_day):
            """[(day, visits)] for the seven days up to LAST_DAY."""
            first = last_day - 6
            return [tuple(row) for row in store.per_day(db, first, last_day)]


        def average(db, last_day):
            """Visits per day over that week."""
            days = week(db, last_day)
            if not days:
                return 0.0
            return sum(count for _, count in days) / 7


        def busiest(db, last_day):
            days = week(db, last_day)
            return max(days, key=lambda d: d[1])[0] if days else None
        ''', 'visits/__init__.py': ''}, 'from visits import store, report\nV = store.create([(1, "a"), (3, "a"), (3, "b"), (7, "a"), (9, "c")])',
        [('report.week(V, 7)', '[(1, 1), (2, 0), (3, 2), (4, 0), (5, 0), (6, 0), (7, 1)]')],
        ['report.week(V, 7)', 'report.week(V, 9)', 'report.week(V, 30)', 'report.average(V, 7)', 'report.average(V, 30)', 'report.busiest(V, 7)', 'store.top_pages(V, 2)'],
        ('visits/report.py', '    return [tuple(row) for row in store.per_day(db, first, last_day)]', '    counts = dict(store.per_day(db, first, last_day))\n    return [(day, counts.get(day, 0)) for day in range(first, last_day + 1)]'), held=True)
