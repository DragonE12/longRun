#!/usr/bin/env python3
"""Longrun dev server. Serves index.html and acts as a caching proxy for
OpenStreetMap's Overpass (map data) and Nominatim (place search) services.

Run:  python3 server.py [port]      then open the forwarded port in a normal browser tab.

Why it is fast:
- Public Overpass servers spend most of their time queueing a request, not sending data. Each server
  allows about 2 requests at a time per visitor, so requests are spread across several servers at once,
  the fastest-answering server is tried first, and a slow request is also started on a second server
  (whichever answers first wins).
- Every answer is trimmed to the fields the page uses and saved in .cache/ (repeat searches are instant).
- The same request is never sent twice at the same time (for example after a page reload).

Lines starting with "mirror failed" just mean one public server was busy; it moves on to the next.
"""
import errno, gzip, hashlib, json, os, queue, sys, threading, time, urllib.parse, urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, ".cache")
os.makedirs(CACHE, exist_ok=True)
UA = "longrun-prototype/1.0 (personal student project)"
# Ordered by how fast they answered in testing; the order adapts to measured speed while running.
# (overpass.openstreetmap.fr was fastest but only accepts whitelisted users since late 2026.)
OVERPASS = os.environ.get("LONGRUN_OVERPASS",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter,"
    "https://overpass-api.de/api/interpreter,https://overpass.kumi.systems/api/interpreter,"
    "https://overpass.private.coffee/api/interpreter").split(",")
SLOTS = int(os.environ.get("LONGRUN_SLOTS", "2"))      # requests at once per public server (their limit)
HEDGE = float(os.environ.get("LONGRUN_HEDGE", "8"))    # seconds before also asking a second server
NOMINATIM = os.environ.get("LONGRUN_NOMINATIM", "https://nominatim.openstreetmap.org/search")
DROPPED = (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError)
LOCK = threading.Lock()
INFLIGHT = {}


class Mirror:
    def __init__(self, url, ms):
        self.url, self.host = url, urllib.parse.urlparse(url).netloc
        self.busy, self.fail, self.until, self.ms = 0, 0, 0.0, ms


POOL = [Mirror(u.strip(), 5000 + i * 4000) for i, u in enumerate(OVERPASS) if u.strip()]
COND = threading.Condition()


def fetch(url, data=None, timeout=20):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read()
        return gzip.decompress(body) if r.headers.get("Content-Encoding") == "gzip" else body


KEEP_WAY = ("highway", "name", "access", "foot", "footway", "amenity")
KEEP_NODE = ("amenity", "drinking_water", "access")


def slim(d):
    """Keep only what the page reads; answers shrink a lot (ways carry many tags the page ignores)."""
    out = []
    for e in d.get("elements", []):
        f = {k: e[k] for k in ("type", "id", "lat", "lon", "nodes", "center") if k in e}
        tags = e.get("tags")
        if tags:
            keep = KEEP_WAY if e.get("type") == "way" else KEEP_NODE
            tags = {k: v for k, v in tags.items() if k in keep}
            if tags:
                f["tags"] = tags
        out.append(f)
    return json.dumps({"elements": out}, separators=(",", ":")).encode()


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
    if not owner:  # same request already running (e.g. page reloaded): wait for it instead of asking again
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


def acquire(tried, wait, deadline):
    """Take a free slot on the fastest healthy server not tried yet (None if there is none)."""
    with COND:
        while True:
            left = [m for m in POOL if m not in tried]
            if not left:
                return None
            now = time.time()
            free = [m for m in left if m.busy < SLOTS and m.until <= now]
            if free:
                m = min(free, key=lambda x: x.ms)
                m.busy += 1
                return m
            if not wait or now > deadline:
                return None
            COND.wait(0.25)


def ask(m, q):
    t0 = time.time()
    try:
        body = fetch(m.url, urllib.parse.urlencode({"data": q}).encode(), timeout=45)
        d = json.loads(body)  # rejects HTML error pages
        remark = str(d.get("remark", "")) if isinstance(d, dict) else ""
        if "error" in remark.lower() or "timed out" in remark.lower():
            raise RuntimeError("server busy: " + remark[:60])
        with COND:
            m.ms = m.ms * 0.6 + (time.time() - t0) * 1000 * 0.4
            m.fail = 0
        return slim(d)
    except Exception:
        with COND:
            m.fail += 1
            m.until = time.time() + min(20, 2.5 * 2 ** m.fail)
            m.ms += 3000
        raise
    finally:
        with COND:
            m.busy -= 1
            COND.notify_all()


def overpass(q):
    results, tried, errs = queue.Queue(), set(), []
    t_start = time.time()
    deadline = t_start + 120

    def launch(wait):
        m = acquire(tried, wait, deadline)
        if m is None:
            return False
        tried.add(m)

        def work():
            try:
                results.put((m, ask(m, q), None))
            except Exception as e:
                results.put((m, None, e))
        threading.Thread(target=work, daemon=True).start()
        return True

    live = 1 if launch(True) else 0
    hedged = False
    while live:
        try:
            m, body, err = results.get(timeout=0.5)
        except queue.Empty:
            if time.time() > deadline:
                break
            if not hedged and time.time() - t_start > HEDGE:
                hedged = True
                if launch(False):  # a second server, only if one is free right now
                    live += 1
                    print("slow answer, also asking another server", flush=True)
            continue
        live -= 1
        if body is not None:
            print("map data from %s in %.1fs (%d KB)" % (m.host, time.time() - t_start, len(body) // 1024), flush=True)
            return body
        errs.append("%s: %s" % (m.host, err))
        print("mirror failed:", errs[-1], flush=True)
        if launch(True):
            live += 1
    raise RuntimeError("; ".join(errs) or "no map server answered in time")


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=HERE, **k)

    def log_message(self, fmt, *args):  # keep the terminal quiet: only problems
        line = fmt % args
        if not any(f'" {c}' in line for c in ("200", "304")):
            print(line, flush=True)

    def end_headers(self):
        if self.path in ("/", "/index.html"):
            self.send_header("Cache-Control", "no-cache")  # always pick up edits to the page
        super().end_headers()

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
            self.reply(200, cached("o2" + q, lambda: overpass(q)))
        except DROPPED:
            pass
        except Exception as e:
            self.reply(502, json.dumps({"error": str(e)}).encode())

    def do_GET(self):
        if self.path.startswith("/api/geocode"):
            try:
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                q = qs.get("q", [""])[0]
                limit = max(1, min(10, int(qs.get("limit", ["1"])[0] or 1)))
                params = {"format": "json", "limit": limit, "q": q}
                vb = qs.get("viewbox", [""])[0]
                if vb:  # rank results near the map view first (still allows results elsewhere)
                    params["viewbox"] = vb
                url = NOMINATIM + "?" + urllib.parse.urlencode(params)

                def run():
                    body = fetch(url, timeout=20)
                    json.loads(body)
                    return body
                return self.reply(200, cached("g%d:%s:%s" % (limit, q.lower(), vb), run))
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
    print("Longrun is running at http://localhost:%d (in a Codespace: Ports tab, globe icon)." % port, flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
