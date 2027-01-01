"""Buttons: every control on every screen is pressed, then long random mixes of presses, map taps and Back. Nothing may fail, do nothing, be out of reach or leave the page in a wrong state."""
import os, random, sys, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit import QUIET, READY, browser, link, main, outside, site
from test_app import ACCOUNT, RUN
from test_runs import JOG

# links, new windows, copies and speech are written down in OUTL instead of happening
LOG = """window.OUTL=[];window.open=u=>{OUTL.push('open '+u);return null};speechSynthesis.speak=u=>OUTL.push('say');try{Object.defineProperty(navigator,'clipboard',{value:{writeText:async t=>{OUTL.push('copy')}},configurable:true})}catch(e){}
addEventListener('click',e=>{const a=e.target.closest&&e.target.closest('a[href]');if(a&&!a.href.startsWith('blob:')){OUTL.push('link');e.preventDefault()}});addEventListener('unhandledrejection',e=>OUTL.push('REJECT '+(e.reason&&e.reason.message||e.reason)));"""
PAST = "localStorage.setItem('lr:runs',JSON.stringify([1,2,40,41,42,43].map(d=>({t:Date.now()-d*864e5,d:3,s:1700,n:'Run '+d}))));"
GO = [JOG, "runStart(routes[0]);jog(RUN.r,0,.6);runDraw()"]
SCREENS = {  # name: (link, what the page starts with, how to get there)
    'plan': (link(), '', []), 'first visit': ('', '', []), 'more options': (link(), '', ["document.querySelectorAll('details').forEach(d=>d.open=true);$('pch').click()"]),
    'trail': (link(), '', ["pick(G.groups.find(g=>g.name==='Green Lake Trail'),null,true)"]), 'spot': (link(), '', ["pin=[G.P[start][0]+.0016,G.P[start][1]+.0016];showing='pin';refresh()"]),
    'trail in all road': (link().replace('st=0', 'st=2'), '', ["pick(G.tg.find(g=>g.name==='Green Lake Trail'),null,true)"]), 'steps': (link(), '', ["goStep(1)"]), 'compare': (link(), '', ["$('cmpb').click()"]),
    'no route fits': (link(), '', ["S.gap=1;S.needwc=true;S.lvl=0;S.dist=30;findRoutes()"]), 'saved': (link(), '', ["toggleSave(routes[0]);toggleSave(routes[1])"]), 'saved in account': (link(), ACCOUNT, ["toggleSave(routes[0])"]),
    'past runs': (link(), PAST, []), 'all past runs': (link(), PAST, ["$('rmore').click()"]), 'settings': (link(), '', ["openSet()"]), 'settings signed in': (link(), ACCOUNT, ["openSet()"]),
    'closed road': (link(), '', ["if(!BLK.all().length){const s=routes[0].path.map(x=>x[0]).filter(s=>s.name).sort((a,b)=>b.len-a.len)[0],q=encPath(routes[0]);addBlock(cutLine(s.pts,s.cum,s.len/2-.03,s.len/2+.03),s.name);reshut(1)}$('clo').open=true"]), 'route through one': (link(), '', ["if(!BLK.all().length){const s=routes[0].path.map(x=>x[0]).filter(s=>s.name).sort((a,b)=>b.len-a.len)[0],q=encPath(routes[0]);addBlock(cutLine(s.pts,s.cum,s.len/2-.03,s.len/2+.03),s.name);reshut(1);routes=[resolve(q),...routes.slice(0,2)];sel=0;userPicked=true;refresh()}"]), 'blocked here?': (link(), '', ["pick(G.groups.find(g=>g.name==='Green Lake Trail'),null,true);$('dbl').click()"]), 'blocked, other': (link(), '', ["pick(G.groups.find(g=>g.name==='Green Lake Trail'),null,true);$('dbl').click();$('bkr').querySelector('[value=\"7\"]').click()"]), 'sign in': (link(), '', ["openAcct()"]),
    'how it works': (link(), '', ["howTo()"]), 'watch steps': (link(), '', ["watchHelp()"]), 'share': (link(), '', ["share(routes[0])"]), 'fountain': (link(), '', ["const s=routes[0].stops[0];askStop(s.k,[s.p])"]), 'tour': (link(), '', ["tourOn()"]),
    'run': (link(miles=3), RUN, GO), 'off the route': (link(miles=3), RUN, GO + ["const p=spotAt(RUN.r,.6);line(p,[p[0]+.0002,p[1]+.0022]);runDraw()"]), 'run directions': (link(miles=3), RUN, GO + ["runDirs()"]),
    'run, looking ahead': (link(miles=3), RUN, GO + ["runLook(3)"]), 'end run?': (link(miles=3), RUN, GO + ["runStop()"]), 'run summary': (link(miles=3), RUN, GO + ["runEnd(false)"]), 'blocked ahead?': (link(miles=3), RUN, GO + ["$('rblk').click()"])}
IN = "const ds=[...document.querySelectorAll('dialog[open]')],top=ds.pop()||(document.body.classList.contains('tour')&&!$('tour').hidden?$('tour'):document.body),all=[...top.querySelectorAll('button,a[href],select,input,summary,[role=button]')].filter(e=>e.checkVisibility({contentVisibilityAuto:true,visibilityProperty:true})&&e.getClientRects().length&&e.type!=='file'&&!e.closest('[inert]'));"
# what's there: rows that repeat (routes, steps, trails) count once
LIST = "()=>{" + IN + """document.querySelectorAll('[data-no]').forEach(e=>delete e.dataset.no);const n={};return all.map((e,i)=>{e.dataset.no=i;const d=Object.keys(e.dataset).filter(k=>k!=='no')[0],lab=(e.getAttribute('aria-label')||e.labels&&e.labels[0]&&e.labels[0].innerText||e.innerText||e.title||e.placeholder||'').trim().replace(/\\s+/g,' ').slice(0,40),k=e.id||(/^(mode|u|g|v|p|w)$/.test(d)?d+e.dataset[d]:e.className+(d||lab));n[k]=(n[k]||0)+1;
 return {i,k,lab,t:e.tagName+(e.type&&e.tagName==='INPUT'?e.type:''),off:e.matches(':disabled'),on:e.getAttribute('aria-pressed')==='true'||e.checked===true&&e.type==='radio',first:n[k]===1}}).filter(e=>e.first)}"""
STATE = """()=>{let t='';for(const e of document.querySelectorAll('body *'))if(!e.children.length&&e.getClientRects().length)t+=e.textContent+'|';return JSON.stringify([t,[...document.querySelectorAll('[aria-pressed],[aria-expanded],details,input,select,dialog')].map(e=>[e.getAttribute('aria-pressed'),e.getAttribute('aria-expanded'),e.open,e.checked,e.type==='file'?0:e.value]),
 [...document.querySelectorAll('body,html,body *')].map(e=>(e.hidden?'h':'')+(typeof e.className==='string'?e.className:'')).join(),V.x,V.y,V.z,S,sel,showing,routes.map(r=>r.key),!!RUN,OUTL.length,{...localStorage},scrollY,[...document.querySelectorAll('.side,dialog,.hb')].map(e=>e.scrollTop)])}"""
# when a press changed nothing that lasts, the page is put back by hand, which is much faster than opening it again
SAME = "()=>JSON.stringify([S,routes.map(r=>r.key),!!RUN||!!BACKRUN,G&&G.segs.length,!!user,Object.keys(localStorage).length,(localStorage.getItem('lr:saved')||'').length,start,HP,document.body.className,OUTL.length&&0])"
BACK = "()=>{document.querySelectorAll('dialog[open]').forEach(d=>d.close());if(TOUR)tourEnd(1);stepOff();selT=pin=null;showing='loop';preview=-1;$('q').value='';$('tip').hidden=true;$('toast').hidden=true;document.querySelectorAll('details[open]').forEach(d=>d.open=false);if(!$('pbox').hidden)$('pch').click();OUTL.length=0;CMP=false;sel=0;userPicked=false;refresh();land(true);showRoute(routes[0]);scrollTo({top:0,behavior:'instant'});document.querySelector('.side').scrollTop=0;if(document.activeElement)document.activeElement.blur()}"
# what must always be true, whatever was pressed
RIGHT = "()=>{const e=[];" + IN.replace('const ds', 'const open=!!document.querySelector("dialog[open]"),ds') + """const T=document.body.classList.contains('tour'),on=q=>[...document.querySelectorAll(q)].filter(b=>b.getAttribute('aria-pressed')==='true');
 if($('mw').classList.contains('busy')&&!active)e.push('still looks busy');if(!open&&!T&&document.querySelector('main.app').inert)e.push('the page is left locked');if(!!RUN!==document.body.classList.contains('run'))e.push('a run and its screen don’t match');
 if(!RUN){if(on('.gr [data-g]').map(b=>+b.dataset.g).join()!==String(GND()))e.push('Run on shows the wrong choice');if(on('[data-mode]').map(b=>b.dataset.mode).join()!==S.mode)e.push('Time or Distance shows the wrong choice')}
 if(G&&!active){if(S.road&&G.segs.some(s=>!s.st)||!S.streets&&G.segs.some(s=>s.st))e.push('the network doesn’t fit Run on');if(start!==null&&!G.adj[start])e.push('the start is off the map');for(const r of RUN?[]:routes)if(S.road&&r.path.some(([s])=>!s.st)||!S.streets&&r.path.some(([s])=>s.st))e.push('a route doesn’t fit Run on')}
 if(!RUN&&routes.length&&!routes[sel])e.push('no route is chosen');if(showing==='trail'&&!selT||showing==='pin'&&!pin)e.push('a pop-up without its place');if(![V.x,V.y,V.z].every(isFinite))e.push('the map is lost');if(document.documentElement.scrollWidth>innerWidth+1)e.push('the page is wider than the screen');
 const w=document.body.innerText.match(/.{0,30}(undefined|NaN|\\[object|Infinity).{0,20}/);if(w)e.push('shows '+w[0]);
 if(!T)for(const b of all){if(b.tagName!=='BUTTON'||b.disabled||b.closest('.pop,.legend'))continue;const at=()=>{const r=b.getBoundingClientRect(),h=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);return !!h&&(b===h||b.contains(h))};if(at())continue;const y=scrollY,k=[...document.querySelectorAll('.side,dialog,.hb')].map(q=>[q,q.scrollTop]);
  const ok=['center','end','nearest'].some(block=>{b.scrollIntoView({block,behavior:'instant'});return at()})||[.6,.7,.78].some(f=>{scrollBy({top:b.getBoundingClientRect().top-innerHeight*f,behavior:'instant'});return at()});scrollTo({top:y,behavior:'instant'});for(const [q,t] of k)q.scrollTop=t;if(!ok&&!(b.closest('#mw')&&(showing!=='loop'||!$('toast').hidden)))e.push('out of reach: '+(b.id||b.innerText.slice(0,25)))}
 return e}"""

def new(b, u, hash, init, size, touch, scheme='light'):
    c = b.new_context(viewport=dict(width=size[0], height=size[1]), is_mobile=touch, has_touch=touch, color_scheme=scheme, timezone_id='America/Los_Angeles', accept_downloads=True, service_workers='block', geolocation=dict(latitude=47.68, longitude=-122.335), permissions=['geolocation'])
    c.route('**/*', lambda r: outside(r)); c.add_init_script(QUIET + LOG + init); p = c.new_page(); p.errors = []; p.got = []
    p.on('pageerror', lambda e: p.errors.append(str(e)[:200])); p.on('download', lambda d: p.got.append('file')); p.on('filechooser', lambda f: p.got.append('file')); p.on('dialog', lambda d: (p.got.append('question'), d.dismiss()))
    p.goto(u + ('#' + hash if hash else '')); p.wait_for_function(READY, timeout=60000); p.wait_for_timeout(250)
    if init is ACCOUNT: p.wait_for_function("!!user&&profOk", timeout=20000)
    return c, p

def press(p, e, kind, touch):
    if kind.startswith('SELECT'): e.select_option(index=e.evaluate("e=>[...e.options].findIndex((o,i)=>i!==e.selectedIndex&&!o.disabled)"), timeout=5000)
    elif kind == 'INPUTrange': e.focus(); p.keyboard.press('ArrowRight')
    elif kind in ('INPUTtext', 'INPUTemail'): e.click(timeout=5000); p.keyboard.type('6')
    else: (e.tap if touch else e.click)(timeout=5000)

def every(names, size, touch):
    """Press everything on these screens, each time from a fresh start; what is on several of them once, except the main button (gb), which changes. Gives back the number of presses and what went wrong."""
    n = 0; bad = []; seen = set()
    with site() as u, browser() as b:
        if 'plan' not in names:
            c, p = new(b, u, link(), '', size, touch); seen = {x['k'] for x in p.evaluate(LIST)} - {'gb'}; c.close()
        for name in names:
            hash, init, steps = SCREENS[name]
            def there():
                c, p = new(b, u, hash, init, size, touch)
                for s in steps: p.evaluate(s if s.startswith('()') else '()=>{' + s + '}'); p.wait_for_timeout(120)
                p.wait_for_function("!active", timeout=30000); p.wait_for_timeout(350); return c, p, p.evaluate(LIST)
            def ready_there():
                for s in steps: p.evaluate(s if s.startswith('()') else '()=>{' + s + '}'); p.wait_for_timeout(60)
                p.wait_for_function("!active", timeout=30000); p.wait_for_timeout(250); return p.evaluate(LIST)
            c, p, todo = there(); base = p.evaluate(SAME); wrong = p.evaluate(RIGHT); bad += [f'{name}: {w}' for w in wrong]; used = False; soft = init != RUN and name not in ('first visit', 'no route fits')
            todo = [x for x in todo if x['k'] not in seen]; seen |= {x['k'] for x in todo} - {'gb'}
            for x in todo:
                say = f"{name}: “{x['lab'] or x['k']}”"
                if not x['lab']: bad.append(say + ' has no name')
                if x['off']: continue
                if used:
                    if soft and p.evaluate(SAME) == base: p.evaluate(BACK); p.got.clear(); now = ready_there()
                    else: now = []
                    if x['k'] not in [y['k'] for y in now]: c.close(); c, p, now = there()
                    x = next((y for y in now if y['k'] == x['k']), x)
                used = True; n += 1; e = p.locator(f'[data-no="{x["i"]}"]')
                try:
                    e.scroll_into_view_if_needed(timeout=5000); before = p.evaluate(STATE); press(p, e, x['t'], touch)
                    if not x['on'] and x['k'] not in ('fit', 'cretry'):  # the whole route is on the map already; and there's no server to try again
                        for _ in range(20):
                            p.wait_for_timeout(100)
                            if p.got or p.evaluate(STATE) != before: break
                        else: bad.append(say + ' did nothing')
                    p.wait_for_function("!active", timeout=30000)
                except Exception as err: bad.append(f'{say} can’t be pressed: {str(err)[:160]}')
                bad += [f'{say}: {w}' for w in p.errors + [o for o in p.evaluate("OUTL") if o.startswith('REJECT')]]
            c.close()
    return n, bad

def side_by_side(jobs):
    with ThreadPoolExecutor(3) as t: got = [f.result() for f in [t.submit(*j) for j in jobs]]
    bad = [w for _, l in got for w in l]; assert not bad, f'{len(bad)} problems: ' + '; '.join(bad[:8]); return sum(n for n, _ in got)

def test_every_button_on_a_phone():
    """every button, link and field on every screen of a phone does something and can be reached"""
    a = list(SCREENS); runs = a[a.index('run'):]; one = ['more options', 'settings', 'settings signed in']; l = [s for s in a if s not in runs + one + ['plan']]
    return f"{side_by_side([(every, g, (390, 844), True) for g in (['plan'], one[:1] + l[::3], one[1:], runs[:3], runs[3:], l[1::3], l[2::3])])} presses"

def test_every_button_on_a_computer():
    """the same on a computer, for the screens that look different there"""
    return f"{side_by_side([(every, l, (1280, 860), False) for l in (['plan'], ['trail', 'trail in all road', 'steps'], ['spot', 'compare', 'no route fits'])])} presses"

def mix(seeds, steps=22):
    bad = []; n = 0
    with site() as u, browser() as b:
        for seed in seeds:
            R = random.Random(seed); touch = R.random() < .6; size = R.choice([(390, 844), (320, 568), (740, 360)] if touch else [(1280, 860), (900, 700)]); did = []
            c, p = new(b, u, link(R.choice(['park', 'suburb', 'hills'])).replace('st=0', 'st=' + R.choice('012')), RUN + (ACCOUNT if R.random() < .3 else ''), size, touch, R.choice(['light', 'dark']))
            for k in range(steps):
                x = R.random(); r = R.random()
                try:
                    if x < .72:
                        w = p.evaluate("r=>{" + IN + "const l=all.filter(e=>!e.matches(':disabled')&&!/^set(acc|wipe)$/.test(e.id)),e=l[Math.floor(r*l.length)];document.querySelectorAll('[data-no]').forEach(q=>delete q.dataset.no);if(!e)return null;e.dataset.no='x';return [e.tagName+(e.tagName==='INPUT'?e.type:''),(e.id||e.innerText||'').slice(0,24)]}", r)
                        if w: did.append(w[1]); e = p.locator('[data-no="x"]'); p.set_default_timeout(1500); press(p, e, w[0], touch); n += 1
                        if w and R.random() < .15 and w[0] == 'BUTTON': (e.tap if touch else e.click)(timeout=300)
                    elif x < .84: did.append('map'); p.evaluate("([a,b,t])=>{if(!document.querySelector('dialog[open]')&&!TOUR)onClick(W*a,H*b,t)}", [r, R.random(), touch])
                    elif x < .92: did.append('move'); p.evaluate("([a,b,z])=>{if(TOUR)return;V.x+=W*a/sc();V.y+=H*b/sc();V.z=Math.max(12,Math.min(18,V.z+z));moved=true;showSA();redraw()}", [r - .5, R.random() - .5, R.choice([0, 0, 1, -1])])
                    elif x < .96: did.append('Escape'); p.keyboard.press('Escape')
                    else: did.append('run on'); p.evaluate("()=>{if(RUN&&RUN.t)for(let i=0;i<25;i++)go(spotAt(RUN.r,Math.min(RUN.r.dist,(RUN.at||0)+.01)),5)}")
                except Exception as err:
                    if 'imeout' not in str(err) and 'not attached' not in str(err): bad.append(f'mix {seed}: {str(err)[:160]}')
                if k % 6 == 5 or k == steps - 1:
                    p.wait_for_function("!active", timeout=30000)
                    for _ in range(4):
                        p.wait_for_timeout(500); wrong = p.evaluate(RIGHT)
                        if not wrong: break
                    wrong += p.errors + [o for o in p.evaluate("OUTL") if o.startswith('REJECT')]
                    if wrong: bad.append(f'mix {seed} on {size}: {wrong[:2]} after {did[-6:]}'); break
            c.close()
    return n, bad

def test_random_mixes():
    """long random mixes of buttons, map taps, map moves and Escape never break the page"""
    return f"{side_by_side([(mix, range(i, 12, 3)) for i in range(3)])} presses"

if __name__ == '__main__': main(globals())
