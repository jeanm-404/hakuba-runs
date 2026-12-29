import asyncio, os, json, sys
from playwright.async_api import async_playwright
from PIL import Image
POSES=json.loads(sys.argv[1]); VP=json.loads(sys.argv[2]); OUT=sys.argv[3]
async def main():
    async with async_playwright() as pw:
        b=await pw.chromium.launch(channel="chrome",headless=True,proxy={"server":os.environ["HTTPS_PROXY"],"bypass":"127.0.0.1,localhost"},
            args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"])
        ctx=await b.new_context(viewport=VP,device_scale_factor=1); pg=await ctx.new_page()
        await pg.goto("http://127.0.0.1:8765/index.html",wait_until="load")
        await pg.wait_for_function("()=>window.__map&&window.__map.loaded()&&!window.__map.isMoving()&&!window.__flying()",timeout=90000)
        ims=[]
        for i,p in enumerate(POSES):
            await pg.evaluate("(p)=>{const m=window.__map;m.stop();m.jumpTo(p);}",p)
            try: await pg.wait_for_function("()=>window.__map.loaded()&&window.__map.areTilesLoaded()",timeout=60000)
            except Exception: print("timeout",i)
            await pg.wait_for_timeout(900)
            f=f"data/pose_{i}.png"; await pg.screenshot(path=f); ims.append(Image.open(f))
        w=sum(i.width for i in ims); sheet=Image.new("RGB",(w,ims[0].height)); x=0
        for im in ims: sheet.paste(im,(x,0)); x+=im.width
        sheet.save(OUT); print(sheet.size)
        await b.close()
asyncio.run(main())
