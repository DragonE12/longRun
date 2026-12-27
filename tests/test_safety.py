"""Text from outside can't become part of the page, and the helper server only does its job."""
import json, os, re, socket, subprocess, sys, time, urllib.error, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit import ROOT, browser, link, main, page, ready, site
BAD = '"><img id=pwn src=x onerror=window.PWN=1>\'<b id=pwn>'
CLEAN = "!window.PWN&&!document.querySelector('#pwn,[onerror]')"

def test_map_names():
    """hostile trail names in the map are shown as plain text"""
    evil = b'"><b id=pwn></b>'; hits = []
    def change(body):
        if b'Green Lake Trail' in body: hits.append(1)
        return body.replace(b'Green Lake Trail', evil)
    with site() as u, browser() as b, page(b, u, link(), phone=True, change=change) as p:
        J = p.evaluate; assert hits and J("G.groups.some(g=>g.name&&g.name.includes('id=pwn'))"), 'the test never put a bad name on the map'
        for step in ("0", "CMP=true;list()", "toggleSave(routes[0]);savedList()", "pick(G.groups.find(g=>g.name&&g.name.includes('pwn')),null,true,true)", "takeRoute(0)", "S.mute=true;runStart(routes[0]);runDraw()", "runEnd(false)", "howTo()", "mapWords()"):
            try: J(f"{{{step}}}")
            except Exception as e: assert 'not defined' not in str(e), e
            p.wait_for_timeout(120); assert J(CLEAN), 'a trail name became part of the page after: ' + step

def test_other_text():
    """hostile places, reviews, saved routes, profiles and links are shown as plain text"""
    with site() as u, browser() as b, page(b, u, link()) as p:
        J = p.evaluate; ok = lambda w: (p.wait_for_timeout(150), J(CLEAN) or (_ for _ in ()).throw(AssertionError(w + ' became part of the page')))
        J("t=>{sugs=[{name:t,sub:t,kind:t,lat:1,lon:1}];drawSug()}", BAD); ok('a place suggestion'); J("hideSug()")
        J("t=>{C.label=t;refresh()}", BAD); ok('a place name')
        J("""t=>{rpc=async f=>f==='trail_posts'?{count:1,avg:5,reviews:[{id:t,stars:5,body:t,author:t,avatar:'https://lh3.googleusercontent.com/"onerror=x',at:'2026-12-01',mine:false}],photos:[]}:f==='trail_queue'?{photos:[{id:t,path:t,author:t,trail_name:t,url:t}],reviews:[{id:t,stars:4,body:t,author:t,trail_name:t,reports:2}]}:null;
            photoUrls=async()=>{};user={id:'x',email:t,user_metadata:{full_name:t,avatar_url:'javascript:1'}};POSTS.clear();pick(G.groups.find(g=>g.name),null,true,true);loadPosts(selT,true);loadQueue();P={name:t,pic:t};acctBtn();openSet()}""", BAD)
        p.wait_for_timeout(500); assert J("document.querySelectorAll('#comm [data-av]').length>0&&document.querySelectorAll('.mq').length>1"), 'no reviews were drawn'; ok('a review or profile'); J("$('settings').close();user=null")
        row = dict(h=link() + '&x=1', name=BAD, place=BAD, dist=BAD, kind=BAD, laps=BAD, nw=BAD, nt=BAD, cl=BAD, at=BAD)
        import base64
        J("t=>takeSaved(t)", 'j' + base64.urlsafe_b64encode(json.dumps([row]).encode()).decode().rstrip('=')); p.wait_for_timeout(300); assert J("SV.all().length") == 1; ok('a saved route from a link')
        J("t=>{RL.put([{t:Date.now(),d:3,s:1800,n:t}]);runList();drawHist()}", BAD); ok('a past run')
    with site() as u, browser() as b, page(b, u, link(more='&r=%22%3E%3Cb%20id%3Dpwn%3E&s=%3Cb%3E,1').replace('u=mi', 'u=%3Cb%20id%3Dpwn%3E')) as p: assert p.evaluate(CLEAN) and p.evaluate("S.units") == 'mi'

def test_written_safely():
    """every value put into a tag's attribute is inside quotes, and no secret key is in the project"""
    t = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read(); assert not re.findall(r"<[a-z][^<>`]{0,80} [a-z-]+=\$\{", t) and not re.findall(r"<[a-z][^<>`]{0,80} [a-z-]+='\$\{", t)
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if not x.startswith('.') and x != '__pycache__']
        for f in files:
            if f.endswith(('.html', '.js', '.py', '.sql', '.md', '.txt')): assert not re.search(r'sb_secret_[A-Za-z0-9]|service_role["\s:=]+ey|BEGIN [A-Z ]*PRIVATE KEY', open(os.path.join(d, f), encoding='utf-8').read()), f

def test_server():
    """server.py: only this computer, no hidden files, and limits on what it passes on"""
    with socket.socket() as s: s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]
    env = dict(os.environ, LONGRUN_OVERPASS='http://127.0.0.1:9/x', LONGRUN_NOMINATIM='http://127.0.0.1:9/x'); env.pop('LONGRUN_HOST', None)
    pr = subprocess.Popen([sys.executable, os.path.join(ROOT, 'server.py'), str(port)], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    def ask(path, data=None):
        try:
            with urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=data), timeout=20) as r: return r.status, r.read()
        except urllib.error.HTTPError as e: return e.code, e.read()
    try:
        for _ in range(50):
            try: ask('/'); break
            except OSError: time.sleep(.1)
        assert ask('/')[0] == 200 and ask('/voice/b.bin')[0] == 200
        for f in ('/.git/config', '/%2egit/config', '/.gitignore', '/voice/../.git/HEAD', '/tests/.recorded/', '/voice/', '/supabase/', '/.cache/'): assert ask(f)[0] == 404, f + ' was handed out'
        sys.path.insert(0, ROOT); import server
        q = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read(); assert '[out:json][timeout:25];(' in q
        with site() as u, browser() as b, page(b, u, wait=False) as p: good = p.evaluate("[qCell(bx(2622,5715)),qCell(bx(15000,9000)),qCell(bx(8191,8192))]")
        for g in good: assert server.check_query(g) == g, 'the page\'s own request was refused'
        for bad in ('[out:json];node(1);out;', good[0] + 'node(1);out;', re.sub(r'\([-0-9.,]+\)', '(10.00000,10.00000,50.00000,50.00000)', good[0]), good[0].replace('path', 'path"][x="')): assert ask('/api/overpass', bad.encode())[0] == 400, bad[:60]
        assert ask('/api/overpass', b'x' * 30000)[0] == 413 and ask('/api/geocode?q=')[0] == 400 and ask('/api/geocode?q=a&viewbox=1,2,x,4')[0] == 400
        code, body = ask('/api/geocode?q=park'); assert code == 502 and b'127.0.0.1' not in body, 'inside details were sent out'
        assert 429 in [ask('/api/geocode?q=')[0] for _ in range(70)], 'no limit on how many'
        ip = [a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET) if not a[4][0].startswith('127.')] if True else []
        for a in ip:
            with socket.socket() as s: s.settimeout(1); assert s.connect_ex((a, port)) != 0, 'other computers can reach it'
    finally: pr.terminate(); pr.wait(5)

if __name__ == '__main__': main(globals())
