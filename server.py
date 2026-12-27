#!/usr/bin/env python3
"""Longrun dev server. Serves index.html and acts as a caching proxy for
OpenStreetMap's Overpass (map data) and Nominatim (place search) services.

Run:  python3 server.py [port]      then open the forwarded port in a normal browser tab.

Made for your own computer, not for the internet. Only this computer can reach it, unless you start it with
LONGRUN_HOST=0.0.0.0 (for example to try the page on a phone on the same Wi-Fi). It never hands out hidden files, only
passes on the kinds of request the page makes, and limits how many, how big, and how much is kept.

Why it is fast:
- Public Overpass servers spend most of their time queueing a request, not sending data. Each server
  allows about 2 requests at a time per visitor, so requests are spread across several servers at once,
  the fastest-answering server is tried first, and a slow request is also started on a second server
  (whichever answers first wins).
- Every answer is trimmed to the fields the page uses and saved in .cache/ (repeat searches are instant).
- The same request is never sent twice at the same time (for example after a page reload).

Lines starting with "mirror failed" just mean one public server was busy; it moves on to the next.
"""
import collections, errno, gzip, hashlib, io, json, math, os, queue, re, sys, threading, time, urllib.parse, urllib.request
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
HOST = os.environ.get("LONGRUN_HOST", "127.0.0.1")     # only this computer. 0.0.0.0: everyone on the network
MAX_BODY = 20000                                       # bytes in one map request (the page sends under 2,000)
MAX_ANSWER = 60 * 1024 * 1024                          # bytes read from a map server for one request
MAX_CACHE = 400 * 1024 * 1024                          # bytes kept in .cache; the oldest answers go first
RATE = {"map": 240, "place": 60}                       # requests a minute from one address
_N = r"(-?[0-9]{1,3}\.[0-9]{1,7})"
BOX = re.compile(r"\(%s,%s,%s,%s\)" % (_N, _N, _N, _N))
QUERY = re.compile((r'\[out:json\]\[timeout:25\];\((?:way\[highway=[a-z_]{1,20}\](?:\[footway!=[a-z]{1,20}\]){0,3}BB;){1,20}\)->\.w;'
                    r'\.w out body qt;node\(w\.w\);out skel qt;\(node\[amenity~"\^\(drinking_water\|toilets\|water_point\)\$"\]BB;'
                    r'node\[drinking_water=yes\]BB;way\[amenity=toilets\]BB;\);out body center qt;')  # the same as qCell in index.html
                   .replace("BB", BOX.pattern.replace("(-?", "(?:-?")))
WAITING = threading.BoundedSemaphore(60)               # map and place requests worked on at once
SEEN = {}


class Mirror:
    def __init__(self, url, ms):
        self.url, self.host = url, urllib.parse.urlparse(url).netloc
        self.busy, self.fail, self.until, self.ms = 0, 0, 0.0, ms


POOL = [Mirror(u.strip(), 5000 + i * 4000) for i, u in enumerate(OVERPASS) if u.strip()]
COND = threading.Condition()


def fetch(url, data=None, timeout=20):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read(MAX_ANSWER + 1)
        if r.headers.get("Content-Encoding") == "gzip":
            body = gzip.GzipFile(fileobj=io.BytesIO(body)).read(MAX_ANSWER + 1)
        if len(body) > MAX_ANSWER:
            raise RuntimeError("the answer is too big")
        return body


class Refused(Exception):
    """A request this server doesn't pass on: (status, message for the page)."""


def allow(kind, who):
    """Count a request; refuse when one address asks too often."""
    now = time.time()
    with LOCK:
        if len(SEEN) > 5000:
            SEEN.clear()
        q = SEEN.setdefault((kind, who), collections.deque())
        while q and q[0] < now - 60:
            q.popleft()
        if len(q) >= RATE[kind]:
            raise Refused(429, "Too many requests. Try again in a minute.")
        q.append(now)


def check_query(q):
    """Only the kind of map request the page makes: paths, water and bathrooms in small boxes."""
    if not QUERY.fullmatch(q):
        raise Refused(400, "That isn't a map request this server knows.")
    for box in BOX.findall(q):
        s, w, n, e = map(float, box)
        if not (-90 <= s < n <= 90 and -180 <= w < e <= 180 and n - s <= 0.5 and e - w <= 2):
            raise Refused(400, "That area is too big.")
    return q


def check_viewbox(v):
    p = v.split(",")
    try:
        ok = len(p) == 4 and all(math.isfinite(float(x)) and abs(float(x)) <= 1000 and len(x) < 20 for x in p)
    except ValueError:
        ok = False
    if not ok:
        raise Refused(400, "That map view isn't right.")
    return v


def prune():
    """Keep the cache folder under its limit."""
    files = []
    for f in os.scandir(CACHE):
        try:
            if f.name.endswith(".json"):
                s = f.stat()
                files.append((s.st_mtime, s.st_size, f.path))
        except OSError:
            pass
    total = sum(f[1] for f in files)
    for _, size, path in sorted(files):
        if total <= MAX_CACHE:
            break
        try:
            os.remove(path)
            total -= size
        except OSError:
            pass


KEEP_WAY = ("highway", "name", "access", "foot", "footway", "amenity", "drinking_water", "surface", "tracktype")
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
        part = "%s.%d.part" % (path, threading.get_ident())
        with open(part, "wb") as f:
            f.write(body)
        os.replace(part, path)  # never half a file, even if the server is stopped here
        prune()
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
    timeout = 30  # seconds to wait for a browser that stops sending
    def __init__(self, *a, **k):
        super().__init__(*a, directory=HERE, **k)

    def log_message(self, fmt, *args):  # keep the terminal quiet: only problems
        line = fmt % args
        if not any(f'" {c}' in line for c in ("200", "304")):
            print(line, flush=True)

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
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

    def send_head(self):
        """The page's own files. Never hidden ones (.git, .cache, .claude) and never a list of what is in a folder."""
        path = os.path.realpath(self.translate_path(self.path))
        parts = os.path.relpath(path, os.path.realpath(HERE)).split(os.sep)
        if any(p.startswith(".") and p != "." for p in parts) or "__pycache__" in parts or (path != os.path.realpath(HERE) and os.path.isdir(path)):
            self.send_error(404)
            return None
        return super().send_head()

    def api(self, kind, work):
        """Run one map or place request within the limits. What went wrong is printed here, not sent to the browser."""
        try:
            allow(kind, self.client_address[0])
            if not WAITING.acquire(blocking=False):
                raise Refused(503, "Busy right now. Try again in a moment.")
            try:
                body = work()
            finally:
                WAITING.release()
            self.reply(200, body)
        except DROPPED:
            pass
        except Refused as e:
            self.close_connection = True  # the rest of what was sent is not read
            self.reply(e.args[0], json.dumps({"error": e.args[1]}).encode())
        except Exception as e:
            print("%s request failed: %s" % (kind, e), flush=True)
            self.reply(502, json.dumps({"error": "The map service didn't answer."}).encode())

    def do_POST(self):
        if self.path != "/api/overpass":
            return self.send_error(404)

        def work():
            size = self.headers.get("Content-Length", "")
            if not re.fullmatch(r"[0-9]{1,9}", size):
                raise Refused(411, "The size of the request is missing.")
            if int(size) > MAX_BODY:
                raise Refused(413, "That request is too big.")
            try:
                q = check_query(self.rfile.read(int(size)).decode())
            except UnicodeDecodeError:
                raise Refused(400, "That isn't a map request this server knows.")
            return cached("o3" + q, lambda: overpass(q))
        self.api("map", work)

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        if url.path == "/api/geocode":
            def work():
                qs = urllib.parse.parse_qs(url.query)
                q = qs.get("q", [""])[0].strip()
                limit = qs.get("limit", ["1"])[0]
                if not q or len(q) > 200:
                    raise Refused(400, "Search for something shorter.")
                limit = max(1, min(10, int(limit))) if re.fullmatch(r"[0-9]{1,3}", limit) else 1
                params = {"format": "json", "limit": limit, "q": q}
                vb = qs.get("viewbox", [""])[0]
                if vb:  # rank results near the map view first (still allows results elsewhere)
                    params["viewbox"] = check_viewbox(vb)

                def run():
                    body = fetch(NOMINATIM + "?" + urllib.parse.urlencode(params), timeout=20)
                    json.loads(body)
                    return body
                return cached("g%d:%s:%s" % (limit, q.lower(), vb), run)
            return self.api("place", work)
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
            srv = Server((HOST, port), Handler)
            break
        except OSError as e:
            if e.errno != errno.EADDRINUSE:
                raise
            print("Port %d is busy (is an old server still running?), trying %d..." % (port, port + 1), flush=True)
    else:
        sys.exit("No free port found between %d and %d. Stop the old server with Ctrl+C and retry." % (start, start + 10))
    print("Longrun is running at http://localhost:%d (in a Codespace: Ports tab, globe icon)." % port, flush=True)
    if HOST not in ("127.0.0.1", "localhost", "::1"):
        print("Everyone on this network can open it too (LONGRUN_HOST=%s)." % HOST, flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
