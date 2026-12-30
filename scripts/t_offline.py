# The home screen app: saves itself, survives a lost connection halfway, runs with the server gone, takes over a new version, shows your position.
import asyncio, hashlib, json, os, shutil, socket, subprocess, sys, tempfile, time
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); SITE=os.path.join(ROOT,"site")
INIT="Object.defineProperty(navigator,'standalone',{value:true});"
SLOW="""import sys,time,functools,http.server as h
class H(h.SimpleHTTPRequestHandler):
    def do_GET(s):
        if '?v=' in s.path: time.sleep(.2)
        super().do_GET()
h.ThreadingHTTPServer(('127.0.0.1',int(sys.argv[1])),functools.partial(H,directory=sys.argv[2])).serve_forever()"""
def serve(port,folder,slow=False):
    p=subprocess.Popen([sys.executable,"-I"]+(["-c",SLOW,str(port),folder] if slow else ["-m","http.server",str(port),"--bind","127.0.0.1","--directory",folder]),cwd="/tmp",stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    for _ in range(50):
        try: socket.create_connection(("127.0.0.1",port),.2).close(); return p
        except OSError: time.sleep(.1)
    raise RuntimeError("no server")
async def offline(s,settle,OUT,HOOK,GPU):
    q=socket.socket(); q.bind(("127.0.0.1",0)); port=q.getsockname()[1]; q.close(); tmp=tempfile.mkdtemp(prefix="hakuba-off-"); url=f"http://127.0.0.1:{port}/"; srv=None
    async def app(net=True):                       # a real relaunch: the browser is closed and opened again on the same profile
        ctx=await s.pw.chromium.launch_persistent_context(tmp+"/p",channel="chrome",headless=True,viewport={"width":390,"height":760},device_scale_factor=2,has_touch=True,is_mobile=True,
            permissions=["geolocation"],geolocation={"longitude":137.8,"latitude":36.6975,"accuracy":40},args=GPU+["--ignore-gpu-blocklist"]+([] if net else ["--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"]))
        await ctx.add_init_script(HOOK); await ctx.add_init_script(INIT)
        async def none(r): await r.fulfill(status=200,content_type="application/json",headers={"Access-Control-Allow-Origin":"*"},body="[]")
        if net: await ctx.route("https://*.supabase.co/**",none)
        pg=ctx.pages[0]; pg.on("pageerror",lambda e: s.errs.append("pageerror: "+str(e)[:300])); await pg.goto(url,wait_until="load"); await pg.wait_for_function("()=>window.__map&&window.__map.loaded()",timeout=60000); return ctx,pg
    pill="()=>save.hidden?'':save.innerText"; kept="async()=>(await (await caches.open('hakuba-map')).keys()).length"
    look="()=>[...['hi','fine','rawhi','rawfine','steep','face'].map(k=>[k,Object.values(window.__map.style.sourceCaches[k]._tiles).map(t=>t.state)]).filter(a=>a[1].length).map(a=>a[0]+' '+[...new Set(a[1])].join('/')+' '+a[1].length)]"
    try:
        n=sum(not f.startswith("extra/") for f in json.load(open(SITE+"/offline.json")));      # the private layer is only for those who have its code
        srv=serve(port,SITE,True); t=time.time(); ctx,pg=await app()
        await pg.wait_for_function("()=>/ [3-9]\\d of/.test(save.innerText)",timeout=60000,polling=30); srv.kill(); srv.wait(); s.say("cut off at:",await pg.evaluate(pill))
        await pg.wait_for_function("()=>/Waiting/.test(save.innerText)",timeout=30000); s.say("without a server:",await pg.evaluate(pill)); await pg.screenshot(path=f"{OUT}/m_saving.png")
        await ctx.close(); ctx,pg=await app(False); s.say("opened half saved, no server:",await pg.title()); await ctx.close()          # the page itself is saved first
        srv=serve(port,SITE,True); ctx,pg=await app(); a=await pg.evaluate(pill); s.say("next launch goes on from:",a); assert a.startswith("Saving map") and int(a.split("· ")[1].split()[0])>=25
        await pg.click("#save"); await pg.wait_for_timeout(700); a=await pg.evaluate(pill); await pg.wait_for_timeout(900); b=await pg.evaluate(pill); s.say("paused:",b); assert a==b and "Paused" in b; await pg.click("#save")
        await pg.wait_for_function("()=>/Saved for/.test(save.innerText)",timeout=90000); k=await pg.evaluate(kept); s.say(f"saved after {time.time()-t:.0f} s, files kept:",k,"of",n); assert k==n+2; await ctx.close()
        srv.kill(); srv.wait(); srv=None
        ctx,pg=await app(False); await pg.wait_for_timeout(4200); assert await pg.evaluate("()=>fetch('offline.json',{cache:'no-store'}).then(()=>1,()=>0)")==0
        await settle(pg); assert await pg.is_hidden("#save") and await pg.is_hidden("#note"); await pg.screenshot(path=f"{OUT}/m_offline_home.png")
        for name,view,tint,z in [("snow","snow","",16.9),("photo","bare","",16.9),("photo steep","bare","#tSteep",14.6),("snow facing","snow","#tFace",12.5)]:
            await pg.click(f'#seg [data-view="{view}"]')
            if tint: await pg.click(tint)
            await pg.evaluate("z=>window.__map.jumpTo({center:[137.8262,36.7006],zoom:z,pitch:55,bearing:-95})",z); await settle(pg,900); a=await pg.evaluate(look); s.say("offline,",name,a); assert a and all(" loaded " in v for v in a)
            await pg.screenshot(path=f"{OUT}/m_offline_{name.replace(' ','_')}.png")
        await pg.click("#tHere"); await pg.wait_for_timeout(2600); await settle(pg); where="()=>{const r=document.querySelector('.me').getBoundingClientRect(),m=document.getElementById('map').getBoundingClientRect(),c=window.__map.getCenter();return [r.left+r.width/2-m.left-m.width/2,r.top+r.height/2-m.top-m.height/2,c.lng,c.lat,tHere.className]}"
        a=await pg.evaluate(where); s.say("position, offline:",[round(v,4) if not isinstance(v,str) else v for v in a]); assert abs(a[0])<4 and abs(a[1])<8 and abs(a[2]-137.8)<1e-4 and abs(a[3]-36.6975)<1e-4 and a[4]=="follow"; await pg.screenshot(path=f"{OUT}/m_offline_here.png")
        await ctx.set_geolocation({"longitude":137.803,"latitude":36.699,"accuracy":8}); await pg.wait_for_timeout(1800); a=await pg.evaluate(where); assert abs(a[2]-137.803)<1e-4,a
        await pg.evaluate("()=>window.__map.fire('dragstart')"); await ctx.set_geolocation({"longitude":137.806,"latitude":36.699,"accuracy":8}); await pg.wait_for_timeout(1500); a=await pg.evaluate(where); s.say("after a drag the map stays put, the dot moves:",[round(v) for v in a[:2]],repr(a[4])); assert abs(a[2]-137.803)<1e-4 and abs(a[0])+abs(a[1])>20 and a[4]==""
        await pg.click("#tHere"); await pg.wait_for_timeout(1200); a=await pg.evaluate(where); assert abs(a[2]-137.806)<1e-4 and a[4]=="follow"; await pg.click("#tHere"); assert await pg.locator(".me").count()==0
        await ctx.set_geolocation({"longitude":139.7,"latitude":35.68}); await pg.click("#tHere"); await pg.wait_for_timeout(900); s.say("in Tokyo:",await pg.inner_text("#nTitle"),"| button on:",await pg.get_attribute("#tHere","aria-pressed")); assert await pg.is_visible("#note"); await ctx.close()
        new=tmp+"/site"; os.mkdir(new)                                                                                         # a new version: one changed page, everything else the same
        for f in os.listdir(SITE):
            if f not in ("index.html","offline.json"): os.symlink(os.path.join(SITE,f),os.path.join(new,f))
        h=open(SITE+"/index.html",encoding="utf-8").read().replace("<title>Hakuba runs</title>","<title>Hakuba runs 2</title>"); open(new+"/index.html","w",encoding="utf-8").write(h)
        L=json.load(open(SITE+"/offline.json")); L["index.html"]=[hashlib.sha256(h.encode()).hexdigest()[:16],len(h.encode())]; json.dump(L,open(new+"/offline.json","w"))
        srv=serve(port,new); ctx,pg=await app(); a=await pg.title(); await pg.wait_for_function("async h=>{const r=await (await caches.open('hakuba-map')).match(new URL('kept/active',location.href));return (await r.json())['index.html']===h}",arg=L["index.html"][0],timeout=20000); await pg.wait_for_timeout(500); k=await pg.evaluate(kept); await ctx.close(); srv.kill(); srv.wait(); srv=None
        ctx,pg=await app(False); b=await pg.title(); s.say("new version: this launch",repr(a),"| next one, offline",repr(b),"| files kept",k); assert (a,b,k)==("Hakuba runs","Hakuba runs 2",n+2); await ctx.close()
        ctx=await s.b.new_context(viewport={"width":390,"height":760}); srv=serve(port,SITE); pg=await ctx.new_page(); await pg.goto(url); await pg.wait_for_timeout(3000); k=await pg.evaluate("async()=>[(await caches.keys()).length,(await navigator.serviceWorker.getRegistrations()).length]"); s.say("in a normal browser tab nothing is saved:",k); assert k==[0,0]; await ctx.close()
    finally:
        if srv: srv.kill()
        shutil.rmtree(tmp,ignore_errors=True)
