"""The numbers, and the things people do most, in a real browser."""
import math, os, sys, xml.etree.ElementTree as ET
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit import PLACES, READY, browser, link, main, page, ready, site

def miles(a, b):
    la, lb = math.radians(a[0]), math.radians(b[0]); x = math.sin((lb - la) / 2) ** 2 + math.cos(la) * math.cos(lb) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2
    return 2 * 3958.8 * math.asin(math.sqrt(x))
def length(pts): return sum(miles(a, b) for a, b in zip(pts, pts[1:]))
ALL = "routes.map(r=>({d:r.dist,kind:r.kind,laps:r.laps,pts:r.pts,nw:r.nw,nt:r.nt,maxW:r.maxW,anyW:r.anyW,trail:r.trail,sf:surfOf(r),stops:r.stops.map(s=>({k:s.k,p:s.p,at:s.at})),key:keyOf(r)}))"

def test_words():
    """distances, times, paces and difficulty are worked out right"""
    with site() as u, browser() as b, page(b, u, link()) as p:
        J = p.evaluate
        assert abs(J("hav([0,0],[0,1])") - 69.1) < .15 and J("hav([47,-122],[47,-122])") == 0
        assert [J(f"fmt({m})") for m in (45, 60, 95, 119.6)] == ['45 min', '1 h', '1 h 35 min', '2 h']
        assert J("(()=>{const u=S.units,o=[];for(const x of ['mi','km']){S.units=x;o.push(fd(5),elevU(100))}S.units=u;return o})()") == ['5.0 mi', '100 ft', '8.0 km', '30 m']
        assert J("[clock(59),clock(605),clock(3725)]") == ['0:59', '10:05', '1:02:05']
        lv = lambda d, g: J(f"level({{dist:{d},el:{{gain:{g}}},path:[]}})")
        assert [lv(3, 50), lv(3, 300), lv(6, 200), lv(10.4, 20), lv(10.4, 300), lv(13, 100)] == [0, 1, 1, 1, 2, 2]

def test_routes():
    """routes add up: length, start and finish, stops, longest dry stretch (park, city, suburb, hills)"""
    seen = 0
    with site() as u, browser() as b:
        for place in PLACES:
            for m in (3, 7):
                with page(b, u, link(place, m), wait=False) as p:
                    p.wait_for_function("typeof G!=='undefined'&&G&&!active&&(routes.length||why)", timeout=60000); p.wait_for_timeout(400)
                    for r in p.evaluate(ALL):
                        seen += 1; w = f'{place} {m} mi: '
                        assert abs(length(r['pts']) - r['d']) < .02 * r['d'] + .01, w + f"says {r['d']:.2f}, the line is {length(r['pts']):.2f}"
                        assert miles(r['pts'][0], r['pts'][-1]) < .01, w + 'does not end where it starts'
                        assert abs(r['d'] - m) <= max(.3, m * .25), w + f"{r['d']:.2f} mi is far from what was asked"
                        at = [0]; [at.append(at[-1] + miles(x, y)) for x, y in zip(r['pts'], r['pts'][1:])]
                        for s in r['stops']:
                            near = min(miles(s['p'], q) for q, t in zip(r['pts'], at) if abs(t - s['at']) < .12)
                            assert near < .06, w + f"a stop at {s['at']:.2f} mi is {near:.2f} mi from the route there"
                        water = sorted(s['at'] for s in r['stops'] if s['k'] == 'w'); assert bool(water) == bool(r['nw']), w + 'water count'
                        if water:
                            gaps = [y - x for x, y in zip([0] + water, water + [r['d']])]; assert abs(max(gaps) - r['maxW']) < .05, w + f"dry stretch {r['maxW']:.2f}, worked out {max(gaps):.2f}"
                        if r['sf']: assert abs(sum(r['sf']) - 1) < .02, w + 'surface does not add up'
    assert seen >= 15, f'only {seen} routes to check'; return f'{seen} routes'

def test_links():
    """a link opens the same route, and hiding the start really hides it"""
    n = 0
    with site() as u, browser() as b:
        for place in ('park', 'city'):
            with page(b, u, link(place)) as p:
                for i in range(p.evaluate("routes.length")):
                    a, home, full, hid = p.evaluate("i=>{const r=routes[i],h=hideStart(r);return [r.dist,G.P[start],shareUrl(r),h&&shareUrl(r,h)]}", i)
                    with page(b, u, full.split('#')[1]) as q: assert abs(q.evaluate("routes[0].dist") - a) < .01 and miles(q.evaluate("G.P[start]"), home) < .01, 'a plain link changed the route'
                    if not hid: continue
                    n += 1; assert f'{home[0]:.5f}' not in hid or f'{home[1]:.5f}' not in hid, 'the hidden start is in the link'
                    with page(b, u, hid.split('#')[1]) as q:
                        far = miles(q.evaluate("G.P[start]"), home); assert far > .05, f'the hidden link starts {far:.2f} mi from the real start'
                        assert 'shared route' in q.evaluate("$('msg').textContent"), 'the hidden link did not open its route'
    assert n >= 3; return f'{n} hidden'

def test_compare():
    """Compare says the same as each route's own details"""
    with site() as u, browser() as b, page(b, u, link('suburb', 6)) as p:
        p.wait_for_function("routes.every(r=>r.el)", timeout=30000); p.click('#cmpb'); n = p.evaluate("routes.length"); assert n > 1
        rows = p.evaluate("Object.fromEntries([...document.querySelectorAll('#cmp tbody tr')].map(t=>[t.querySelector('th').firstChild.textContent,[...t.querySelectorAll('td')].map(d=>[...d.childNodes].map(x=>x.textContent)[0].trim())]))")
        for i in range(n):
            p.click(f'#cmp{i}'); p.wait_for_timeout(250); d = p.evaluate("Object.fromEntries([...document.querySelectorAll('#detail .stats div')].map(x=>[x.children[0].textContent,x.children[1].textContent]))")
            for k in ('Time', 'Distance', 'Climb'): assert rows[k][i] == d[k], f'{k}: compare {rows[k][i]}, details {d[k]}'
            for k in ('Water stops', 'Bathrooms'): assert (rows[k][i] if rows[k][i] != 'None' else '0') == d[k], k
            assert rows['Longest stretch without water'][i] in (d['Dry stretch'], 'Whole run')
            assert p.evaluate("$('ddif').textContent").startswith(rows['Difficulty'][i])

def test_hard():
    """How hard: the filter keeps its word or says why not, and counts hills and dirt"""
    with site() as u, browser() as b, page(b, u, link('hills', 6)) as p:
        J = p.evaluate; pave = J("[0,1].map(d=>effort({dist:6,el:{gain:528,st:0},path:[[{sf:d+1,len:6}]]}))"); assert abs(pave[0] - 7) < .01 and abs(pave[1] - 7.6) < .01, pave
        assert J("level({dist:3,el:{gain:100,st:.1},path:[]})") == 1, 'a steep short run was called easy'
        for lv in (0, 1, 2):
            p.select_option('#lvl', str(lv)); p.wait_for_timeout(700); ready(p); got = J("[near,routes.map(level)]")
            assert got[0] or all(x == lv for x in got[1]), f'asked for {lv}, got {got}'
            if got[0]: assert 'route here is' in p.inner_text('#list .hint')
        p.click('#fx-l'); p.wait_for_timeout(700); ready(p); assert J("S.dist") > 10
        p.select_option('#lvl', '-1'); p.evaluate("S.dist=6;renderInputs();schedRoutes()"); p.wait_for_timeout(700); ready(p); f = {}
        for k in ('easy', 'hard'): p.select_option('#pref', k); p.wait_for_timeout(700); ready(p); f[k] = J("routes.map(r=>effort(r)/r.dist)")
        assert f['easy'] == sorted(f['easy']) and f['hard'] == sorted(f['hard'], reverse=True) and f['easy'][0] < f['hard'][0]

def test_daylight():
    """the daylight warning fits the place and the time someone leaves"""
    import datetime as dt
    utc = lambda *a: int(dt.datetime(*a, tzinfo=dt.timezone.utc).timestamp()); sea, syd, tro = [47.68, -122.33], [-33.87, 151.21], [69.65, 18.96]
    with site() as u, browser() as b, page(b, u, link()) as p:
        say = lambda pl, t, mins=45: p.evaluate("([p,s,e])=>dayTxt(p,s,e,t=>new Date(t*1000).toISOString().slice(11,16))", [pl, t, t + mins * 60])
        # published times: Seattle, June 21, 2027: up 12:11, down 04:11 the next day (UTC). December 21: up 15:55, down 00:20
        for t, h in ((utc(2027, 6, 21, 12, 11), .4), (utc(2027, 6, 22, 4, 11), .4), (utc(2026, 12, 21, 15, 55), .4), (utc(2026, 12, 22, 0, 20), .4)): assert abs(p.evaluate("([p,t])=>sunAt(p,t)", [sea, t]) + .83) < h
        noon, dusk, night, dawn = utc(2026, 12, 21, 20), utc(2026, 12, 21, 23, 50), utc(2026, 12, 22, 8), utc(2026, 12, 21, 15, 35)
        assert say(sea, noon) == '' and 'The sun sets at 00:2' in say(sea, dusk) and 'dark there' in say(sea, night) and 'before sunrise' in say(sea, dawn)
        assert say(syd, dusk) == '' and 'dark there' in say(syd, utc(2026, 12, 21, 14)), 'the warning ignored the place'
        assert 'dark by then' in say(sea, noon, 300) and say(sea, noon, 60) == '', 'the warning ignored how long the run takes'
        assert 'twilight' in say(tro, utc(2026, 12, 21, 11)) and say(tro, utc(2027, 6, 21, 23)) == ''

def test_steps():
    """directions say how far to each step, and the elevation figures fit the route"""
    with site() as u, browser() as b, page(b, u, link('hills', 6)) as p:
        p.wait_for_function("routes[sel].el", timeout=30000); p.wait_for_timeout(400); J = p.evaluate; e = J("(()=>{const e=routes[sel].el;return [elevU(e.hi),elevU(e.lo),elevU(e.gain)]})()")
        assert p.locator('.es3 b').all_inner_texts() == e, 'elevation figures'; n = J("CUES.length"); assert p.locator('.tl .in').count() == n - 1
        assert J("CUES.every((c,i)=>!i||c.at>=CUES[i-1].at-.03)") and p.locator('.tl .in').nth(0).text_content() == J("(d=>d<.015?'Right there':'In '+gapU(d))(CUES[1].at)")

def test_one_step():
    """choosing a direction, without GPS: the list, the card and the map agree, also with Previous, Next and the keyboard"""
    with site() as u, browser() as b, page(b, u, link(), phone=True) as p:
        J = p.evaluate; n = J("CUES.length")
        def same(i):
            p.wait_for_timeout(450); assert J("STEP.i") == i and J("[...document.querySelectorAll('.tl li')].findIndex(l=>l.classList.contains('on'))") == i and p.locator('.tl [aria-current=step]').count() == 1
            assert f'Step {i + 1} of {n}' in p.inner_text('#spt'); x, y, w, h, top = J("(()=>{const q=spotAt(STEP.r,CUES[STEP.i].at),s=sc(),c=$('step');return [(mx(q[1])-V.x)*s+W/2,(my(q[0])-V.y)*s+H/2,W,H,c.offsetTop+c.offsetHeight]})()"); assert 0 < x < w and top < y < h, 'the card covers the spot, or it is off the map'
            li, m, go = J("['.tl li.on','.mapcol','#go'].map(q=>{const r=document.querySelector(q).getBoundingClientRect();return [r.top,r.bottom]})"); assert li[0] >= m[1] - 1 and li[1] <= go[0] + 1, 'the step is hidden on the list'
        p.locator('[data-st="1"]').click(); same(1); p.click('#snx'); same(2); p.click('#spv'); p.click('#spv'); same(0); assert p.is_disabled('#spv')
        for _ in range(n - 1): p.click('#snx')
        same(n - 1); assert p.is_disabled('#snx'); p.keyboard.press('ArrowLeft'); same(n - 2)
        k, got = J("(()=>{const i=CUES.findIndex((e,i)=>isTurn(e)&&i>2);goStep(i-1);land(true);const e=CUES[i],q=spotAt(STEP.r,e.at);V.x=mx(q[1]);V.y=my(q[0]);onClick(W/2,H/2,true);return [CUES.findIndex(c=>isTurn(c)&&c.at===CUES[STEP.i].at),STEP.i]})()"); assert k == got, 'tapping a turn on the map'
        p.click('#spx'); p.wait_for_timeout(300); assert p.is_hidden('#step') and J("STEP") is None and p.locator('.tl li.on').count() == 0 and J("RUN") is None

def test_step_stretch():
    """a chosen direction lights up its stretch of the route: what's behind is muted, what's ahead isn't, also where a path is run twice"""
    with site() as u, browser() as b, page(b, u, link('hills', 6), phone=True) as p:
        J = p.evaluate; assert J("routes.some(r=>r.kind==='ob')")
        for want in ("r.kind==='ob'", "r.kind==='loop'"):
            J("w=>{const i=routes.findIndex(r=>eval(w));if(i!==sel)takeRoute(i);land(true)}", want); p.wait_for_timeout(300)
            for i in J("[...new Set([1,2,CUES.length>>1,CUES.length-3,CUES.length-1])]"):
                bad = J("""i=>{goStep(i);land(true);const r=STEP.r,[a,b]=stepWay(r,CUES,i),out=[],s=sc(),far=V.z===15.5;V.z=Math.max(V.z,14);paint();
                  if(Math.abs(b-a-Math.max(0,CUES[i].at-CUES[i-1].at))>1e-9||stepGap(CUES,i)!==(b-a<.015?'Right there':'In '+gapU(b-a)))out.push('not as long as the card says');
                  const at=d=>{const q=spotAt(r,d);return [(mx(q[1])-V.x)*sc()+W/2,(my(q[0])-V.y)*sc()+H/2]},top=$('step').offsetTop+$('step').offsetHeight;
                  if(!far)for(const d of [a,(a+b)/2,b]){const [x,y]=at(d);if(x<0||x>W||y<top||y>H)out.push('part of the stretch is out of view')}
                  /* which colors each part gets, from the pieces the map draws */const R=cutRuns(r,a),mid=k=>(r.pd[k]+r.pd[k+1])/2;
                  for(const l of R)for(let k=l.i;k<l.e;k++){const p=spotAt(r,mid(k));let last=0;for(let j=0;j<r.pd.length-1;j++)if(hav(spotAt(r,mid(j)),p)<1e-6&&Math.abs(r.pd[j+1]-r.pd[j]-(r.pd[k+1]-r.pd[k]))<1e-6)last=r.pd[j];if(l.ps!==last<a-1e-6){out.push('wrong part muted at '+mid(k));break}}
                  if(R.reduce((n,l)=>n+l.e-l.i,0)!==lineOf(r).runs.reduce((n,l)=>n+l.e-l.i,0))out.push('part of the line is missing');return out}""", i)
                assert not bad, (want, i, bad[:3])
        got = J("""()=>{const L=[],o=ctx.stroke;ctx.stroke=function(...a){L.push(ctx.strokeStyle);return o.apply(ctx,a)};const n=()=>{L.length=0;paint();return ['past','line','now'].map(k=>L.includes(MC[k]))},r=[];
          goStep(CUES.length>>1);land(true);r.push(n());stepOff();land(true);r.push(n());return r}"""); assert got == [[True, True, True], [False, True, False]], got
        J("S.mute=true;runStart(routes[sel]);RUN.pos=RUN.r.pts[0];RUN.fix=1;RUN.gt=Date.now();runDraw();runLook(3)")
        assert J("""()=>{const L=[],o=ctx.stroke;ctx.stroke=function(...a){L.push(ctx.strokeStyle);return o.apply(ctx,a)};paint();const a=L.includes(MC.now);L.length=0;$('rfol').click();paint();return [a,L.includes(MC.now)]}""") == [True, False]; J("runEnd(false)")

def test_run_directions():
    """during a run the coming direction is marked by itself, and another one can be looked at"""
    with site() as u, browser() as b, page(b, u, link(), phone=True) as p:
        J = p.evaluate; J("S.mute=true;runStart(routes[0]);RUN.pos=RUN.r.pts[0];RUN.fix=1;RUN.gt=Date.now();runDraw()"); p.click('#rall'); on = "[...document.querySelectorAll('#rdb li')].findIndex(l=>l.classList.contains('on'))"
        for at in (.3, 1.2, 2.2, 4): assert J(f"RUN.at=RUN.hw={at};RUN.pos=spotAt(RUN.r,{at});runDraw();[{on},RUN.ev.indexOf(runNext(RUN).n)]") in ([i, i] for i in range(200)), at
        i = J(on); assert J("[...document.querySelectorAll('#rdb li')].every((l,k)=>!l.classList.contains('past')||k<=%d)" % i); p.locator('#rdb [data-rs="2"]').click(); assert J("!!RUN.look&&!RUN.fol") and p.is_visible('#rfol'); p.click('#rfol'); assert J("RUN.fol&&!RUN.look"); J("runEnd(false)")

def test_voice():
    """the lifelike voice comes first, the phone's own voice steps in when something is wrong, and it goes back by itself"""
    with site() as u, browser() as b, page(b, u, link()) as p:
        J = p.evaluate; assert J("!$('setvx')&&!!$('setvo')&&!!$('setsay')")
        J("""()=>{window.LIFE=0;window.PLAIN=[];phoneSay=t=>PLAIN.push(t);const o=AudioContext.prototype.createBufferSource;AudioContext.prototype.createBufferSource=function(){LIFE++;const s=o.call(this),c=s.connect;s.connect=()=>{const g=this.createGain();g.gain.value=0;c.call(s,g);g.connect(this.destination);return g};return s};
            Object.defineProperty(navigator,'audioSession',{value:{type:'auto'},configurable:true});S.phv=true;S.mute=false;RUN={r:routes[0]}}""")
        say = lambda: (J("hush();speak.t=0;speak('Turn left in 250 ft.')"), p.wait_for_timeout(900), J("[LIFE,PLAIN.length]"))[2]
        J("voxWake()"); n = say(); assert n[0] > 0 and n[1] == 0, f'the lifelike voice was not used {n}'; assert J("navigator.audioSession.type") == 'transient', 'music from other apps would pause on an iPhone'
        J("S.sil=true;voxWake()"); assert J("navigator.audioSession.type") == 'playback', 'silent on an iPhone on silent, though the runner asked for sound'; J("S.sil=false;voxWake()")
        J("()=>{window.REAL=voxKeys;voxKeys=()=>{throw 0};VOX.bad=0}"); m = say(); assert m == [n[0], 1], f'no plain voice when it broke {m}'
        J("()=>{voxKeys=REAL}"); k = say(); assert k[0] > m[0] and k[1] == 1, f'it stayed on the plain voice {k}'
        J("()=>{VOX.c.resume=()=>Promise.reject(1);VOX.bad=0}"); assert say()[1] == 2 and J("VOX.bad>Date.now()") and say()[1] == 3; J("()=>{delete VOX.c.resume;VOX.bad=Date.now()-1}"); assert say()[1] == 3, 'not tried again after a minute'
        J("RUN=null;hush();voxRest()"); p.wait_for_timeout(700); assert J("navigator.audioSession.type") == 'auto'

def test_voice_dims_music():
    """Chrome on Android turns music down for an <audio> of at most 5 seconds, so messages are played as short files there"""
    with site() as u, browser() as b, page(b, u, link()) as p:
        J = p.evaluate; J("""()=>{window.LEN=[];window.PLAIN=[];window.CTX=0;window.HOLD=false;phoneSay=t=>PLAIN.push(t);AudioContext.prototype.createBufferSource=()=>{CTX++;return {connect(){},start(){},stop(){}}};
            HTMLMediaElement.prototype.play=async function(){const x=await VOX.c.decodeAudioData(await(await fetch(this.src)).arrayBuffer()),d=x.getChannelData(0);LEN.push([x.duration,d.reduce((m,y)=>Math.max(m,y),0)]);if(!HOLD)setTimeout(()=>this.onended&&this.onended(),30)};
            VOX.duck=true;S.mute=false;RUN={r:routes[0]};voxWake()}""")
        rest = lambda k: (p.wait_for_function(f"LEN.length>={k}&&!VOX.src.size&&!VOX.busy", timeout=15000), J("LEN"))[1]
        J("speak('Turn left in 250 ft.')"); n = rest(1); assert len(n) == 1 and .5 < n[0][0] <= 5 and n[0][1] > .05, n
        J("LEN=[];speak('Mile 3. 9 minutes 42 seconds. 2.1 mi to go.',true);speak('Mile 4. 9 minutes 42 seconds.',true)"); n = rest(3); assert all(x[0] <= 5 for x in n), f'too long: the music would pause {n}'; assert J("[CTX,PLAIN.length,VOX.src.size]") == [0, 0, 0]
        J("LEN=[];HOLD=true;speak.t=0;speak('Turn left in 250 ft.')"); p.wait_for_function("VOX.src.size===1&&LEN.length===1", timeout=15000); J("hush()"); p.wait_for_timeout(100); assert J("VOX.src.size+VOX.busy") == 0, 'a stopped message keeps the music down'
        J("HTMLMediaElement.prototype.play=()=>Promise.reject(1);speak.t=0;speak('Turn left in 250 ft.')"); p.wait_for_function("CTX>0||PLAIN.length", timeout=15000); assert J("CTX") > 0 and J("PLAIN.length") == 0, 'nothing was said when the file could not play'

def test_silent_choice():
    """only iPhones get the choice between sound on silent and music that keeps playing; music is the default"""
    with site() as u, browser() as b, page(b, u, link(), phone=True) as p:
        J = p.evaluate; J("drawSetV()"); assert J("$('setslr').hidden") == J("!IOS||!navigator.audioSession")
        J("Object.defineProperty(navigator,'audioSession',{value:{type:'auto'},configurable:true})"); J("drawSetV()"); assert not J("$('setsl').checked")
        if J("IOS"):
            assert 'keeps playing' in J("$('setvn').textContent"); J("$('setsl').click()"); assert J("S.sil===true&&JSON.parse(localStorage.getItem('lr:settings')).sil") and 'silent mode off' not in J("$('setvn').textContent")

def test_nothing_drawn_disappears():
    """all trail, both and all road: every trail drawn while the map moves is still there when it rests"""
    with site() as u, browser() as b:
        for st in '012':
            with page(b, u, link('city').replace('st=0', 'st=' + st)) as p:
                p.evaluate("""()=>{const lines=f=>{const x=W/2/sc(),y=H/2/sc(),l=linesIn([...PEEK.values()].filter(Boolean),V.x-x,V.y-y,V.x+x,V.y+y);for(const g of [...l.mj,...l.mi])for(let i=1;i<g.X.length;i++){const a=(g.X[i]+g.X[i-1])/2,b=(g.Y[i]+g.Y[i-1])/2;if(Math.abs(a-V.x)<x&&Math.abs(b-V.y)<y)f(a,b,g)}};
                    window.look=()=>lines((a,b,g)=>SEEN2.set(a+','+b,[a,b,g.name]));window.gone=()=>{const G2=new Map(),k=(a,b)=>Math.floor(a*2e6)+','+Math.floor(b*2e6),x=W/2/sc(),y=H/2/sc(),L=linesIn([...PEEK.values()].filter(Boolean),V.x-x,V.y-y,V.x+x,V.y+y);
                      for(const g of [...L.mj,...L.mi])for(let i=1;i<g.X.length;i++){const dx=g.X[i]-g.X[i-1],dy=g.Y[i]-g.Y[i-1],n=Math.ceil(Math.hypot(dx,dy)*8e6)||1;for(let t=0;t<=n;t++)G2.set(k(g.X[i-1]+dx*t/n,g.Y[i-1]+dy*t/n),1)}
                      return [...SEEN2.values()].filter(([a,b])=>{for(const u of [-5e-7,0,5e-7])for(const v of [-5e-7,0,5e-7])if(G2.has(k(a+u,b+v)))return false;return true}).map(q=>q[2]||'no name')};window.SEEN2=new Map()}""")
                al = lost = 0
                for a, c in ((.7, 0), (.7, .3), (-.3, .8)):
                    p.evaluate("([a,c])=>{SEEN2.clear();V.x+=W*a/sc();V.y+=H*c/sc();moved=true;showSA();redraw()}", [a, c])
                    for _ in range(8): p.evaluate("look()"); p.wait_for_timeout(120)
                    p.wait_for_function("!active&&![...PEEK].some(([k])=>ACTIVE.has(k))", timeout=30000); n, g = p.evaluate("[SEEN2.size,gone()]"); assert n > 300 and not [x for x in g if x != 'no name'], (st, a, n, g[:5]); al += n; lost += len(g)
                assert lost < .005 * al, f'{lost} of {al} pieces disappeared, setting {st}'  # what's left: a sidewalk at the outer edge of the loaded map

def test_all_road_keeps_trails_on_the_map():
    """in all road, trails stay on the map after it's moved, no route uses one, and one that's tapped lights up and can be the start"""
    with site() as u, browser() as b, page(b, u, link('park').replace('st=0', 'st=2'), phone=True) as p:
        J = p.evaluate; seen = "()=>{const x=W/2/sc(),y=H/2/sc();return linesIn([...PEEK.values()].filter(Boolean),V.x-x,V.y-y,V.x+x,V.y+y).mj.filter(g=>g.b[2]>V.x-x&&g.b[0]<V.x+x&&g.b[3]>V.y-y&&g.b[1]<V.y+y).length}"
        for k in range(3):
            assert J(seen) > 20, ('the trails disappeared', k, J(seen)); assert J("G.segs.every(s=>s.st)&&routes.every(r=>r.path.every(([s])=>s.st))"), 'a trail in the all road network'
            J("()=>{V.x+=W*.45/sc();V.y+=H*.2/sc();moved=true;showSA();redraw()}"); p.wait_for_timeout(900); p.wait_for_function("!active&&![...PEEK].some(([k])=>ACTIVE.has(k))", timeout=30000)
        J("()=>{const s=G.tg.find(g=>g.name==='Green Lake Trail').segs.find(s=>s.pts.some(q=>nearestOn(q,G.segs).d>.04)),m=s.pts.find(q=>nearestOn(q,G.segs).d>.04);V.x=mx(m[1]);V.y=my(m[0]);V.z=16;moved=true;redraw();window.at=m;onClick(W/2,H/2,true)}")
        assert J("[showing,selT.name,selT.nw>0]") == ['trail', 'Green Lake Trail', True] and p.inner_text('#gt') == 'Green Lake Trail' and p.inner_text('#gb') == 'Start routes here' and 'from all road to both' in p.inner_text('#pop'), p.inner_text('#pop')
        J("()=>{V.x+=W*.4/sc();moved=true;showSA();redraw()}"); p.wait_for_timeout(1200); p.wait_for_function("!active"); assert J("showing==='trail'&&selT.name==='Green Lake Trail'"), 'the trail was let go of when the map moved'
        p.click('#gb'); p.wait_for_function("!S.road&&!active&&routes.length>0", timeout=60000); p.wait_for_timeout(600)
        assert J("S.streets&&routes.some(r=>r.trail>0)&&hav(G.P[start],at)<.03"), 'the start is not on the trail that was tapped'; assert J("Math.abs(V.x-mx(G.P[start][1]))*sc()<W/2&&Math.abs(V.y-my(G.P[start][0]))*sc()<H/2"), 'the map does not show the new start'

def test_trail_taps():
    """a tap on a named trail chooses that trail, not a street, a small path or another route beside it"""
    with site() as u, browser() as b:
        for st, least in (('0', .8), ('1', .8), ('2', .85)):
            with page(b, u, link('37.21500,-121.86000').replace('st=0', 'st=' + st), phone=True) as p:
                n, ok = p.evaluate("""()=>{let n=0,ok=0;V.z=15;for(const g of (S.road?G.tg:G.groups).filter(g=>g.name&&!g.st&&g.len>.3).sort((a,b)=>b.len-a.len).slice(0,12))for(const s of g.segs.slice(0,6)){const q=s.pts[s.pts.length>>1];V.x=mx(q[1]);V.y=my(q[0]);paint();showing='loop';selT=pin=null;n++;onClick(W/2+6,H/2-6,true);if(selT&&selT.name===g.name)ok++;selT=pin=null;showing='loop'}refresh();return [n,ok]}""")
                assert n > 30 and ok >= least * n, f'{ok} of {n} taps chose the trail, setting {st}'

def test_step_keeps_the_way_back():
    """on a phone, "Back to the list" stays in reach while a direction is shown on the map"""
    with site() as u, browser() as b, page(b, u, link(), phone=True) as p:
        p.locator('.route').nth(1).click(); p.wait_for_timeout(800); p.locator('.stp').nth(2).click(); p.wait_for_timeout(1200)
        assert p.evaluate("(()=>{const r=$('bk').getBoundingClientRect(),h=document.elementFromPoint(r.left+60,r.top+r.height/2);return !!STEP&&h===$('bk')})()"), 'it is behind the map'; p.tap('#bk')

def test_run_on():
    """all trail has no streets and all road has no trails, also in a link and in a saved usual run"""
    with site() as u, browser() as b:
        with page(b, u, link('city')) as p:
            J = p.evaluate; pick = lambda g: (p.click(f'[data-g="{g}"]'), p.wait_for_timeout(300), p.wait_for_function("!active&&routes.length>0", timeout=60000))
            assert J("routes.every(r=>r.path.every(([s])=>!s.st))"); pick(2); assert J("routes.every(r=>r.path.every(([s])=>s.st))"), 'a trail on an all-road route'; assert 'All on roads' in p.inner_text('#list')
            h, k = J("[routeHash(routes[0]),keyOf(routes[0])]"); assert J("okUsual(S).road===true&&okUsual({streets:false,road:true}).road===false")
            pick(1); assert J("S.streets&&!S.road&&routes.some(r=>r.trail>0)"); pick(0); assert J("!S.streets&&!S.road&&routes.every(r=>r.trail>.99)")
        with page(b, u, h) as p: assert p.evaluate("[S.road,keyOf(routes[0])]") == [True, k], 'the shared link opened another route'

def test_tour():
    """a first visit gets the tour: every step points at something real, choices count, and it ends with their own route"""
    new = "localStorage.removeItem('lr:how')"; pr = "Object.defineProperty(navigator,'userAgent',{value:navigator.userAgent+' iPhone'});"
    with site() as u, browser() as b:
        for ph, size in ((True, (320, 640)), (True, (740, 360)), (False, None)):
            with page(b, u, phone=ph, size=size, init=new + ';' + (pr if ph else ''), wait=False) as p:
                J = p.evaluate; p.wait_for_selector('#tour:not([hidden])'); seen = []; assert J("document.querySelector('main.app').inert")
                while True:
                    p.wait_for_function("!$('tnx').disabled", timeout=60000); p.wait_for_timeout(700); i = J("tourS().id+($('settings').open?'+':'')"); seen.append(i); assert len(seen) < 16, seen
                    assert J("(()=>{const r=$('tour').getBoundingClientRect();return r.left>=0&&r.top>=0&&r.right<=innerWidth&&r.bottom<=innerHeight&&document.documentElement.scrollWidth<=innerWidth})()"), f'{i}: the card runs off the screen'
                    if i not in ('hi', 'end', 'home'):
                        see = lambda: J("tourS().at().some(e=>{if(!e||!e.getClientRects().length)return false;const r=e.getBoundingClientRect(),t=$('tour').getBoundingClientRect();return r.top<innerHeight&&r.bottom>0&&(r.top<t.top-20||r.right<=t.left+4||r.left>=t.right-4||r.top>=t.bottom-4)})")
                        for _ in range(20):
                            if see(): break
                            p.wait_for_timeout(150)  # still gliding there
                        else: raise AssertionError(f'{i}: nothing to see at {size}')
                    if i == 'gnd': p.evaluate("document.querySelector('[data-g=\"2\"]').click()"); p.wait_for_function("S.road&&!active&&routes.length>0", timeout=60000)
                    if i == 'plan': p.evaluate("$('tmore').click()"); p.wait_for_function("$('tst').textContent.includes('50 min')", timeout=5000)
                    if i == 'home' and ph: assert 'Add to Home Screen' in p.inner_text('#tbd')
                    if i == 'end': break
                    p.evaluate("$('tnx').focus()"); p.keyboard.press('Enter')
                assert seen == ['hi', 'place', 'gnd', 'plan', 'stops', 'kind', 'pick', 'map', 'way', 'take', 'set', 'set+', 'home', 'end'], seen
                assert J("[S.min,S.road,routes.every(r=>r.trail===0),C.label]") == [50, True, True, 'your location'] and 'near your location' in p.inner_text('#tbd')
                p.click('#tot'); p.wait_for_timeout(500); assert J("tourS().id") == 'keep' and p.inner_text('#tnx') == 'Sign in and save' and J("(()=>{const r=$('tour').getBoundingClientRect();return r.top>=0&&r.bottom<=innerHeight})()")
                k = J("routeHash(routes[sel],1)"); p.click('#tnx'); p.wait_for_timeout(300); assert J("$('signin').open&&!TOUR") and J("[doing.act,JSON.parse(localStorage.getItem('lr:pend')).h]") == ['save', k], 'signing in would not save this route'; p.click('#six')
                p.wait_for_timeout(300); assert J("!TOUR&&$('tour').hidden&&!document.querySelector('main.app').inert&&!!localStorage.getItem('lr:how')")
        with page(b, u, init="if(!sessionStorage.x){sessionStorage.x=1;" + new + "}", wait=False) as p:
            p.wait_for_selector('#tour:not([hidden])'); p.keyboard.press('Escape'); assert p.is_hidden('#tour'); p.reload(); ready(p); assert p.is_hidden('#tour'), 'it came back after Skip'
            p.click('#hwb'); p.click('#hwt'); p.click('#tnx'); p.wait_for_timeout(300); assert p.evaluate("tourS().id") == 'place'; p.click('#tot'); assert p.evaluate("tourS().id") == 'gnd' and p.is_hidden('#first')
        with page(b, u, link(), init=new) as p: assert p.is_hidden('#tour'), 'the tour opened over a shared route'

def test_turn_files():
    """the Garmin files with turns hold the whole route in order, and Send to watch still makes the same GPX file"""
    import struct, xml.etree.ElementTree as ET
    N = '{http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2}'
    def crc(d):
        c = 0
        for x in d:
            c ^= x
            for _ in range(8): c = c >> 1 ^ 0xA001 if c & 1 else c >> 1
        return c
    with site() as u, browser() as b, page(b, u, link()) as p:
        for i in range(p.evaluate("routes.length")):
            t, f, want, dist = p.evaluate(f"(()=>{{const c=course(routes[{i}]);return [tcxOf(c),Array.from(fitOf(c)),runCues(routes[{i}]).filter(e=>isTurn(e)||e.k==='w'||e.k==='t').length,routes[{i}].dist]}})()")
            c = ET.fromstring(t).find(f'.//{N}Course'); tp = c.findall(f'{N}Track/{N}Trackpoint'); d = [float(x.find(N + 'DistanceMeters').text) for x in tp]; at = [x.find(N + 'Time').text for x in tp]; cp = c.findall(N + 'CoursePoint')
            assert d == sorted(d) and at == sorted(set(at)) and abs(d[-1] / 1609.344 - dist) < .01 and len(cp) == want and all(x.find(N + 'Time').text in at and len(x.find(N + 'Name').text) <= 10 for x in cp)
            r = bytes(f); assert r[8:12] == b'.FIT' and struct.unpack('<I', r[4:8])[0] == len(r) - 16 and crc(r[:12]) == struct.unpack('<H', r[12:14])[0] and crc(r[:-2]) == struct.unpack('<H', r[-2:])[0]
        with p.expect_download() as g: p.click('#gpx')
        x = open(g.value.path()).read(); assert g.value.suggested_filename.endswith('.gpx') and x.count('<trkpt') == p.evaluate("routes[sel].pts.length")
        p.evaluate("watchHelp();document.querySelector('[data-tf]').closest('details').open=true")
        for k in ('tcx', 'fit'):
            with p.expect_download() as g: p.click(f'[data-tf="{k}"]')
            assert g.value.suggested_filename.endswith('-turns.' + k) and 'downloaded' in p.inner_text('#gwm')

def test_garmin_note():
    """the note about turn alerts opens the Garmin steps, and stays away once it has been closed or used"""
    with site() as u, browser() as b:
        for how in ('[data-gh="1"]', '#gnx'):
            with page(b, u, link()) as p:
                assert 'turn alerts' in p.inner_text('#gnew'); p.click('#gnew ' + how); assert not p.query_selector('#gnew')
                opened = p.evaluate("$('gwd').open&&!!$('gwl').querySelector('details[open] [data-tf]')"); assert opened == (how != '#gnx')
                if opened: p.click('#gwx')
                p.evaluate("detail(routes[sel])" if p.evaluate("typeof detail==='function'") else "refresh()"); assert not p.query_selector('#gnew') and p.query_selector('#gpx') and 'turn alerts' in p.inner_text('#detail')

def test_map_turns():
    """during a run the way ahead is up, the map follows a finger the right way round, and north can be kept at the top"""
    with site() as u, browser() as b, page(b, u, link('park', 3), phone=True, init=RUN) as p:
        J = p.evaluate; J("S.mute=true;runStart(routes[0]);window.jog=(a,b)=>{for(let d=a;d<b;d+=4/540)go(spotAt(RUN.r,d),4)};window.on=q=>{const s=sc(),a=(mx(q[1])-V.x)*s,b=(my(q[0])-V.y)*s,c=Math.cos(RT),k=Math.sin(RT);return [W/2+a*c+b*k,H/2-a*k+b*c]};window.still=()=>!rtF")
        for a, z in ((0, .3), (.3, .9), (.9, 1.5)):
            J(f"jog({a},{z})"); p.wait_for_timeout(100); p.wait_for_function("still()"); x, y, ax, ay = J("[...on(RUN.pos),...on(spotAt(RUN.r,RUN.at+.006))]"); w, h = J("[W,H]")
            assert abs(x - w / 2) < 2 and h * .55 < y < h * .75, f'the runner is at {x:.0f},{y:.0f} of {w:.0f}x{h:.0f}'; assert ay < y - 5 and abs(ax - x) < abs(ay - y), f'the way ahead is not up at {z} miles: {ax - x:.0f},{ay - y:.0f}'
        p.wait_for_function("!!RUN.rd", timeout=20000); assert J("ownNames()&&RUN.rd.G.length>5&&(paint(),NAMES.L.some(o=>o.rd))"), 'the street names are missing'
        c = J("(()=>{window.M=[ilat(V.y),ilon(V.x)];const b=cv.getBoundingClientRect();return [b.left+W/2,b.top+H/2]})()"); p.mouse.move(*c); p.mouse.down(); p.mouse.move(c[0] + 20, c[1] - 50, steps=4); p.mouse.move(c[0] + 30, c[1] - 80, steps=4); p.wait_for_timeout(200); p.mouse.up(); p.wait_for_timeout(200)
        x, y = J("on(M)"); assert abs(x - w / 2 - 30) < 2 and abs(y - h / 2 + 80) < 2 and not J("RUN.fol"), 'the map does not follow the finger'
        p.click('#rfol'); p.click('#cps'); p.wait_for_function("still()&&RT===0"); assert J("S.nup&&V.x===mx(RUN.pos[1])&&V.y===my(RUN.pos[0])"); J("jog(1.5,1.7)"); p.wait_for_timeout(300); assert J("RT") == 0
        p.click('#cps'); p.wait_for_function("still()&&RT!==0"); J("runEnd(false)"); assert J("RT") == 0 and not p.is_visible('#cps')

def test_one_turn():
    """crossing a divided road is one turn, a real U-turn stays, and the street is named once by the phone's voice"""
    with site() as u, browser() as b, page(b, u, 'll=37.2208,-121.7826&m=dist&t=45&d=3&p=9&u=mi&st=1') as p:
        J = p.evaluate
        turns = J("""(()=>{const X=[37.220769,-121.782578],o=[],ns=Object.keys(G.adj).filter(n=>{const d=hav(G.P[n],X);return d>.08&&d<.2}),is=(n,s)=>G.adj[n].some(e=>e[1].name===s),H=ns.filter(n=>is(n,'Heaton Moor Drive')),B=ns.filter(n=>is(n,'Bernal Road'));
          for(const [f,t,to] of [[H,B,'Bernal Road'],[B,H,'Heaton Moor Drive']])for(const a of f)for(const z of t){const w=astar(+a||a,+z||z);if(!w||!w.length)continue;const r=measure(w,'lead');ensureXY(r);let m=1e9,at=0;r.pts.forEach((q,i)=>{const d=hav(q,X);if(d<m){m=d;at=r.pd[i]}});if(m<.03)o.push([to,runCues(r).filter(e=>e.k==='g'&&Math.abs(e.at-at)<.04).map(e=>e.tx)])}return o})()""")
        assert len(turns) >= 2 and all(len(t) == 1 and t[0].startswith('Turn ') and t[0].endswith(' onto ' + to) for to, t in turns), turns
        J("""RUN={r:{legs:[{name:'Bernal Road'},{name:'Oak Street'}]}};window.SAY=t=>[voxText(t),voxName(t)];0""")
        for t, want in (('Turn left onto Bernal Road in 250 ft', ['Turn left in 250 feet', 'onto Bernal Road']), ('Turn left onto Bernal Road in 100 ft, then turn right onto Oak Street', ['Turn left in 100 feet, then turn right', 'onto Bernal Road, then onto Oak Street']), ('Turn right in 100 ft, then turn left onto Oak Street', ['Turn right in 100 feet, then turn left', 'then onto Oak Street']), ('Turn left to stay on Oak Street in 250 ft', ['Turn left in 250 feet', 'to stay on Oak Street']), ('Turn left now', ['Turn left now', ''])):
            assert J("t=>SAY(t)", t) == want, (t, J("t=>SAY(t)", t))
        said = J("""(()=>{const o=[],k=speak;const r=routes[0],T=[{at:1,k:'g',tx:'Turn left onto Bernal Road'}];RUN={t:0,sec:600,cnt:1};S.mute=true;for(const at of [.96,.995]){runTalk({ev:T,at,cnt:1});o.push($('rsay').textContent)}RUN=null;return o})()"""); assert 'onto Bernal Road in' in said[0] and said[1] == 'Turn left now', said

def test_shuffle():
    """Shuffle brings different routes, and Previous brings the old ones back"""
    with site() as u, browser() as b, page(b, u, link('city', 4)) as p:
        sets = [p.evaluate("routes.map(keyOf)")]
        for _ in range(3): p.click('#more'); p.wait_for_timeout(1500); sets.append(p.evaluate("routes.map(keyOf)"))
        flat = sum(sets, []); assert len(set(flat)) == len(flat), 'a route came back within three shuffles'
        for old in reversed(sets[:-1]): p.click('#prv'); p.wait_for_timeout(700); assert p.evaluate("routes.map(keyOf)") == old, 'Previous showed other routes'

def test_options():
    """the water and bathroom limits are kept, or the page says they can't be"""
    with site() as u, browser() as b, page(b, u, link('city', 5)) as p:
        p.evaluate("S.gap=1.5;S.needwc=true;saveS();renderInputs();schedRoutes()"); p.wait_for_timeout(700); ready(p)
        ok = p.evaluate("routes.every(r=>r.anyW&&r.maxW<=1.5+.05&&r.nt>0)"); assert ok or p.evaluate("near") or p.evaluate("!!$('fx-f')"), 'a limit was broken without a word'

def test_gpx():
    """the GPX file is valid, starts and ends in the right place, and has the stops"""
    with site() as u, browser() as b, page(b, u, link()) as p:
        with p.expect_download() as d: p.click('#gpx')
        t = ET.parse(d.value.path()).getroot(); ns = {'g': 'http://www.topografix.com/GPX/1/1'}; at = lambda e: (float(e.get('lat')), float(e.get('lon')))
        pts = [at(e) for e in t.findall('.//g:trkpt', ns)]; r = p.evaluate(ALL)[p.evaluate("sel")]
        assert miles(pts[0], r['pts'][0]) < .005 and miles(pts[-1], r['pts'][-1]) < .005 and abs(length(pts) - r['d']) < .02 * r['d']
        w = t.findall('g:wpt', ns); assert (len(w) > 0) == (r['nw'] + r['nt'] > 0) and all(min(miles(at(e), q) for q in pts) < .06 for e in w); return f'{len(pts)} points, {len(w)} stops'

def test_saved():
    """a saved route survives a reload, opens again, and can be removed"""
    with site() as u, browser() as b, page(b, u, link()) as p:
        d = p.evaluate("toggleSave(routes[1]||routes[0]),(routes[1]||routes[0]).dist"); p.goto('about:blank'); p.goto(u); ready(p)
        assert p.locator('#saved .sv').count() == 1; p.click('#saved .tr'); p.wait_for_timeout(500); ready(p); assert abs(p.evaluate("routes[0].dist") - d) < .01
        p.click('#saved [data-x]'); p.wait_for_timeout(900); assert p.evaluate("SV.all().length") == 0

RUN = """window.SKEW=0;const now0=Date.now;Date.now=()=>now0()+SKEW;window.SAID=[];
Object.defineProperty(navigator,'geolocation',{value:{watchPosition:ok=>{window.FIX=ok;return 1},clearWatch(){},getCurrentPosition(){}},configurable:true});
window.go=(p,s,acc=6)=>{SKEW+=s*1000;FIX({coords:{latitude:p[0],longitude:p[1],accuracy:acc,speed:null,heading:null},timestamp:Date.now()})};
addEventListener('DOMContentLoaded',()=>new MutationObserver(()=>SAID.push(document.getElementById('rsay').textContent)).observe(document.getElementById('rsay'),{childList:true,characterData:true,subtree:true}));"""
def test_run():
    """a pretend run: distance, pace, turns, a pause, weak signal, leaving the route, and the finish"""
    with site() as u, browser() as b, page(b, u, link('park', 3), phone=True, init=RUN) as p:
        J = p.evaluate; J("S.mute=true;runStart(routes[0])"); p.wait_for_timeout(300)
        # one position every 4 seconds at 9 minutes a mile, with a few feet of error, like a real phone
        J("""()=>{const r=RUN.r;window.posAt=d=>{let i=1;while(i<r.pts.length-1&&r.pd[i]<d)i++;const f=Math.min(1,Math.max(0,(d-r.pd[i-1])/((r.pd[i]-r.pd[i-1])||1)));return [0,1].map(j=>r.pts[i-1][j]+(r.pts[i][j]-r.pts[i-1][j])*f)};
          window.nFix=0;window.jog=(a,b)=>{for(let d=a;d<b;d+=4/540){nFix++;const p=posAt(d),e=3e-5;go([p[0]+Math.sin(nFix*2.1)*e,p[1]+Math.cos(nFix*1.3)*e],4)}}}""")
        J("jog(0,1)"); one = J("RUN.gd"); assert abs(one - 1) < .04, f'1 mile was measured as {one:.3f}'
        sec = J("runSec()"); assert abs(sec - 540) < 25, f'the clock says {sec:.0f} s for a 9-minute mile'
        J("runDraw()"); assert p.is_visible('#rhl') and abs(float(J("document.querySelector('#rhl i').style.left")[:-1]) - 100 * J("RUN.at/RUN.r.dist")) < 1.5, 'the dot on the hills is in the wrong place'
        assert J("$('rcue').textContent").startswith(('In ', 'Now')) or 'Turn' not in J("$('rcue').textContent")
        turns = J("SAID.length"); assert turns >= 1, 'nothing was said in the first mile'
        J("$('rpause').click()"); J("SKEW+=300000"); assert abs(J("runSec()") - sec) < 5 and abs(J("RUN.gd") - one) < .001, 'the pause was counted'
        J("$('rpause').click();go(posAt(1),1)"); J("for(let i=0;i<6;i++)go([posAt(1)[0]+.004,posAt(1)[1]+.004],3,300)"); assert abs(J("RUN.gd") - one) < .03 and J("RUN.off") == 0, 'a weak signal moved the run'
        J("for(let i=1;i<=6;i++)go([posAt(1)[0],posAt(1)[1]+(i*.0004)],12)"); off = J("SAID.slice()"); left = J("RUN.off"); assert left >= 3 and any('off the route' in s for s in off), 'leaving the route went unnoticed'
        J("for(let i=5;i>=0;i--)go([posAt(1)[0],posAt(1)[1]+(i*.0004)],12)"); before = J("RUN.gd"); J("jog(1,RUN.r.dist)"); J("for(let i=0;i<3;i++)go(posAt(RUN.r.dist),4)")
        want = J("RUN.r.dist") - 1; got = J("RUN.gd") - before; assert abs(got - want) < .05 * want + .03, f'the rest measured {got:.2f} instead of {want:.2f}'
        assert J("!!RUN.done"), 'the finish was not noticed'; J("runEnd(false)"); p.wait_for_timeout(200); assert J("RL.all().length") == 1; return f"{len(J('SAID'))} messages"

def test_miles_not_early():
    """a runner who cuts the corners of the drawn line isn't told a mile before they've run it"""
    with site() as u, browser() as b, page(b, u, link('city', 4), phone=True, init=RUN) as p:
        p.evaluate("S.mute=true;runStart(routes[0])")
        ran, at = p.evaluate("""()=>{const r=RUN.r,on=d=>{d=Math.max(0,Math.min(r.dist,d));let i=1;while(i<r.pts.length-1&&r.pd[i]<d)i++;const f=Math.min(1,Math.max(0,(d-r.pd[i-1])/((r.pd[i]-r.pd[i-1])||1)));return [0,1].map(j=>r.pts[i-1][j]+(r.pts[i][j]-r.pts[i-1][j])*f)};
          let was=null,ran=0,n=0;const at=[];for(let d=0;d<r.dist-.1;d+=1/540){let a=0,b=0;for(let k=-4;k<=4;k++){const q=on(d+k*.00375);a+=q[0]/9;b+=q[1]/9}const q=[a,b];if(was)ran+=hav(was,q);was=q;n++;go([a+Math.sin(n*.7)*2e-5,b+Math.cos(n*.45)*2e-5],1);if(RUN.gd>=at.length+1)at.push(ran)}return [ran,at]}""")
        assert len(at) == 3 and all(abs(x - i - 1) < .035 * (i + 1) for i, x in enumerate(at)), f'the miles were called after {at} miles'
        return 'called after ' + ', '.join(f'{x:.2f}' for x in at)

ACCOUNT = """window.DB={rows:{},ok:true,put:true};const U=i=>({id:i,email:i+'@example.com',user_metadata:{}});
window.supabase={createClient(){const T=()=>{let op='get',arg,f={};const q={select(){op='get';return q},upsert(x){op='put';arg=x;return q},delete(){op='del';return q},order(){return q},eq(k,v){f[k]=[v];return q},in(k,v){f[k]=v;return q},
  then(y,n){const who=DB.ok?DB.who:'',hit=k=>k.startsWith(who+'|')&&who&&(!f.h||f.h.includes(k.slice(who.length+1)));return new Promise(r=>setTimeout(r,20)).then(()=>{
    if(op==='get')return {data:Object.keys(DB.rows).filter(hit).map(k=>({h:k.slice(who.length+1),data:JSON.parse(JSON.stringify(DB.rows[k]))}))};
    if(op==='put'){for(const a of [arg].flat()){if(!DB.put||a.user_id!==who)return {error:{message:'no'}};DB.rows[who+'|'+a.h]=JSON.parse(JSON.stringify(a.data))}return {}}
    for(const k of Object.keys(DB.rows).filter(hit))delete DB.rows[k];return {}}).then(y,n)}};return q};
 return {from:T,rpc:async()=>({data:null,error:{code:'x',message:'no'}}),storage:{from:()=>({remove:async()=>({data:[]}),list:async()=>({data:[]})})},
  auth:{initialize:async()=>({}),getSession:async()=>({data:{session:DB.ok&&DB.who?{user:U(DB.who)}:null}}),onAuthStateChange(f){window.AUTHEV=f},signOut:async()=>({})}}}};
DB.who='anna';DB.rows['anna|~profile']={name:'Anna',units:'mi',runs:1};window.LOGIN=i=>{DB.who=i;AUTHEV('SIGNED_IN',{user:U(i)})};"""
def test_account():
    """saved routes with an account: nothing vanishes without a sign-in, other devices' changes stay, and a second person gets nothing of the first"""
    with site() as u, browser() as b, page(b, u, link(), init=ACCOUNT) as p:
        J = p.evaluate; settle = lambda: (p.wait_for_function("ACN===0"), p.wait_for_timeout(700)); p.wait_for_function("!!user&&profOk"); settle()
        J("toggleSave(routes[0])"); settle(); assert J("SV.all()[0].up") == 1 and J("$('svup').textContent") == 'Saved in your account.'; h = J("SV.all()[0].h")
        J("DB.ok=false;void syncSaved()"); settle(); assert J("SV.all().length") == 1, 'a sign-in that stopped working emptied the saved routes'
        J("unsave(SV.all()[0])"); settle(); assert J("SV.gone().length") == 1, 'a removal the account never heard about was forgotten'; J("DB.ok=true;void syncSaved()"); settle(); assert J("SV.gone().length") == 0 and not J("h=>'anna|'+h in DB.rows", h)
        J("DB.put=false;toggleSave(routes[1])"); settle(); assert 'in your account yet' in J("$('svup').textContent"), 'a route the account refused is called saved there'
        J("DB.put=true;void syncSaved()"); settle(); assert J("SV.all()[0].up") == 1
        J("DB.rows['anna|'+SV.all()[0].h].name='Named on the laptop';void syncSaved()"); settle(); assert J("SV.all()[0].name") == 'Named on the laptop'
        J("DB.rows['anna|~profile'].name='Anna B';S.bg=2;saveS();pushProf()"); p.wait_for_timeout(900); assert J("DB.rows['anna|~profile']")['name'] == 'Anna B' and J("DB.rows['anna|~profile'].map") == 2, "another device's change was undone"
        J("RL.add({t:1,d:3,s:1500,n:'x'});void syncRuns()"); p.wait_for_timeout(300); assert J("DB.rows['anna|~runs'].runs.length") == 1
        J("delete DB.rows['anna|~runs'];delete DB.rows['anna|~profile'].runs;RL.add({t:2,d:3,s:1500,n:'y'});void syncRuns()"); p.wait_for_timeout(300); assert not J("'anna|~runs' in DB.rows") and J("RL.all().length") == 2, 'past runs went back into the account after being turned off'
        J("C={lat:1.23456,lon:2.34567,label:'your location'}"); assert '1.23456' not in J("routeHash(routes[2]||routes[0])"), 'the place found with Near me would be kept in the account'
        J("LOGIN('ben')"); settle(); assert J("SV.all().length") == 0 and J("P.name") is None and not J("Object.keys(DB.rows).filter(k=>k.startsWith('ben|')&&!k.endsWith('~profile')).length")

def test_old_saves_cleaned():
    """routes saved before hold the place found with Near me: it's taken out of the account, and no route is lost on the way"""
    with site() as u, browser() as b, page(b, u, link(), init=ACCOUNT) as p:
        J = p.evaluate; settle = lambda: (p.wait_for_function("ACN===0"), p.wait_for_timeout(500)); p.wait_for_function("!!user&&profOk"); settle()
        J("""()=>{window.OLD=[0,1,2].map(i=>routeHash(routes[i%routes.length]).replace(/^ll=[^&]*/,'ll=1.23456,2.34567')+(i>=routes.length?'&x='+i:''));OLD.forEach((h,i)=>DB.rows['anna|'+h]={h,name:'Old '+i,dist:5,kind:'loop',at:10+i});
          SV.put([{...DB.rows['anna|'+OLD[0]],up:1},{...DB.rows['anna|'+OLD[1]],name:'Renamed here'}]);DB.put=false;void syncSaved()}"""); settle()
        assert J("OLD.every(h=>'anna|'+h in DB.rows)") and J("SV.all().length") == 3, 'a route went missing when the account said no'
        J("DB.put=true;void syncSaved()"); settle(); assert '1.23456' not in J("JSON.stringify(DB.rows)+localStorage.getItem('lr:saved')"), 'the old place is still kept'
        want = ['Old 0', 'Old 2', 'Renamed here']; assert J("SV.all().map(x=>x.name).sort()") == want and J("Object.keys(DB.rows).filter(k=>!k.includes('|~')).map(k=>DB.rows[k].name).sort()") == want, 'a route or its name got lost'
        J("unsave(SV.all()[0])"); settle(); J("void syncSaved()"); settle(); assert J("SV.all().length") == 2, 'a removed route came back'

def test_photo_address():
    """a photo's address is the random name from the database, never the sender's account"""
    with site() as u, browser() as b, page(b, u, link(), init=ACCOUNT) as p:
        J = p.evaluate; p.wait_for_function("!!user&&!!sb"); got = J("""async()=>{const c=document.createElement('canvas');c.width=c.height=40;const f=await new Promise(r=>c.toBlob(r)),o={},g=G.groups.find(g=>g.name);
          sb.rpc=async(n,a)=>{if(n==='trail_file')return {data:'p/random.jpg'};o[n]=a;return {data:null}};sb.storage={from:()=>({upload:async n=>{o.sent=n;return {}},remove:async()=>({})})};await sendPhoto(g,f,'Anna');return o}""")
        assert got['sent'] == got['trail_photo']['p_path'] == 'p/random.jpg'

def test_shuffle_keeps_warnings():
    """after a shuffle and going back: "no route is this easy" still shows, and a fountain marked as off isn't counted again"""
    with site() as u, browser() as b, page(b, u, link('hills', 6)) as p:
        J = p.evaluate; J("S.lvl=0;findRoutes()"); p.wait_for_function("!active&&routes.length&&routes.every(r=>r.el)", timeout=60000); assert J("near") and J("NOT.l"), 'this place now has an easy route: the test needs another'
        J("preShuf(0)"); p.wait_for_function("!!PRE", timeout=30000); J("shuffle()"); assert J("near") and J("NOT.l"), 'the warning went away after a shuffle'
        J("toSet(0)"); assert J("near") and J("NOT.l"), 'the warning went away after going back'
    with site() as u, browser() as b, page(b, u, link()) as p:
        J = p.evaluate; J("shuffle()"); p.wait_for_timeout(300); s = J("HS[0].flatMap(r=>r.stops).find(s=>s.k==='w').p"); J("p=>skipStop('w',[p],false,false)", s); J("toSet(0)")
        assert not J("p=>routes.some(r=>r.stops.some(s=>s.k==='w'&&hav(s.p,p)<.005))", s), 'a fountain marked as not working came back with earlier routes'

def test_turned():
    """turning a big phone or tablet, or choosing a route twice on a computer, never scrolls the page out of view"""
    with site() as u:
        for name in ('chromium', 'webkit'):
            with browser(name) as b:
                with page(b, u, link(), phone=True, size=(430, 932)) as p:
                    p.evaluate("scrollTo(0,1300)"); p.wait_for_timeout(200); p.set_viewport_size(dict(width=932, height=430)); p.wait_for_timeout(500)
                    assert p.evaluate("scrollY") == 0 and p.evaluate("document.querySelector('.top').getBoundingClientRect().top") == 0, name + ': the page is out of view after turning the phone'
                with page(b, u, link(), size=(1280, 720)) as p:
                    p.evaluate("toDetail(true)"); p.wait_for_timeout(900); assert p.evaluate("scrollY") == 0, name + ': the top bar scrolled away'

def test_map_hands():
    """a tap then a drag isn't a choice, the right button isn't a click, and going around the world keeps real longitudes"""
    with site() as u, browser() as b, page(b, u, link()) as p:
        J = p.evaluate; x, y = J("(()=>{const r=cv.getBoundingClientRect();return [r.left+W*.3,r.top+H*.2]})()")
        p.mouse.click(x, y, button='right'); p.wait_for_timeout(400); assert J("showing") == 'loop' and J("PT.size") == 0, 'the right button chose something'
        p.mouse.click(x, y); p.mouse.move(x, y); p.mouse.down(); p.mouse.move(x + 60, y + 30, steps=4); p.mouse.up(); p.wait_for_timeout(500); assert J("showing") == 'loop', 'a tap just before a drag chose something'
        J("V.z=5;V.x=.98"); p.mouse.move(x + 300, y); p.mouse.down(); p.mouse.move(x, y, steps=5); p.mouse.up(); p.wait_for_timeout(700); assert 0 <= J("V.x") < 1, 'the map went past the end of the world'

def test_back_for_a_bottle():
    """going back to the start early, then running on: the turns and End run come back, and the distance keeps what was run"""
    with site() as u, browser() as b, page(b, u, link('hills', 6), phone=True, init=RUN) as p:
        J = p.evaluate; assert J("routes[0].kind") == 'ob'; J("S.mute=true;runStart(routes[0]);window.jog=(a,b)=>{const s=b>a?1:-1;for(let d=a;s*(b-d)>0;d+=s*3/540)go(spotAt(RUN.r,d),3)}")
        J("jog(0,.3);jog(.3,0);go(spotAt(RUN.r,0),3)"); assert J("!!RUN.done"), 'back at the start went unnoticed'; J("jog(0,1)")
        assert not J("!!RUN.done") and J("$('rend').textContent") == 'End run', 'it still says the run is over'; got = J("RUN.gd"); assert abs(got - 1.6) < .1, f'1.6 miles were measured as {got:.2f}'
        J("RUN.hp=null;window.H0=RUN.hdg;for(let i=0;i<60;i++){SKEW+=2000;const q=spotAt(RUN.r,1);FIX({coords:{latitude:q[0]+Math.sin(i*.35)*1.3e-4,longitude:q[1]+Math.cos(i*.23)*1.3e-4,accuracy:6,speed:0,heading:null},timestamp:Date.now()})}")
        assert J("RUN.hdg===H0"), 'standing still turned the map'

def test_start_stays_real():
    """from a street start to All trail: no straight line through buildings, and the list says the start moved"""
    with site() as u, browser() as b, page(b, u, link('city', 4).replace('st=0', 'st=1')) as p:
        J = p.evaluate; q = J("""()=>{const tr=G.segs.filter(s=>!s.st),c=[C.lat,C.lon];let best=null;for(const s of G.segs){if(!s.st||s.len<.05)continue;const m=s.pts[s.pts.length>>1];if(hav(m,c)>1.2)continue;const h=nearestOn(m,tr);if(h.off<.05||h.s.len-h.off<.05)continue;if(h.d<.35&&(!best||h.d>best[1]))best=[m,h.d]}return best[0]}""")
        J("p=>{lastClick=null;pick(nearestOn(p,G.segs).s.g,p);startHere(selT)}", q); p.wait_for_function("!active&&routes.length", timeout=60000); p.wait_for_timeout(500); p.click('[data-g="0"]'); p.wait_for_function("!active&&routes.length", timeout=60000); p.wait_for_timeout(500)
        gap = J("Math.max(...routes.flatMap(r=>r.pts.slice(1).map((q,i)=>hav(r.pts[i],q))))"); assert gap < .08, f'a route has a straight line of {gap:.2f} mi in it'
        assert J("offSpot()") > .1 and 'from your spot' in J("$('list').textContent"), "the list doesn't say the start is somewhere else"

def test_opened_route_stays():
    """a shared link opens its own route with any order chosen, and one that was cut short says so"""
    with site() as u, browser() as b:
        with page(b, u, link()) as p: full = p.evaluate("shareUrl(routes[1]||routes[0])").split('#')[1]; key = p.evaluate("keyOf(routes[1]||routes[0])")
        for set_ in ('S.pref="flat"', 'S.pref="hard"', 'S.lvl=2'):
            with page(b, u, full, init="try{const S={};%s;localStorage.setItem('lr:settings',JSON.stringify(S))}catch(e){}" % set_) as p:
                p.wait_for_timeout(2500); p.wait_for_function("!active&&routes.length"); assert p.evaluate("keyOf(routes[sel])") == key, f'another route opened with {set_}'
        cut = full[:full.rindex('~', 0, len(full) * 3 // 4)]
        with page(b, u, cut) as p:
            assert p.evaluate("routes.every(r=>r.dist>0&&hav(r.pts[0],r.pts[r.pts.length-1])<.03)"), 'a link cut short opened as a route that ends somewhere else'; assert 'rebuilt' in p.evaluate("$('msg').textContent")

def test_right_way():
    """a loop run backwards is never called the right way, and really turning around is noticed"""
    with site() as u, browser() as b, page(b, u, link('city', 4), phone=True, init=RUN) as p:
        J = p.evaluate; n = J("routes.findIndex(r=>r.kind==='loop')"); assert n >= 0
        J("""n=>{S.mute=true;window.SAY=[];const o=speak;speak=(t,w)=>{SAY.push([POS,t]);return o(t,w)};window.POS=0;let k=0;
          window.jog=(a,b)=>{const s=b>a?1:-1;for(let d=a;s*(b-d)>0;d+=s*2/540){k++;POS=d;const q=spotAt(RUN.r,d);go([q[0]+Math.sin(k*.7)*2e-5,q[1]+Math.cos(k*.45)*2e-5],2)}};runStart(routes[n])}""", n)
        J("jog(RUN.r.dist,RUN.r.dist-2.5)"); said = J("SAY.map(s=>s[1])"); assert any('wrong way' in s for s in said), 'running a loop backwards went unnoticed'; assert not any('right way' in s for s in said), 'it said "right way" to someone running backwards'
        J("n=>{runEnd(false);document.querySelectorAll('dialog[open]').forEach(d=>d.close());runStart(routes[n]);jog(0,1.1);jog(1.1,.7);SAY=[];jog(.7,1.1)}", n)
        at = J("(SAY.find(s=>/right way/.test(s[1]))||[9])[0]"); assert at - .7 < .06, 'really turning around was noticed late or never'; return f'noticed after {(at - .7) * 5280:.0f} ft'

def test_slices():
    """joining a big area in slices, so old phones don't freeze, gives the same network as doing it at once, and a newer search stops it"""
    with site() as u, browser() as b, page(b, u, link('city', 4).replace('st=0', 'st=1')) as p:
        same, cut, most = p.evaluate("""async()=>{const key=g=>JSON.stringify([g.segs.map(s=>[s.id,s.len,s.name,s.am.length]),g.ams.length,Object.keys(g.adj).length]),D=gather(),one=key(build(D));let n=0,m=0;const g=buildBits(D);let x,t=performance.now();while(!(x=g.next()).done){n++;m=Math.max(m,performance.now()-t);t=performance.now()}
          const z=bySlices(buildBits(D),LG);LG++;return [key(x.value)===one&&n>20,await z===null,m]}"""); assert same, 'the network differs'; assert cut, 'an old search went on'; return f'longest slice {most:.0f} ms'

def test_real_paths():
    """routes stay on what can be walked: not through a zoo with tickets, nor from a bridge down to the street under it"""
    with site() as u, browser() as b, page(b, u, link('park', 6)) as p:
        J = p.evaluate; assert J("G.segs.length") > 500 and J("G.segs.filter(s=>s.pts.some(q=>hav(q,[47.66683,-122.35232])<.03)).length") == 0, 'paths inside Woodland Park Zoo'
        assert J("""()=>{S.streets=true;S.road=false;const la=47.6,lo=-122.3,m=1/111320,P={1:[la,lo],2:[la,lo+400*m],3:[la+20*m,lo+400*m],4:[la+300*m,lo+400*m]},x=l=>mx(l)*QQ,y=l=>my(l)*QQ,gap=(up,off,hard)=>build({ways:[['1',[1,2],'High Bridge',0,0,up],['2',[3,4],'Low Path',0,0,0]],P,ams:[],off,hard}).segs.some(s=>s.id[0]==='g'),
          way=[x(P[2][1]),y(P[2][0]),x(P[3][1]),y(P[3][0])],road=[x(lo+390*m),y(la+10*m),x(lo+410*m),y(la+10*m)];return [gap(0,[],[]),gap(1,[],[]),gap(1,way,[]),gap(0,[],road),gap(0,way,road)]}""") == [True, False, True, False, True], 'gaps between two paths'
        assert J("""()=>{const x0=Math.floor(mx(-122.3)*QQ/Q)*Q,y=Math.floor(my(47.6)*QQ/Q)*Q+Math.floor(Q/2),n=Math.floor(Q/4),side=(i,lay,d)=>({L:[['p',lay,i?[x0,y+d,x0+n,y+d]:[x0-n,y+d,x0,y+d],0]],N:[],X:[],A:[]}),
          one=lay=>{const D=fromTiles([side(0,'0',0),side(1,lay,1)],1);return new Set(D.ways.flatMap(w=>w[1])).size};return [one('0'),one('bridge1')]}""") == [3, 4], 'pieces at the edge of a map tile'

def test_bridge_heights():
    """a bridge isn't as low as the river under it, and a turn right after a turnaround is said"""
    with site() as u, browser() as b, page(b, u, link('hills', 6)) as p:
        assert p.evaluate("()=>{const go=(ups,ft)=>{const d=ft.map((_,i)=>i*.1);spanBridges({path:ups.map(up=>[{len:.1,up},1])},ft,d);return ft.map(v=>Math.round(v))};return [go([0,0,1,1,0,0],[10,10,10,-90,-80,20,20]),go([1,1,0],[-50,-50,-50,30]),go([1,1],[5,9,7])]}") == [[10, 10, 10, 13, 17, 20, 20], [30, 30, 30, 30], [5, 9, 7]]
        bad = p.evaluate("""()=>{const o=[];for(const r of routes.filter(r=>r.kind==='ob')){const k=r.path.findIndex(x=>x[0].id.includes('@')),e=r.path[k+2]||0;if(!e)continue;const ev=cueList(r,1);let c=0;r.path.forEach(([s,f],i)=>{c+=s.len;const nx=r.path[i+1];if(!nx||c<=r.dist/2+.031||c>r.dist-.03)return;const n=G.adj[nx[1]?nx[0].a:nx[0].bn];if(n&&n.length>2&&BEND[bend(r,c)]&&!ev.some(q=>Math.abs(q.at-c)<.05))o.push([r.dist,c])})}return o}"""); assert not bad, bad

def test_renumbered():
    """a saved route still opens when a map update gives one of its paths another number"""
    with site() as u, browser() as b, page(b, u, link('city', 4)) as p:
        assert p.evaluate("()=>{const r=routes[sel],e=encPath(r),i=r.path.findIndex(x=>/^w[0-9a-z]+_\\d+$/.test(x[0].id)),z=e.split('~');z[i]=z[i].replace('_','.1_');if(G.segById.has(z[i].replace(/r$/,'')))return 'pick another';const q=resolve(z.join('~'));return !!q&&encPath(q)===e&&resolve(z.map((x,k)=>k===i?'wnothing_0':x).join('~'))===null}") is True

def test_offline():
    """an area seen before still works without a signal"""
    with site() as u, browser() as b, page(b, u, link(), worker=True) as p:
        p.evaluate("navigator.serviceWorker.ready.then(()=>1)"); p.goto('about:blank'); p.goto(u); ready(p); p.wait_for_timeout(1500); keys = p.evaluate("routes.map(keyOf)")
        p.context.set_offline(True); p.goto('about:blank'); p.goto(u); ready(p); assert p.evaluate("routes.map(keyOf)") == keys, 'other routes without a signal'

def test_small():
    """nothing runs off the side, down to 320 px and with the largest text"""
    with site() as u, browser() as b:
        for size, big in (((390, 844), 0), ((320, 568), 0), ((390, 844), 1), ((820, 1180), 0)):
            with page(b, u, link(), phone=True, size=size) as p:
                if big: p.evaluate("P.size=2;try{applyLook()}catch(e){};document.documentElement.style.fontSize='150%'"); p.wait_for_timeout(300)
                p.evaluate("$('cmpb')&&$('cmpb').click()"); assert p.evaluate("document.documentElement.scrollWidth<=innerWidth"), f'{size} scrolls sideways'

def test_safari():
    """the basics in Safari's engine too"""
    with site() as u, browser('webkit') as b, page(b, u, link(), phone=True) as p:
        a = p.evaluate("routes.map(keyOf)"); p.evaluate("shuffle()"); p.wait_for_timeout(1200); assert p.evaluate("routes.map(keyOf)") != a; p.evaluate("toSet(0)"); assert p.evaluate("routes.map(keyOf)") == a

if __name__ == '__main__': main(globals())
