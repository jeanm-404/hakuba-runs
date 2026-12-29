import asyncio, os, json, sys
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as pw:
        b=await pw.chromium.launch(channel="chrome",headless=True,proxy={"server":os.environ["HTTPS_PROXY"],"bypass":"127.0.0.1,localhost"},
            args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"])
        ctx=await b.new_context(viewport={"width":390,"height":700},device_scale_factor=1); pg=await ctx.new_page()
        pg.on("console",lambda m: print("LOG",m.text[:300]) if "DBG" in m.text else None)
        await pg.goto("http://127.0.0.1:8765/index.html",wait_until="load")
        idle="()=>window.__map&&window.__map.loaded()&&!window.__map.isMoving()&&!window.__flying()"
        await pg.wait_for_function(idle,timeout=90000)
        await pg.click("#chips .chip[data-area='0']"); await pg.wait_for_timeout(500); await pg.wait_for_function(idle,timeout=90000); await pg.wait_for_timeout(800)
        await pg.evaluate("()=>document.querySelector('#list .row-main').click()"); await pg.wait_for_timeout(600); await pg.wait_for_function(idle,timeout=90000); await pg.wait_for_timeout(1500)
        r=await pg.evaluate("""()=>{const m=window.__map; return {c:m.getCenter().toArray(),z:m.getZoom(),elev:m.transform.elevation,q:m.queryTerrainElevation(m.getCenter()),freeze:m._elevationFreeze,pad:m.getPadding()}}""")
        print(json.dumps(r,indent=1))
        await pg.screenshot(path="data/dbg.png")
        await b.close()
asyncio.run(main())
