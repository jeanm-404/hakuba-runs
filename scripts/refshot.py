"""Open the reference projects (and my app) locally at the same Norikura camera and take screenshots."""
import asyncio, os, subprocess, sys, time, json
from playwright.async_api import async_playwright

HOOK = """Object.defineProperty(window,'maplibregl',{configurable:true,set(v){const M=v.Map;v.Map=class extends M{constructor(...a){super(...a);window.__map=this;}};Object.defineProperty(window,'maplibregl',{value:v,writable:true,configurable:true});},get(){return undefined;}});"""
OUT = "/home/claude/hakuba/data/refs"
os.makedirs(OUT, exist_ok=True)
SITES = {
    "mine": ("/home/claude/hakuba/site", 8765, "http://127.0.0.1:8765/index.html"),
    "ski": ("/home/claude/refs/Yusei0003_ski/repo", 8801, "http://127.0.0.1:8801/index.html?resort=hakuba"),
    "fallline": ("/home/claude/refs/VictorZG33_fallline/repo", 8802, "http://127.0.0.1:8802/index.html#14.2/36.7685/137.87/-100/60"),
}
CAMS = {
    "wide": {"center": [137.8700, 36.7685], "zoom": 14.2, "pitch": 60, "bearing": -100},
    "close": {"center": [137.8712, 36.7690], "zoom": 16.0, "pitch": 55, "bearing": -100},
}
which = sys.argv[1:] or list(SITES)


async def run(pw, name):
    root, port, url = SITES[name]
    srv = subprocess.Popen([sys.executable, "-I", "-m", "http.server", str(port), "--bind", "127.0.0.1", "--directory", root],
                           cwd="/tmp", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.0)
    try:
        b = await pw.chromium.launch(channel="chrome", headless=True,
                                     proxy={"server": os.environ["HTTPS_PROXY"], "bypass": "127.0.0.1,localhost"},
                                     args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        ctx = await b.new_context(viewport={"width": 390, "height": 760}, device_scale_factor=2, service_workers="block")
        await ctx.add_init_script(HOOK)
        pg = await ctx.new_page()
        errs, failed = [], {}
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        pg.on("console", lambda m: errs.append("console: " + m.text[:160]) if m.type == "error" else None)

        def onfail(r):
            h = r.url.split("/")[2] if "//" in r.url else r.url[:40]
            failed[h] = failed.get(h, 0) + 1
        pg.on("requestfailed", onfail)
        pg.on("response", lambda r: onfail(r.request) if r.status >= 400 else None)
        if name == "fallline":
            st = json.dumps({"basemap": "snow", "overlay": os.environ.get("FL_OVERLAY", "none"), "contours": False, "units": "metric", "lang": "en"})
            await ctx.add_init_script("try{localStorage.setItem('fl.settings',%s)}catch(e){}" % json.dumps(st))
            for cam, c in CAMS.items():
                await pg.goto("about:blank")
                await pg.goto(f"http://127.0.0.1:{port}/index.html#{c['zoom']}/{c['center'][1]}/{c['center'][0]}/{c['bearing']}/{c['pitch']}", wait_until="load")
                await pg.wait_for_timeout(int(os.environ.get("FL_WAIT", "30000")))
                await pg.screenshot(path=f"{OUT}/{name}_{os.environ.get('FL_OVERLAY','none')}_{cam}.png")
            print(name, "failed hosts:", failed); print(name, "errors:", errs[:6]); await b.close(); return
        await pg.goto(url, wait_until="load")
        try:
            await pg.wait_for_function("()=>window.__map&&window.__map.loaded()", timeout=90000)
        except Exception as e:
            print(name, "map did not report loaded:", str(e)[:120])
        await pg.wait_for_timeout(9000)
        await pg.screenshot(path=f"{OUT}/{name}_start.png")
        if name == "ski":
            await pg.click("#toggle-panel"); await pg.wait_for_timeout(600)
        has = await pg.evaluate("()=>!!window.__map")
        print(name, "map hooked:", has)
        for cam, c in CAMS.items():
            if has:
                await pg.evaluate("(c)=>{const m=window.__map;try{m.stop();}catch(e){};if(m.getMaxZoom()<c.zoom)m.setMaxZoom(c.zoom+1);m.jumpTo(c);}", c)
            try:
                await pg.wait_for_function("()=>window.__map.loaded()&&window.__map.areTilesLoaded()", timeout=60000)
            except Exception:
                print("  tiles timeout", name, cam)
            await pg.wait_for_timeout(6000)
            await pg.screenshot(path=f"{OUT}/{name}_{cam}.png")
            if has:
                info = await pg.evaluate("()=>{const m=window.__map;const s=m.getStyle();return {z:+m.getZoom().toFixed(2),maxZoom:m.getMaxZoom(),sources:Object.entries(s.sources).map(([k,v])=>k+':'+v.type+(v.maxzoom?'@'+v.maxzoom:'')),layers:s.layers.length}}")
                print(" ", name, cam, json.dumps(info, ensure_ascii=False)[:900])
        print(name, "failed hosts:", failed)
        print(name, "errors:", errs[:8])
        await b.close()
    finally:
        srv.terminate()


async def main():
    async with async_playwright() as pw:
        for n in which:
            await run(pw, n)

asyncio.run(main())
