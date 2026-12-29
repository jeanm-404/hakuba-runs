import asyncio, os
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as pw:
        b=await pw.chromium.launch(channel="chrome",headless=True,proxy={"server":os.environ["HTTPS_PROXY"],"bypass":"127.0.0.1,localhost"},
            args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"])
        ctx=await b.new_context(viewport={"width":390,"height":760},device_scale_factor=2,has_touch=True,is_mobile=True); pg=await ctx.new_page()
        errs=[]; pg.on("pageerror",lambda e: errs.append(str(e)[:300])); pg.on("console",lambda m: errs.append("console: "+m.text[:200]) if m.type=="error" and "favicon" not in m.text and "404" not in m.text else None)
        await pg.goto("http://127.0.0.1:8765/index.html",wait_until="load")
        await pg.wait_for_timeout(20000); await pg.screenshot(path="data/smoke_1.png")
        await pg.tap("#chips .chip[data-area='8']"); await pg.wait_for_timeout(9000)
        await pg.evaluate("()=>document.querySelectorAll('#list .row-main')[1].click()"); await pg.wait_for_timeout(8000); await pg.screenshot(path="data/smoke_2.png")
        print("errors:",errs)
        await b.close()
asyncio.run(main())
