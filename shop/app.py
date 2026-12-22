"""The running shop. What each buyer has seen lives only in this process's memory."""
import importlib
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

import booking
import schema

PATH = os.environ.get("SHOP_DB", "/var/lib/shop.db")
db = schema.connect(PATH) if os.path.exists(PATH) else schema.create(PATH)
seen = {}


class Shop(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlparse(self.path)
        buyer = parse_qs(url.query).get("buyer", ["?"])[0]
        if url.path == "/look":
            seen[buyer] = booking.look(db)
            out = {"buyer": buyer, "observed": seen[buyer]}
        elif url.path == "/book":
            importlib.reload(booking)  # use the code on disk now
            out = {"buyer": buyer, "sold": booking.book(db, buyer, seen.get(buyer, 0))}
        else:
            sold = [r[0] for r in db.execute("SELECT buyer FROM ticket ORDER BY id")]
            out = {"pid": os.getpid(), "seen": seen, "remaining": booking.look(db), "sold": sold}
        body = json.dumps(out).encode() + b"\n"
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", 8080), Shop).serve_forever()
