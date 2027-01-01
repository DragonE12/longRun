"""Shared by the tests: a web server for the project, and a browser page that can't touch anything real.

Map pieces come from the internet the first time and from tests/.recorded after that, so later runs are fast and always see the
same map (python3 tests/run.py --fresh gets new ones). Nothing is ever sent to the account database, the counts, OpenStreetMap or
Cloudflare, and nothing makes a sound."""
import contextlib, functools, hashlib, http.server, json, os, sys, threading
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); REC = os.path.join(HERE, '.recorded')
PLACES = {'park': '47.68000,-122.33500', 'city': '40.78120,-73.96650', 'suburb': '37.25200,-121.80000', 'hills': '40.01500,-105.29500'}
READY = "typeof G!=='undefined'&&G&&!active&&routes.length>0"
QUIET = """speechSynthesis.speak=()=>{};HTMLMediaElement.prototype.play=async()=>{};if(window.AudioContext)AudioContext.prototype.createBufferSource=()=>({connect(){},start(){},stop(){},buffer:null});
try{localStorage.setItem('lr:how','1')}catch(e){}"""

def link(place='park', miles=5, more=''): return f"ll={PLACES.get(place, place)}&m=dist&t=45&d={miles}&p=9&u=mi&st=0{more}"

@contextlib.contextmanager
def site():
    class H(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
    s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(H, directory=ROOT)); s.daemon_threads = True
    s.handle_error = lambda *a: None  # the browser hung up: normal
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try: yield f'http://localhost:{s.server_address[1]}/'
    finally: s.shutdown()

def outside(route, change=None):
    """Every request that leaves the project ends up here."""
    r = route.request; u = r.url
    if u.startswith(('http://localhost', 'blob:', 'data:')): return route.fallback()
    if r.method != 'GET' or any(x in u for x in ('supabase', 'cloudflareinsights', 'open-meteo', 'google', 'jsdelivr', 'sanjoseca.gov', 'data.sf.gov', 'cityofnewyork')): return route.abort()
    f = os.path.join(REC, hashlib.sha256(u.encode()).hexdigest())
    try:
        if not os.path.exists(f):
            a = route.fetch(timeout=30000)
            if a.status != 200: return route.fulfill(response=a)
            os.makedirs(REC, exist_ok=True); part = f'{f}.{os.getpid()}.{threading.get_ident()}'
            with open(part, 'wb') as o: o.write(json.dumps(a.headers.get('content-type', '')).encode() + b'\n' + a.body())
            os.replace(part, f)
        kind, body = open(f, 'rb').read().split(b'\n', 1)
        route.fulfill(status=200, body=change(body) if change else body, headers={'content-type': json.loads(kind), 'access-control-allow-origin': '*'})
    except Exception:
        with contextlib.suppress(Exception): route.abort()

@contextlib.contextmanager
def browser(name='chromium'):
    with sync_playwright() as pw:
        b = getattr(pw, name).launch()
        try: yield b
        finally: b.close()

@contextlib.contextmanager
def page(b, base, hash='', phone=False, size=None, init='', change=None, worker=False, wait=True):
    w, h = size or ((390, 844) if phone else (1280, 860))
    c = b.new_context(viewport=dict(width=w, height=h), is_mobile=phone, has_touch=phone, timezone_id='America/Los_Angeles', accept_downloads=True,
                      service_workers='allow' if worker else 'block', geolocation=dict(latitude=47.68, longitude=-122.335), permissions=['geolocation'])
    c.route('**/*', lambda r: outside(r, change)); c.add_init_script(QUIET + init); p = c.new_page(); p.errors = []
    p.on('pageerror', lambda e: p.errors.append(str(e))); p.goto(base + ('#' + hash if hash else ''))
    if wait: ready(p)
    try:
        yield p
        assert not p.errors, f'errors on the page: {p.errors[:3]}'
    finally: c.close()

def ready(p, ms=60000): p.wait_for_function(READY, timeout=ms); p.wait_for_timeout(500)

def main(space):
    """Run every test_ function in a file (or only those whose name has a given word). Exit code 1 if any failed."""
    import time, traceback
    want = sys.argv[1:]; bad = 0
    for n, f in [(n, f) for n, f in space.items() if n.startswith('test_') and (not want or any(w in n for w in want))]:
        t = time.time(); name = (f.__doc__ or n).strip().split('\n')[0]
        try: more = f(); print(f'ok    {name}{" (" + more + ")" if more else ""}  {time.time() - t:.1f}s', flush=True)
        except Exception as e:
            bad += 1; print(f'FAIL  {name}\n      {type(e).__name__}: {str(e)[:700]}', flush=True)
            if not isinstance(e, AssertionError): traceback.print_exc(limit=-2)
    sys.exit(1 if bad else 0)
