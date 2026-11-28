#!/usr/bin/env python3
"""Longrun dev server. Serves index.html and acts as a caching proxy for
OpenStreetMap's Overpass (map data) and Nominatim (place search) services.

Run:  python3 server.py [port]      then open the forwarded port in a normal browser tab.

- Tries several public Overpass servers and saves every answer in .cache/ (repeat searches are instant).
- If the port is busy (for example an old http.server is still running) it uses the next free one.
- Lines starting with "mirror failed" just mean one public server was busy; it moves on to the next.
"""
import errno, gzip, hashlib, json, os, sys, threading, urllib.parse, urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, ".cache")
os.makedirs(CACHE, exist_ok=True)
UA = "longrun-prototype/1.0 (personal student project)"
OVERPASS = os.environ.get("LONGRUN_OVERPASS",
    "https://overpass-api.de/api/interpreter,https://overpass.kumi.systems/api/interpreter,"
    "https://overpass.private.coffee/api/interpreter,https://overpass.openstreetmap.fr/api/interpreter,"
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter").split(",")
# The free servers give each visitor only about 2 slots. Never use more, and never ask for the same thing twice at once.
SLOTS = threading.BoundedSemaphore(int(os.environ.get("LONGRUN_SLOTS", "2")))
LOCK = threading.Lock()
INFLIGHT = {}
GOOD = [0]  # index of the mirror that answered last; tried first next time
NOMINATIM = os.environ.get("LONGRUN_NOMINATIM", "https://nominatim.openstreetmap.org/search")
DROPPED = (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError)

def fetch(url, data=None, timeout=20):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read()
        return gzip.decompress(body) if r.headers.get("Content-Encoding") == "gzip" else body

def cached(key, produce):
    path = os.path.join(CACHE, hashlib.sha256(key.encode()).hexdigest() + ".json")
    if os.path.exists(path):
        with open(path, "rb") as f:
            return f.read()
    with LOCK:
        job = INFLIGHT.get(key)
        owner = job is None
        if owner:
            job = INFLIGHT[key] = {"done": threading.Event(), "res": None, "err": None}
    if not owner:  # same request already running (e.g. page reloaded): wait for it instead of hitting the server again
        job["done"].wait(150)
        if job["err"]:
            raise job["err"]
        if job["res"] is None:
            raise RuntimeError("timed out waiting for the map server")
        return job["res"]
    try:
        body = produce()
        with open(path, "wb") as f:
            f.write(body)
        job["res"] = body
        return body
    except Exception as e:
        job["err"] = e
        raise
    finally:
        job["done"].set()
        with LOCK:
            INFLIGHT.pop(key, None)

class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=HERE, **k)

    def log_message(self, fmt, *args):  # keep the terminal quiet: only API calls and problems
        line = fmt % args
        if "/api/" in line or not any(f'" {c}' in line for c in ("200", "304")):
            print(line, flush=True)

    def reply(self, code, body):
        try:
            gz = len(body) > 1024 and "gzip" in self.headers.get("Accept-Encoding", "")
            if gz:
                body = gzip.compress(body, 5)
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            if gz:
                self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except DROPPED:
            pass  # the browser gave up waiting; nothing to do

    def do_POST(self):
        if self.path != "/api/overpass":
            return self.send_error(404)
        try:
            q = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
            def run():
                errs = []
                with SLOTS:
                    for a in range(len(OVERPASS)):
                        i = (GOOD[0] + a) % len(OVERPASS)
                        u = OVERPASS[i]
                        try:
                            body = fetch(u, urllib.parse.urlencode({"data": q}).encode())
                            d = json.loads(body)  # reject HTML error pages
                            if isinstance(d, dict) and "error" in str(d.get("remark", "")).lower():
                                raise RuntimeError("server busy: " + str(d["remark"])[:60])
                            GOOD[0] = i
                            return body
                        except Exception as e:
                            errs.append("%s: %s" % (urllib.parse.urlparse(u).netloc, e))
                            print("mirror failed:", errs[-1], flush=True)
                raise RuntimeError("; ".join(errs))
            self.reply(200, cached("o" + q, run))
        except DROPPED:
            pass
        except Exception as e:
            self.reply(502, json.dumps({"error": str(e)}).encode())

    def do_GET(self):
        if self.path.startswith("/api/geocode"):
            try:
                q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("q", [""])[0]
                url = NOMINATIM + "?" + urllib.parse.urlencode({"format": "json", "limit": 1, "q": q})
                def run():
                    body = fetch(url, timeout=20); json.loads(body); return body
                return self.reply(200, cached("g" + q.lower(), run))
            except DROPPED:
                return
            except Exception as e:
                print("geocode failed:", e, flush=True)
                return self.reply(502, json.dumps({"error": str(e)}).encode())
        try:
            super().do_GET()
        except DROPPED:
            pass

class Server(ThreadingHTTPServer):
    daemon_threads = True
    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], DROPPED):
            return  # browsers cancel requests all the time; not an error
        super().handle_error(request, client_address)

def main():
    start = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    for port in range(start, start + 11):
        try:
            srv = Server(("0.0.0.0", port), Handler)
            break
        except OSError as e:
            if e.errno != errno.EADDRINUSE:
                raise
            print("Port %d is busy (is an old server still running?), trying %d..." % (port, port + 1), flush=True)
    else:
        sys.exit("No free port found between %d and %d. Stop the old server with Ctrl+C and retry." % (start, start + 10))
    print("Longrun is running. Open port %d in your browser (Ports tab, globe icon)." % port, flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")

if __name__ == "__main__":
    main()
