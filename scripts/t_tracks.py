# The private layer: nothing without the code, opens with the link, stays on this device, pasted code, saved by the home screen app only with the code. Needs data/tracks/key.txt (not in git).
import json, os, shutil, socket, tempfile
from t_offline import INIT, serve, SITE, ROOT
KEY=os.path.join(ROOT,"data","tracks","key.txt")
ST="()=>[tTracks.hidden,tTracks.getAttribute('aria-pressed'),window.__map.getLayer('tracks')?window.__map.getLayoutProperty('tracks','visibility'):'no layer',!!localStorage.getItem('hakuba-runs.v1.tracks')]"
async def tracks(s,settle,OUT,HOOK,GPU):
    if not os.path.exists(KEY): s.say("no code on this machine: skipped"); return
    k=open(KEY).read().strip(); bad=("A" if k[0]!="A" else "B")+k[1:]; page=open(SITE+"/index.html",encoding="utf-8").read(); assert k not in page and "Ski tracks:" not in page
    asked=[]
    async def none(r): await r.fulfill(status=200,content_type="application/json",headers={"Access-Control-Allow-Origin":"*"},body="[]")
    async def go(ctx,url):
        pg=await ctx.new_page(); pg.on("pageerror",lambda e: s.errs.append("pageerror: "+str(e)[:300])); pg.on("request",lambda r: "/extra/" in r.url and asked.append(r.url.split("/")[-1]))
        await pg.goto(url,wait_until="load"); await pg.wait_for_function("()=>window.__map&&window.__map.loaded()",timeout=60000); await pg.wait_for_timeout(3600); return pg
    async def phone():
        ctx=await s.b.new_context(viewport={"width":390,"height":760},device_scale_factor=2,has_touch=True,is_mobile=True); await ctx.add_init_script(HOOK); await ctx.route("https://*.supabase.co/**",none); return ctx
    base=f"http://127.0.0.1:{s.port}/index.html"; ctx=await phone()
    pg=await go(ctx,base); a=await pg.evaluate(ST); s.say("no code:",a,"asked for",asked,"manifest",await pg.locator("link[rel=manifest]").count()); assert a==[True,"false","no layer",False] and not asked and await pg.locator("link[rel=manifest]").count()==1; await pg.close()
    pg=await go(ctx,base+"#tracks="+bad); a=await pg.evaluate(ST); s.say("wrong code:",a); assert a==[True,"false","no layer",False]; await pg.close()
    pg=await go(ctx,base+"#tracks="+k); a=await pg.evaluate(ST); s.say("private link:",a); assert a==[False,"true","visible",True] and await pg.locator("link[rel=manifest]").count()==0
    await pg.evaluate("()=>window.__map.jumpTo({center:[137.782,36.690],zoom:13.35,pitch:62,bearing:-78})"); await settle(pg,900); await pg.screenshot(path=f"{OUT}/m_tracks.png"); t=await pg.evaluate("()=>Object.values(window.__map.style.sourceCaches.tracks._tiles).map(t=>t.state)"); s.say("tiles",len(t),set(t),"credit:",await pg.evaluate("()=>document.querySelector('.maplibregl-ctrl-attrib-inner').textContent.includes('Ski tracks:')")); assert t and set(t)=={"loaded"}
    await pg.tap("#tTracks"); await pg.wait_for_timeout(300); assert (await pg.evaluate(ST))[1:3]==["false","none"]; await pg.close()
    pg=await go(ctx,base); a=await pg.evaluate(ST); s.say("opened again without the link, last left off:",a); assert a==[False,"false","none",True]; await pg.tap("#tTracks"); await pg.wait_for_timeout(300); assert (await pg.evaluate(ST))[1:3]==["true","visible"]; await ctx.close()
    ctx=await phone(); pg=await go(ctx,base); pg.on("dialog",lambda d: s.loop.create_task(d.accept(f"https://example.test/x/#tracks={k}"))); hold="n=>{const b=document.getElementById('tSteep');b.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}));setTimeout(()=>b.dispatchEvent(new PointerEvent('pointerup',{bubbles:true})),n);}"
    await pg.evaluate(hold,300); await pg.wait_for_timeout(1300); assert (await pg.evaluate(ST))[0]; await pg.evaluate(hold,1500); await pg.wait_for_timeout(2500); a=await pg.evaluate(ST); s.say("link pasted after holding slope angle:",a); assert a==[False,"true","visible",True]
    await pg.evaluate("()=>document.getElementById('tSteep').click()"); await pg.evaluate("()=>document.getElementById('tSteep').click()"); await pg.wait_for_timeout(300); s.say("slope angle still works:",await pg.get_attribute("#tSteep","aria-pressed")); assert await pg.get_attribute("#tSteep","aria-pressed")=="true"; await ctx.close()
    q=socket.socket(); q.bind(("127.0.0.1",0)); port=q.getsockname()[1]; q.close(); tmp=tempfile.mkdtemp(prefix="hakuba-trk-"); srv=serve(port,SITE); L=json.load(open(SITE+"/offline.json")); ex=sum(f.startswith("extra/") for f in L)
    try:
        async def app():
            c=await s.pw.chromium.launch_persistent_context(tmp,channel="chrome",headless=True,viewport={"width":390,"height":760},device_scale_factor=2,has_touch=True,is_mobile=True,args=GPU+["--ignore-gpu-blocklist"]); await c.add_init_script(HOOK); await c.add_init_script(INIT); return c
        n="async()=>(await (await caches.open('hakuba-map')).keys()).length"; c=await app(); await c.route("https://*.supabase.co/**",none); pg=await go(c,f"http://127.0.0.1:{port}/#tracks={k}"); await pg.wait_for_function("()=>/Saved for/.test(save.innerText)",timeout=90000); m=await pg.evaluate(n); s.say("home screen app with the code keeps",m,"files,",ex,"of them for this layer"); assert ex and m==len(L)+2; await c.close(); srv.kill(); srv.wait()
        c=await app(); pg=await go(c,f"http://127.0.0.1:{port}/#tracks={k}"); await pg.evaluate("()=>window.__map.jumpTo({center:[137.7885,36.7035],zoom:15,pitch:55,bearing:-150})"); await settle(pg,900); t=await pg.evaluate("()=>Object.values(window.__map.style.sourceCaches.tracks._tiles).map(t=>t.state)"); a=await pg.evaluate(ST); s.say("server gone:",a,"tiles",len(t),set(t)); assert a==[False,"true","visible",True] and set(t)=={"loaded"}; await pg.screenshot(path=f"{OUT}/m_tracks_offline.png"); await c.close()
    finally: srv.kill(); shutil.rmtree(tmp,ignore_errors=True)
