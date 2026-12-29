import asyncio, os, json
from playwright.async_api import async_playwright
HOOK="""Object.defineProperty(window,'maplibregl',{configurable:true,set(v){const M=v.Map;v.Map=class extends M{constructor(...a){super(...a);window.__map=this;}};Object.defineProperty(window,'maplibregl',{value:v,writable:true,configurable:true});},get(){return undefined;}});"""
async def main():
    async with async_playwright() as pw:
        b=await pw.chromium.launch(channel="chrome",headless=True,proxy={"server":os.environ["HTTPS_PROXY"],"bypass":"127.0.0.1,localhost"},
            args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"])
        ctx=await b.new_context(viewport={"width":390,"height":760},device_scale_factor=2); await ctx.add_init_script(HOOK); pg=await ctx.new_page()
        errs=[]; pg.on("pageerror",lambda e: errs.append(str(e)[:300])); pg.on("console",lambda m: errs.append("console: "+m.text[:200]) if m.type=="error" and "favicon" not in m.text and "404" not in m.text else None)
        await pg.goto("http://127.0.0.1:8765/index.html",wait_until="load")
        await pg.wait_for_function("()=>window.__map&&window.__map.loaded()",timeout=90000); await pg.wait_for_timeout(4500)
        async def view(name,cam,wait=1500):
            await pg.evaluate("(c)=>{const m=window.__map;if(c.zoom>m.getMaxZoom())m.setMaxZoom(17.6);m.jumpTo(c);}",cam)
            try: await pg.wait_for_function("()=>window.__map.loaded()&&window.__map.areTilesLoaded()",timeout=60000)
            except Exception: print("  tiles timeout",name)
            await pg.wait_for_timeout(wait); await pg.screenshot(path=f"data/c2_{name}.png")
            return await pg.evaluate("()=>{const m=window.__map,c=m.getCenter();return {z:+m.getZoom().toFixed(2),elev:Math.round(m.queryTerrainElevation(c)),tr:Math.round(m.transform.elevation),dem:Object.values(m.terrain.sourceCache.sourceCache._tiles).map(t=>t.tileID.canonical.z+':'+t.state).reduce((a,k)=>(a[k]=(a[k]||0)+1,a),{})}}")
        nori=[137.8700,36.7685]
        print("norikura z15.3",await view("nori15",{"center":nori,"zoom":15.3,"pitch":62,"bearing":-100}))
        print("norikura z16.8",await view("nori17",{"center":[137.8712,36.7690],"zoom":16.8,"pitch":50,"bearing":-100}))
        print("happo z15.2 (outside laser block)",await view("happo15",{"center":[137.8190,36.7010],"zoom":15.2,"pitch":62,"bearing":-95}))
        await pg.click("#viewBtn"); await pg.wait_for_timeout(2500)
        print("elev norikura",await view("elev_nori",{"center":nori,"zoom":14.4,"pitch":45,"bearing":-100},2500))
        print("elev valley",await view("elev_valley",{"center":[137.80,36.69],"zoom":10.6,"pitch":50,"bearing":-25},2500))
        print("errors:",errs[:6])
        await b.close()
asyncio.run(main())
