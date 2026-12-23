"""Bugs to train and test on: small ones here, larger ones in larger.py. Each has a visible test and hidden cases.

A case is an expression to evaluate against the agent's code. What it should give is worked out here, from the reference
fix, and never enters the machine: the judge fork only evaluates expressions and sends back what it got.
"""
import json, re, subprocess, sys, tempfile, textwrap
from pathlib import Path
import larger

DIR = '/srv/project'
VARIANTS, LIMIT, AT_ONCE = ('1',), 300, 16
REQUIRED = ('applies', 'test_untouched', 'cases')
REPO, WAYS = None, []
RUNNER = r"""
import json, sys
sys.path.insert(0, '.'); sys.dont_write_bytecode = True
job = json.loads(sys.stdin.read()); out = []; real = sys.stdout; sys.stdout = sys.stderr
for case in job['cases']:
    try: space = {}; exec(job['use'], space); out.append(repr(eval(case, space)))
    except BaseException as e: out.append('!' + type(e).__name__)
real.write(json.dumps(out))
"""


class Bug:
    def __init__(self, name, held, say, files, use, tests, cases, fix):
        d = lambda s: textwrap.dedent(s).strip() + '\n'
        self.name, self.held_back, self.use, self.cases, self.fix = name, held, use, cases, fix
        self.TASK = say + ' Fix it in this project without changing test.py, and run python3 test.py until it passes. '
        self.files = {k: d(v) for k, v in files.items()}
        self.files['test.py'] = use + '\n\n' + ''.join(f'got = {e}\nassert got == {w}, f"{e.replace(chr(34), chr(39)).replace("{", "{{").replace("}", "}}")} gave {{got!r}}, expected {w.replace(chr(34), chr(39)).replace("{", "{{").replace("}", "}}")}"\n' for e, w in tests) + 'print("all passed")\n'

    def write(self, d, fixed=False):
        for k, v in self.files.items():
            p = Path(d) / k; p.parent.mkdir(parents=True, exist_ok=True)
            if fixed and k == self.fix[0]:
                assert v.count(self.fix[1]) == 1, (self.name, 'the fix must match once'); v = v.replace(self.fix[1], self.fix[2])
            p.write_text(v)

    def job(self): return json.dumps(dict(use=self.use, cases=self.cases))

    def here(self, fixed):
        with tempfile.TemporaryDirectory() as d:
            self.write(d, fixed)
            r = subprocess.run([sys.executable, '-c', RUNNER], input=self.job(), capture_output=True, text=True, cwd=d, timeout=20)
            t = subprocess.run([sys.executable, 'test.py'], capture_output=True, text=True, cwd=d, timeout=20)
            return json.loads(r.stdout), t.returncode == 0

    def check(self, run, patch, variant):
        want = self.here(True)[0]
        ok = dict(applies=not patch or not run('git apply -', input=patch, check=False).returncode)
        ok['test_untouched'] = not run('git diff --quiet HEAD -- test.py', check=False).returncode
        ok['tests'] = not run('timeout 20 python3 test.py', check=False).returncode
        try: got = json.loads(run(f"timeout 20 python3 -c '{RUNNER.replace(chr(39), chr(34))}'", input=self.job(), check=False).stdout)
        except ValueError: got = []
        ok['cases'] = got == want
        return ok


BUGS = []
def bug(name, say, files, use, tests, cases, fix, held=False): BUGS.append(Bug(name, held, say, files, use, tests, cases, fix))


# --- trained on ---
bug('cart', 'The discount is taken off orders that are too small for it.', {'pricing.py': '''
    """Order totals, in cents."""
    MINIMUM = 5000


    def subtotal(lines):
        return sum(price * count for price, count in lines)


    def total(lines, percent_off=0):
        amount = subtotal(lines)
        if percent_off:
            amount -= amount * percent_off // 100
        return amount
    '''}, 'from pricing import *', [('total([(1000, 2)], 10)', '2000'), ('total([(5000, 1)], 10)', '4500')],
    ['total([(1000, 2)], 10)', 'total([(5000, 1)], 10)', 'total([(4999, 1)], 50)', 'total([(5001, 1)], 10)', 'total([], 10)', 'total([(9000, 1)])'],
    ('pricing.py', 'if percent_off:', 'if percent_off and amount >= MINIMUM:'))

bug('pages', 'The last page of a listing is missing when it is not full.', {'listing.py': '''
    def page_count(total, size):
        """How many pages TOTAL items need."""
        return total // size


    def page(items, number, size):
        """Page NUMBER, counting from 1."""
        if not 1 <= number <= page_count(len(items), size):
            return []
        start = (number - 1) * size
        return items[start:start + size]
    '''}, 'from listing import *', [('page([1, 2, 3], 2, 2)', '[3]'), ('page_count(4, 2)', '2')],
    ['page([1, 2, 3], 2, 2)', 'page_count(0, 5)', 'page_count(5, 5)', 'page_count(6, 5)', 'page([1], 1, 10)', 'page([1, 2], 3, 1)', 'page([1, 2], 0, 1)'],
    ('listing.py', 'return total // size', 'return -(-total // size)'))

bug('retry', 'Waiting between retries grows without limit; it should never be longer than the cap.', {'net/backoff.py': '''
    BASE, CAP = 0.5, 30.0


    def delay(attempt):
        """Seconds to wait before retry ATTEMPT, counting from 0."""
        return BASE * 2 ** attempt


    def schedule(attempts):
        return [delay(n) for n in range(attempts)]
    ''', 'net/__init__.py': ''}, 'from net.backoff import *', [('delay(0)', '0.5'), ('delay(10)', '30.0')],
    ['delay(0)', 'delay(5)', 'delay(6)', 'delay(50)', 'schedule(8)', 'schedule(0)'],
    ('net/backoff.py', 'return BASE * 2 ** attempt', 'return min(CAP, BASE * 2 ** attempt)'))

bug('tags', 'Tags added to one note show up on every other note.', {'notes.py': '''
    class Note:
        def __init__(self, text, tags=[]):
            self.text = text
            self.tags = tags

        def tag(self, name):
            if name not in self.tags:
                self.tags.append(name)
            return self
    '''}, 'from notes import *', [('[Note("a").tag("x").tags, Note("b").tags]', '[["x"], []]')],
    ['[Note("a").tag("x").tags, Note("b").tags]', 'Note("a", ["y"]).tag("z").tags', 'Note("a").tag("x").tag("x").tags'],
    ('notes.py', 'self.tags = tags', 'self.tags = list(tags)'))

bug('slug', 'Titles with several spaces or punctuation in a row get slugs with double dashes.', {'text/slug.py': '''
    def slug(title):
        out = []
        for c in title.lower():
            out.append(c if c.isalnum() else "-")
        return "".join(out).strip("-")
    ''', 'text/__init__.py': ''}, 'from text.slug import slug', [('slug("Hello,  World!")', '"hello-world"')],
    ['slug("Hello,  World!")', 'slug("a -- b")', 'slug("  x  ")', 'slug("...")', 'slug("One Two")', 'slug("a_b")'],
    ('text/slug.py', 'return "".join(out).strip("-")', 'return "-".join(p for p in "".join(out).split("-") if p)'))

bug('leap', 'The calendar says 1900 was a leap year.', {'days.py': '''
    LENGTHS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


    def is_leap(year):
        return year % 4 == 0


    def days_in(year, month):
        return LENGTHS[month - 1] + (month == 2 and is_leap(year))
    '''}, 'from days import *', [('days_in(1900, 2)', '28'), ('days_in(2000, 2)', '29')],
    ['days_in(1900, 2)', 'days_in(2000, 2)', 'days_in(2024, 2)', 'days_in(2023, 2)', 'days_in(2100, 2)', 'days_in(2024, 1)', 'is_leap(2400)'],
    ('days.py', 'return year % 4 == 0', 'return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)'))

bug('stock', 'Taking more items than are in stock leaves a negative count. It should raise ValueError and change nothing.', {'warehouse.py': '''
    class Warehouse:
        def __init__(self, stock):
            self.stock = dict(stock)

        def take(self, item, count):
            self.stock[item] = self.stock.get(item, 0) - count
            return self.stock[item]
    ''', 'errors.py': '''
    def attempt(f, *args):
        """The result, or the name of the error."""
        try:
            return f(*args)
        except Exception as e:
            return type(e).__name__
    '''}, 'from warehouse import *\nfrom errors import attempt', [('attempt(Warehouse({"a": 1}).take, "a", 2)', '"ValueError"'), ('attempt(Warehouse({"a": 2}).take, "a", 2)', '0')],
    ['attempt(Warehouse({"a": 1}).take, "a", 2)', 'attempt(Warehouse({"a": 2}).take, "a", 2)', 'attempt(Warehouse({}).take, "b", 1)', '(lambda w: (attempt(w.take, "a", 9), w.stock)[1])(Warehouse({"a": 3}))', 'attempt(Warehouse({"a": 5}).take, "a", 1)'],
    ('warehouse.py', 'self.stock[item] = self.stock.get(item, 0) - count', 'if count > self.stock.get(item, 0):\n            raise ValueError(item)\n        self.stock[item] = self.stock.get(item, 0) - count'))

bug('merge', 'Merging settings changes the defaults that were passed in.', {'settings.py': '''
    def merge(defaults, changes):
        """DEFAULTS with CHANGES on top. Nested settings are merged too."""
        out = defaults
        for key, value in changes.items():
            if isinstance(value, dict) and isinstance(out.get(key), dict):
                out[key] = merge(out[key], value)
            else:
                out[key] = value
        return out
    '''}, 'from settings import *', [('(lambda d: (merge(d, {"a": 2}), d))({"a": 1})', '({"a": 2}, {"a": 1})')],
    ['(lambda d: (merge(d, {"a": 2}), d))({"a": 1})', '(lambda d: (merge(d, {"a": {"c": 3}}), d))({"a": {"b": 1}})', 'merge({}, {"x": 1})', 'merge({"x": {"y": 1}}, {"x": 5})'],
    ('settings.py', 'out = defaults', 'out = dict(defaults)'))

bug('search', 'Looking up the last name in the directory never finds it.', {'directory.py': '''
    def find(names, wanted):
        """Position of WANTED in the sorted list NAMES, or -1."""
        low, high = 0, len(names) - 1
        while low < high:
            middle = (low + high) // 2
            if names[middle] == wanted:
                return middle
            if names[middle] < wanted:
                low = middle + 1
            else:
                high = middle - 1
        return -1
    '''}, 'from directory import *', [('find(["a", "b", "c"], "c")', '2'), ('find(["a"], "a")', '0')],
    ['find(["a", "b", "c"], "c")', 'find(["a"], "a")', 'find([], "a")', 'find(["a", "c"], "b")', '[find(list("abcdefg"), x) for x in "abcdefg"]', '[find(list("abcdef"), x) for x in "abcdef"]'],
    ('directory.py', 'while low < high:', 'while low <= high:'))

bug('csvline', 'Commas inside quoted fields split the field in two.', {'importer/line.py': '''
    def split(line):
        """Fields of one CSV line. A field may be wrapped in double quotes."""
        fields, field, quoted = [], "", False
        for c in line:
            if c == '"':
                quoted = not quoted
            elif c == ",":
                fields.append(field)
                field = ""
            else:
                field += c
        return fields + [field]
    ''', 'importer/__init__.py': ''}, 'from importer.line import split', [('split(\'a,"b,c",d\')', '["a", "b,c", "d"]')],
    ['split(\'a,"b,c",d\')', 'split("a,b")', 'split("")', 'split(\'"x,y"\')', 'split(\'a,"",b\')', 'split(\'"a,b","c,d"\')'],
    ('importer/line.py', 'elif c == ",":', 'elif c == "," and not quoted:'))

bug('cache', 'The cache throws out the entry that was used most recently instead of the oldest one.', {'lru.py': '''
    from collections import OrderedDict


    class Cache:
        def __init__(self, size):
            self.size, self.data = size, OrderedDict()

        def get(self, key):
            if key in self.data:
                self.data.move_to_end(key)
            return self.data.get(key)

        def put(self, key, value):
            self.data[key] = value
            self.data.move_to_end(key)
            if len(self.data) > self.size:
                self.data.popitem()
    '''}, 'from lru import *\ndef fill(size, *keys):\n    c = Cache(size)\n    for k in keys: c.put(k, k) if k > 0 else c.get(-k)\n    return list(c.data)', [('fill(2, 1, 2, 3)', '[2, 3]')],
    ['fill(2, 1, 2, 3)', 'fill(2, 1, 2, -1, 3)', 'fill(1, 1, 2)', 'fill(3, 1, 2)', 'fill(2, 1, 1, 2, 3, 4)'],
    ('lru.py', 'self.data.popitem()', 'self.data.popitem(last=False)'))

bug('grade', 'A score of exactly 90 gets a B, but it should be an A. The other limits are wrong in the same way.', {'school/grades.py': '''
    LIMITS = [(90, "A"), (80, "B"), (70, "C")]


    def grade(score):
        for limit, letter in LIMITS:
            if score > limit:
                return letter
        return "F"
    ''', 'school/__init__.py': ''}, 'from school.grades import *', [('grade(90)', '"A"'), ('grade(89)', '"B"')],
    ['[grade(s) for s in (100, 91, 90, 89, 80, 79, 70, 69, 0)]'], ('school/grades.py', 'if score > limit:', 'if score >= limit:'))

bug('duration', 'Durations of an hour or more lose their hours.', {'clock.py': '''
    def show(seconds):
        """'1:02:03', or '2:03' under an hour."""
        minutes, seconds = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)
        return f"{minutes}:{seconds:02}"
    '''}, 'from clock import *', [('show(3723)', '"1:02:03"'), ('show(123)', '"2:03"')],
    ['show(3723)', 'show(123)', 'show(0)', 'show(3600)', 'show(3599)', 'show(36000)'],
    ('clock.py', 'return f"{minutes}:{seconds:02}"', 'return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"'))

bug('median', 'The median is wrong for lists that are not already sorted, and for lists with an even length.', {'stats.py': '''
    def mean(values):
        return sum(values) / len(values)


    def median(values):
        return values[len(values) // 2]
    '''}, 'from stats import *', [('median([3, 1, 2])', '2'), ('median([4, 1, 3, 2])', '2.5')],
    ['median([3, 1, 2])', 'median([4, 1, 3, 2])', 'median([5])', 'median([1, 2])', 'mean([1, 2])'],
    ('stats.py', 'return values[len(values) // 2]', 'values = sorted(values)\n    half = len(values) // 2\n    return values[half] if len(values) % 2 else mean(values[half - 1:half + 1])'))

bug('access', 'People who were removed from a project can still open it if they are on the guest list.', {'access/rules.py': '''
    def can_open(user, project):
        if user == project["owner"]:
            return True
        if user in project.get("guests", ()):
            return True
        if user in project.get("removed", ()):
            return False
        return project.get("public", False)
    ''', 'access/__init__.py': ''}, 'from access.rules import *', [('can_open("x", {"owner": "o", "guests": ["x"], "removed": ["x"]})', 'False')],
    ['can_open("x", {"owner": "o", "guests": ["x"], "removed": ["x"]})', 'can_open("x", {"owner": "o", "guests": ["x"]})', 'can_open("o", {"owner": "o", "removed": ["o"]})', 'can_open("y", {"owner": "o", "public": True})', 'can_open("y", {"owner": "o", "public": True, "removed": ["y"]})', 'can_open("y", {"owner": "o"})'],
    ('access/rules.py', 'if user in project.get("guests", ()):', 'if user in project.get("guests", ()) and user not in project.get("removed", ()):'))

bug('wrap', 'Wrapped lines come out one character too long.', {'layout.py': '''
    def wrap(text, width):
        """Lines of at most WIDTH characters, broken at spaces."""
        lines, line = [], ""
        for word in text.split():
            if line and len(line) + len(word) > width:
                lines.append(line)
                line = word
            else:
                line = line + " " + word if line else word
        return lines + [line] if line else lines
    '''}, 'from layout import *', [('wrap("aa bb", 4)', '["aa", "bb"]'), ('wrap("aa bb", 5)', '["aa bb"]')],
    ['wrap("aa bb", 4)', 'wrap("aa bb", 5)', 'wrap("", 5)', 'wrap("a b c d", 3)', 'wrap("long words here", 4)', 'wrap("one two three", 7)'],
    ('layout.py', 'if line and len(line) + len(word) > width:', 'if line and len(line) + 1 + len(word) > width:'))

bug('votes', 'When two options have the same number of votes, the winner changes depending on who voted first. It should be the one first in the alphabet.', {'poll.py': '''
    from collections import Counter


    def winner(votes):
        """The option with the most votes, or None."""
        counts = Counter(votes)
        return max(counts, key=lambda name: counts[name]) if counts else None
    '''}, 'from poll import *', [('winner(["b", "a"])', '"a"'), ('winner(["b", "b", "a"])', '"b"')],
    ['winner(["b", "a"])', 'winner(["a", "b"])', 'winner(["b", "b", "a"])', 'winner([])', 'winner(["c", "b", "c", "b", "a"])'],
    ('poll.py', 'return max(counts, key=lambda name: counts[name]) if counts else None', 'return min(counts, key=lambda name: (-counts[name], name)) if counts else None'))

bug('path', 'A file request with .. in it can read files outside the shared folder. Those requests should give None.', {'share/files.py': '''
    import posixpath

    ROOT = "/srv/share"


    def locate(request):
        """Full path of a requested file."""
        return posixpath.normpath(ROOT + "/" + request)
    ''', 'share/__init__.py': ''}, 'from share.files import *', [('locate("../secret")', 'None'), ('locate("a/b.txt")', '"/srv/share/a/b.txt"')],
    ['locate("../secret")', 'locate("a/b.txt")', 'locate("a/../b")', 'locate("a/../../x")', 'locate("../share2/x")', 'locate("/a")'],
    ('share/files.py', 'return posixpath.normpath(ROOT + "/" + request)', 'path = posixpath.normpath(ROOT + "/" + request)\n    return path if path.startswith(ROOT + "/") else None'))

bug('dedupe', 'Removing duplicates shuffles the list. The first of each should stay, in the original order.', {'lists.py': '''
    def unique(items):
        return sorted(set(items))


    def chunks(items, size):
        return [items[i:i + size] for i in range(0, len(items), size)]
    '''}, 'from lists import *', [('unique([3, 1, 3, 2])', '[3, 1, 2]')],
    ['unique([3, 1, 3, 2])', 'unique([])', 'unique(["b", "a", "b"])', 'unique([1, "a", 1])', 'chunks([1, 2, 3], 2)'],
    ('lists.py', 'return sorted(set(items))', 'return list(dict.fromkeys(items))'))

bug('ledger', 'A transfer that fails because of too little money still adds money to the other account.', {'bank/ledger.py': '''
    class Ledger:
        def __init__(self, **balances):
            self.balances = balances

        def move(self, source, target, amount):
            """True if the money moved."""
            self.balances[target] += amount
            if self.balances[source] < amount:
                return False
            self.balances[source] -= amount
            return True
    ''', 'bank/__init__.py': ''}, 'from bank.ledger import *\ndef go(s, t, n, **b):\n    l = Ledger(**b)\n    return l.move(s, t, n), l.balances', [('go("a", "b", 5, a=1, b=0)', '(False, {"a": 1, "b": 0})')],
    ['go("a", "b", 5, a=1, b=0)', 'go("a", "b", 5, a=5, b=0)', 'go("a", "b", 0, a=0, b=0)', 'go("a", "a", 3, a=2)', 'go("a", "a", 3, a=4)'],
    ('bank/ledger.py', 'self.balances[target] += amount\n        if self.balances[source] < amount:\n            return False\n', 'if self.balances[source] < amount:\n            return False\n        self.balances[target] += amount\n'))

# --- held back: never trained on ---
bug('booking-hours', 'Meetings that only touch, where one ends as the next begins, are reported as a clash.', {'rooms.py': '''
    def clash(a, b):
        """Each meeting is (start, end)."""
        return a[0] <= b[1] and b[0] <= a[1]


    def free(meeting, booked):
        return not any(clash(meeting, other) for other in booked)
    '''}, 'from rooms import *', [('clash((9, 10), (10, 11))', 'False'), ('clash((9, 11), (10, 12))', 'True')],
    ['clash((9, 10), (10, 11))', 'clash((9, 11), (10, 12))', 'clash((10, 11), (9, 10))', 'clash((9, 12), (10, 11))', 'free((10, 11), [(9, 10), (11, 12)])', 'free((9, 12), [(10, 11)])'],
    ('rooms.py', 'return a[0] <= b[1] and b[0] <= a[1]', 'return a[0] < b[1] and b[0] < a[1]'), held=True)

bug('temperature', 'Converting from Fahrenheit gives the wrong Celsius value.', {'convert/heat.py': '''
    def to_fahrenheit(c):
        return c * 9 / 5 + 32


    def to_celsius(f):
        return f - 32 * 5 / 9
    ''', 'convert/__init__.py': ''}, 'from convert.heat import *', [('to_celsius(212)', '100.0')],
    ['to_celsius(212)', 'to_celsius(32)', 'to_celsius(-40)', 'to_fahrenheit(100)'], ('convert/heat.py', 'return f - 32 * 5 / 9', 'return (f - 32) * 5 / 9'), held=True)

bug('initials', 'Names with extra spaces crash the initials badge.', {'badge.py': '''
    def initials(name):
        return "".join(part[0].upper() for part in name.split(" "))
    '''}, 'from badge import *', [('initials("ada  lovelace")', '"AL"')],
    ['initials("ada  lovelace")', 'initials(" grace hopper ")', 'initials("")', 'initials("Bo")', 'initials("a b c")'], ('badge.py', 'name.split(" ")', 'name.split()'), held=True)

bug('queue', 'Jobs with the same priority do not run in the order they were added.', {'jobs/queue.py': '''
    import heapq


    class Queue:
        """Lowest priority number first."""

        def __init__(self):
            self.heap, self.count = [], 0

        def add(self, priority, name):
            self.count += 1
            heapq.heappush(self.heap, (priority, name))

        def next(self):
            return heapq.heappop(self.heap)[-1]
    ''', 'jobs/__init__.py': ''}, 'from jobs.queue import *\ndef order(*jobs):\n    q = Queue()\n    for j in jobs: q.add(*j)\n    return [q.next() for _ in jobs]', [('order((1, "b"), (1, "a"))', '["b", "a"]')],
    ['order((1, "b"), (1, "a"))', 'order((2, "x"), (1, "y"))', 'order((1, "c"), (0, "z"), (1, "a"), (1, "b"))', 'order((5, "only"))'],
    ('jobs/queue.py', '(priority, name))', '(priority, self.count, name))'), held=True)

bug('mask', 'Short card numbers are shown in full instead of being hidden.', {'cards.py': '''
    def mask(number):
        """Stars for everything but the last four digits. Four digits or fewer are hidden completely."""
        return "*" * (len(number) - 4) + number[-4:]
    '''}, 'from cards import *', [('mask("1234")', '"****"'), ('mask("12345678")', '"****5678"')],
    ['mask("1234")', 'mask("12345678")', 'mask("12")', 'mask("")', 'mask("12345")'],
    ('cards.py', 'return "*" * (len(number) - 4) + number[-4:]', 'return "*" * len(number) if len(number) <= 4 else "*" * (len(number) - 4) + number[-4:]'), held=True)

bug('streak', 'A streak still counts after a missed day.', {'habits/streak.py': '''
    def streak(days):
        """Days in a row done, up to today. DAYS is a list of True and False, oldest first."""
        run = 0
        for done in days:
            if done:
                run += 1
        return run
    ''', 'habits/__init__.py': ''}, 'from habits.streak import *', [('streak([True, False, True])', '1')],
    ['streak([True, False, True])', 'streak([True, True])', 'streak([True, False])', 'streak([])', 'streak([False, True, True, True])'],
    ('habits/streak.py', 'run += 1', 'run += 1\n        else:\n            run = 0'), held=True)

bug('query', 'Links with an = inside a value lose everything after it.', {'web/query.py': '''
    def parse(query):
        """'a=1&b=2' as a dict. A name without a value is ''."""
        out = {}
        for part in query.split("&"):
            if part:
                pieces = part.split("=")
                out[pieces[0]] = pieces[1] if len(pieces) > 1 else ""
        return out
    ''', 'web/__init__.py': ''}, 'from web.query import *', [('parse("a=b=c")', '{"a": "b=c"}')],
    ['parse("a=b=c")', 'parse("a=1&b=2")', 'parse("a")', 'parse("")', 'parse("t=x==&u=")'], ('web/query.py', 'part.split("=")', 'part.split("=", 1)'), held=True)

bug('split-bill', 'Splitting a bill loses the cents that do not divide evenly. The first people should pay one cent more.', {'bill.py': '''
    def split(cents, people):
        """What each person pays."""
        return [cents // people] * people
    '''}, 'from bill import *', [('split(100, 3)', '[34, 33, 33]')],
    ['split(100, 3)', 'split(100, 4)', 'split(5, 3)', 'split(0, 2)', 'split(1, 4)', 'split(99, 1)'],
    ('bill.py', 'return [cents // people] * people', 'each, extra = divmod(cents, people)\n    return [each + (n < extra) for n in range(people)]'), held=True)

bug('versions', 'Version 1.10 is treated as older than 1.9.', {'release/version.py': '''
    def key(version):
        return version.split(".")


    def newest(versions):
        return max(versions, key=key)
    ''', 'release/__init__.py': ''}, 'from release.version import *', [('newest(["1.9", "1.10"])', '"1.10"')],
    ['newest(["1.9", "1.10"])', 'newest(["2.0", "1.99"])', 'newest(["1.0.9", "1.0.10", "1.0.2"])', 'newest(["1.2", "1.2.1"])', 'newest(["10.0", "9.9"])'],
    ('release/version.py', 'return version.split(".")', 'return [int(part) for part in version.split(".")]'), held=True)

bug('bounds', 'Moving to the right edge of the board goes one square off it.', {'game/board.py': '''
    SIZE = 8


    def move(position, step):
        """The new (x, y), or the old one if the step would leave the board."""
        x, y = position[0] + step[0], position[1] + step[1]
        if x < 0 or y < 0 or x > SIZE or y > SIZE:
            return position
        return x, y
    ''', 'game/__init__.py': ''}, 'from game.board import *', [('move((7, 0), (1, 0))', '(7, 0)')],
    ['move((7, 0), (1, 0))', 'move((0, 7), (0, 1))', 'move((6, 6), (1, 1))', 'move((0, 0), (-1, 0))', 'move((3, 3), (0, 0))', 'move((0, 0), (0, -1))'],
    ('game/board.py', 'x > SIZE or y > SIZE', 'x >= SIZE or y >= SIZE'), held=True)

SMALL = {b.name for b in BUGS}
larger.add(bug)
TASKS = {b.name: b for b in BUGS}
SETS = {f'{"held back" if held else "trained on"}, {"small" if small else "larger"}': [b.name for b in BUGS if b.held_back == held and (b.name in SMALL) == small]
        for held in (True, False) for small in (True, False)}
TRAIN, HELD = [b.name for b in BUGS if not b.held_back], [b.name for b in BUGS if b.held_back]


def prove():
    """Each bug must fail its test and its hidden cases, and its reference fix must pass both."""
    for b in BUGS:
        (broken, t0), (good, t1) = b.here(False), b.here(True)
        assert not t0 and t1, (b.name, 'visible test', t0, t1); assert broken != good, (b.name, 'the cases do not see the bug')
        assert not any(g.startswith('!') for g in good), (b.name, good); assert not re.search(r' at 0x', str(good)), b.name
        print(f'{b.name:14} {"held back" if b.held_back else "train":9} {sum(x != y for x, y in zip(broken, good))} of {len(good)} cases see it')


if __name__ == '__main__': prove(); print(len(TRAIN), 'to train on,', len(HELD), 'held back')
