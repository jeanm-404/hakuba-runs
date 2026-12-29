import asyncio, os, json
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as pw:
        b=await pw.chromium.launch(channel="chrome",headless=True,proxy={"server":os.environ["HTTPS_PROXY"],"bypass":"127.0.0.1,localhost"},
            args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"])
        ctx=await b.new_context(viewport={"width":390,"height":700},device_scale_factor=1); pg=await ctx.new_page()
        errs=[]; pg.on("pageerror",lambda e: errs.append(str(e)[:300]))
        await pg.goto("http://127.0.0.1:8765/index.html",wait_until="load")
        idle="()=>window.__map&&window.__map.loaded()&&!window.__map.isMoving()&&!window.__flying()"
        await pg.wait_for_function(idle,timeout=90000)
        await pg.click("#chips .chip[data-area='1']"); await pg.wait_for_timeout(400); await pg.wait_for_function(idle,timeout=90000); await pg.wait_for_timeout(1200)
        # tap a run on the mountain: project the midpoint of the top Tsugaike run
        pt=await pg.evaluate("""async()=>{const rs=await (await fetch('runs.json')).json(); const r=rs.find(x=>x.n==='Uma-no-se Course'); const c=r.c[Math.floor(r.c.length/2)];
            const p=window.__map.project(c); const box=document.getElementById('map').getBoundingClientRect(); return {x:p.x+box.left,y:p.y+box.top,id:r.id,top:r.top,bot:r.bot}}""")
        await pg.mouse.click(pt["x"],pt["y"]); await pg.wait_for_timeout(900)
        d=await pg.evaluate("()=>({open:!document.getElementById('detail').hidden,name:document.getElementById('dName').textContent,top:document.getElementById('sTop').textContent,meta:document.getElementById('dMeta').textContent})")
        print("tap run ->",d,"expected top",pt["top"])
        await pg.click("#dSave"); await pg.wait_for_timeout(300); await pg.click("#dClose"); await pg.wait_for_timeout(900)
        # tap bare mountain: altitude probe vs MapLibre's own terrain query
        r=await pg.evaluate("""async()=>{const m=window.__map; const box=document.getElementById('map').getBoundingClientRect(); const x=60,y=150; const ll=m.unproject([x,y]);
            return {x:x+box.left,y:y+box.top,q:m.queryTerrainElevation(ll),ll:ll.toArray()}}""")
        await pg.mouse.click(r["x"],r["y"]); await pg.wait_for_timeout(1200)
        pr=await pg.evaluate("()=>{const e=document.querySelector('.probe span');return e&&e.textContent}")
        print("probe label:",pr,"| library terrain query: %.0f m at"%r["q"],[round(v,4) for v in r["ll"]])
        await pg.click("#tabFav"); await pg.wait_for_timeout(300)
        fav=await pg.evaluate("()=>({count:document.getElementById('favCount').textContent,rows:[...document.querySelectorAll('#list .row-name')].map(e=>e.textContent)})"); print("favorites tab:",fav)
        await pg.screenshot(path="data/interact_1.png")
        await pg.reload(wait_until="load"); await pg.wait_for_function(idle,timeout=90000)
        fav2=await pg.evaluate("()=>document.getElementById('favCount').textContent"); print("after reload favorites:",fav2)
        # summit check: elevation files vs surveyed heights
        pk=await pg.evaluate("""async()=>{const m=window.__map; m.jumpTo({center:[137.757,36.70],zoom:11.6,pitch:0,bearing:0}); await new Promise(r=>m.once('idle',r));
            return [[137.75856,36.75852,2932],[137.75272,36.6584,2814],[137.75461,36.68718,2696]].map(p=>[p[2],Math.round(m.queryTerrainElevation([p[0],p[1]]))])}""")
        print("summits surveyed vs rendered terrain:",pk)
        print("page errors:",errs)
        await b.close()
asyncio.run(main())
