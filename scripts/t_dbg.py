import asyncio, os, subprocess, sys, time
from playwright.async_api import async_playwright
async def main():
    srv=subprocess.Popen([sys.executable,"-I","-m","http.server","8765","--bind","127.0.0.1","--directory","/home/claude/hakuba/site"],cwd="/tmp",stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); time.sleep(1)
    try:
      async with async_playwright() as pw:
        b=await pw.chromium.launch(channel="chrome",headless=True,proxy={"server":os.environ["HTTPS_PROXY"],"bypass":"127.0.0.1,localhost"},args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"])
        ctx=await b.new_context(viewport={"width":390,"height":760},device_scale_factor=2); await ctx.add_init_script("""Object.defineProperty(window,'maplibregl',{configurable:true,set(v){const M=v.Map;v.Map=class extends M{constructor(...a){super(...a);window.__map=this;}};Object.defineProperty(window,'maplibregl',{value:v,writable:true,configurable:true});},get(){return undefined;}});"""); pg=await ctx.new_page(); out=[]
        pg.on("response",lambda r: out.append(f"{r.status} {r.url}") if r.status>=400 else None)
        pg.on("pageerror",lambda e: out.append("pageerror: "+str(e)[:600])); pg.on("console",lambda m: out.append(m.type+": "+m.text[:300]) if m.type in("error","warning") else None)
        await pg.goto("http://127.0.0.1:8765/index.html",wait_until="load"); await pg.wait_for_timeout(6000)
        for o in out[:12]: print(o)
        print(await pg.evaluate("""()=>{const m=window.__map;if(!m)return 'no map';const sc=m.style.sourceCaches||m.style.tileManagers;return JSON.stringify({loaded:m.loaded(),style:m.isStyleLoaded(),tiles:m.areTilesLoaded(),moving:m.isMoving(),src:Object.fromEntries(Object.entries(sc).map(([k,v])=>[k,v.loaded()+' '+Object.values(v._tiles).map(t=>t.tileID.canonical.z+':'+t.state).join(',').slice(0,120)]))})}"""))
        await pg.screenshot(path="data/t/dbg.png"); await b.close()
    finally: srv.terminate()
asyncio.run(main())
