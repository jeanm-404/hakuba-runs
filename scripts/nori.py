import asyncio, os
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as pw:
        b=await pw.chromium.launch(channel="chrome",headless=True,proxy={"server":os.environ["HTTPS_PROXY"],"bypass":"127.0.0.1,localhost"},
            args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"])
        ctx=await b.new_context(viewport={"width":390,"height":760},device_scale_factor=2); pg=await ctx.new_page()
        errs=[]; pg.on("pageerror",lambda e: errs.append(str(e)[:300])); pg.on("console",lambda m: errs.append("console: "+m.text[:200]) if m.type=="error" and "favicon" not in m.text and "404" not in m.text else None)
        await pg.goto("http://127.0.0.1:8765/index.html",wait_until="load"); await pg.wait_for_timeout(18000)
        await pg.click("#chips .chip[data-area='5']"); await pg.wait_for_timeout(12000); await pg.screenshot(path="data/nori_1.png")
        await pg.evaluate("()=>document.querySelectorAll('#list .row-main')[0].click()"); await pg.wait_for_timeout(12000); await pg.screenshot(path="data/nori_2.png")
        await pg.click("#dClose"); await pg.wait_for_timeout(1500)
        for _ in range(4):
            await pg.mouse.move(195,300); await pg.mouse.wheel(0,-400); await pg.wait_for_timeout(700)
        await pg.wait_for_timeout(9000); await pg.screenshot(path="data/nori_3.png")
        print("errors:",errs)
        await b.close()
asyncio.run(main())
