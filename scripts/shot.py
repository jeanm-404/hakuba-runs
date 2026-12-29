import asyncio, sys, os, json
from playwright.async_api import async_playwright
URL="http://127.0.0.1:8765/index.html"
async def main():
    async with async_playwright() as pw:
        b=await pw.chromium.launch(channel="chrome",headless=True,proxy={"server":os.environ["HTTPS_PROXY"],"bypass":"127.0.0.1,localhost"},
            args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist","--enable-webgl"])
        async def run(name,vp,dsf,steps):
            ctx=await b.new_context(viewport=vp,device_scale_factor=dsf,has_touch=(vp["width"]<600))
            pg=await ctx.new_page(); logs=[]
            pg.on("console",lambda m: logs.append(m.type+": "+m.text[:300]) if m.type in("error","warning") else None)
            pg.on("pageerror",lambda e: logs.append("PAGEERROR: "+str(e)[:400]))
            pg.on("requestfailed",lambda r: logs.append("REQFAIL: "+r.url[-80:]+" "+str(r.failure)[:80]))
            await pg.goto(URL,wait_until="load")
            await steps(pg,name)
            print("==",name,"logs:",len(logs)); [print("  ",l) for l in logs[:25]]
            await ctx.close()
        async def idle(pg,ms=60000):
            try: await pg.wait_for_function("()=>window.__map&&window.__map.loaded()&&!window.__map.isMoving()&&!window.__flying()",timeout=ms)
            except Exception as e: print("  idle timeout")
            await pg.wait_for_timeout(1200)
        which=sys.argv[1:] or ["m1"]
        async def mobile(pg,name):
            await idle(pg); await pg.screenshot(path=f"data/shot_{name}_1.png")
            if "m2" in which:
                await pg.click("#chips .chip[data-area='0']"); await idle(pg); await pg.screenshot(path=f"data/shot_{name}_2.png")
                await pg.evaluate("()=>document.querySelector('#list .row-main').click()"); await idle(pg); await pg.screenshot(path=f"data/shot_{name}_3.png")
                await pg.click("#dMore"); await pg.click("#dSave"); await idle(pg)
                await pg.mouse.move(200,560); await pg.wait_for_timeout(300); await pg.screenshot(path=f"data/shot_{name}_4.png")
        async def desk(pg,name):
            await idle(pg); await pg.screenshot(path=f"data/shot_{name}_1.png")
            await pg.click("#chips .chip[data-area='0']"); await idle(pg)
            await pg.evaluate("()=>document.querySelectorAll('#list .row-main')[2].click()"); await idle(pg); await pg.screenshot(path=f"data/shot_{name}_2.png")
        if "m1" in which or "m2" in which: await run("mobile",{"width":390,"height":700},2,mobile)
        if "d" in which: await run("desk",{"width":1360,"height":820},1,desk)
        await b.close()
asyncio.run(main())
