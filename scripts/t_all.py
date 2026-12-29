import asyncio, os, json, subprocess, sys, time
from playwright.async_api import async_playwright
HOOK="""Object.defineProperty(window,'maplibregl',{configurable:true,set(v){const M=v.Map;v.Map=class extends M{constructor(...a){super(...a);window.__map=this;}};Object.defineProperty(window,'maplibregl',{value:v,writable:true,configurable:true});},get(){return undefined;}});"""
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); SITE=os.path.join(ROOT,"site"); OUT=os.path.join(ROOT,"data","t"); os.makedirs(OUT,exist_ok=True)
PROXY={"proxy":{"server":os.environ["HTTPS_PROXY"],"bypass":"127.0.0.1,localhost"}} if os.environ.get("HTTPS_PROXY") else {}
INFO="""()=>{const m=window.__map,c=m.getCenter();const st=id=>{const sc=m.style.sourceCaches&&m.style.sourceCaches[id]||(m.style.tileManagers&&m.style.tileManagers[id]);if(!sc)return null;return Object.values(sc._tiles).map(t=>t.tileID.canonical.z+':'+t.state).reduce((a,k)=>(a[k]=(a[k]||0)+1,a),{})};
return {z:+m.getZoom().toFixed(2),elev:Math.round(m.queryTerrainElevation(c)??-1),dem:Object.values(m.terrain.sourceCache.sourceCache._tiles).map(t=>t.tileID.canonical.z+':'+t.state).reduce((a,k)=>(a[k]=(a[k]||0)+1,a),{}),core:st('core'),hi:st('hi'),fine:st('fine'),rawhi:st('rawhi'),rawfine:st('rawfine')}}"""
async def settle(pg,ms=1200):
    try: await pg.wait_for_function("()=>window.__map.loaded()&&window.__map.areTilesLoaded()",timeout=45000)
    except Exception: print("   (tiles still loading)")
    await pg.wait_for_timeout(ms)
async def main():
    srv=subprocess.Popen([sys.executable,"-I","-m","http.server","8765","--bind","127.0.0.1","--directory",SITE],cwd="/tmp",stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); time.sleep(1)
    try:
      async with async_playwright() as pw:
        b=await pw.chromium.launch(channel="chrome",headless=True,**PROXY,args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"])
        errs=[]
        async def page(w,h,touch):
            ctx=await b.new_context(viewport={"width":w,"height":h},device_scale_factor=2,has_touch=touch,is_mobile=touch); await ctx.add_init_script(HOOK); pg=await ctx.new_page()
            pg.on("pageerror",lambda e: errs.append("pageerror: "+str(e)[:300])); pg.on("console",lambda m: errs.append("console: "+m.text[:200]) if m.type=="error" and "favicon" not in m.text and "404" not in m.text else None)
            await pg.goto("http://127.0.0.1:8765/index.html",wait_until="load"); await pg.wait_for_function("()=>window.__map&&window.__map.loaded()",timeout=90000); await pg.wait_for_timeout(4200); return ctx,pg
        ctx,pg=await page(390,760,True)
        await pg.screenshot(path=f"{OUT}/m_home.png")
        which=sys.argv[1:] or ["all"]
        # 1. every resort: chip, terrain, tiles
        for area,name in [(7,"cortina"),(5,"norikura"),(1,"tsugaike"),(2,"iwatake"),(0,"happo"),(4,"h47"),(8,"goryu"),(9,"sanosaka"),(3,"kashimayari"),(6,"jiigatake")]:
            await pg.click(f'.chip[data-area="{area}"]'); await pg.wait_for_timeout(2600); await settle(pg)
            i=await pg.evaluate(INFO); print(f"{name:12s}",json.dumps(i))
            if name in ("happo","goryu","kashimayari","tsugaike"): await pg.screenshot(path=f"{OUT}/m_{name}.png")
        # 2. close zoom at Happo, the three views
        await pg.evaluate("()=>window.__map.jumpTo({center:[137.8262,36.7006],zoom:16.9,pitch:55,bearing:-95})"); await settle(pg,2500)
        print("happo close",json.dumps(await pg.evaluate(INFO))); await pg.screenshot(path=f"{OUT}/m_happo_close.png")
        await pg.click('#seg [data-view="bare"]'); await settle(pg,2500); print("no snow",json.dumps(await pg.evaluate(INFO))); await pg.screenshot(path=f"{OUT}/m_happo_bare.png")
        await pg.evaluate("()=>window.__map.jumpTo({center:[137.8262,36.7006],zoom:14.6,pitch:50,bearing:-95})"); await settle(pg,1500); await pg.screenshot(path=f"{OUT}/m_happo_bare_wide.png")
        await pg.click('#seg [data-view="elev"]'); await settle(pg,3500)
        print("elevation: 10 m contour features",await pg.evaluate("()=>(window.__map.getSource('ct-hi')._data.features||[]).length")); await pg.screenshot(path=f"{OUT}/m_happo_elev.png")
        await pg.click('#seg [data-view="snow"]'); await settle(pg,800)
        # 3. tap a run
        pt=await pg.evaluate("async()=>{const r=await (await fetch('runs.json')).json();const run=r.find(q=>q.a===0&&q.n&&q.len>900);const c=run.c[Math.floor(run.c.length/2)];window.__map.jumpTo({center:c,zoom:15.2,pitch:50,bearing:-95});return {id:run.id,n:run.n,c}}")
        await settle(pg,1200); xy=await pg.evaluate("(c)=>{const p=window.__map.project(c);return [p.x,p.y]}",pt["c"])
        box=await pg.evaluate("()=>{const r=document.getElementById('map').getBoundingClientRect();return [r.left,r.top]}")
        before=await pg.evaluate("()=>window.__map.getCenter().toArray()")
        await pg.touchscreen.tap(box[0]+xy[0],box[1]+xy[1]); await pg.wait_for_timeout(900)
        after=await pg.evaluate("()=>window.__map.getCenter().toArray()")
        print("tap run -> card:",await pg.inner_text("#dName"),"| expected",pt["n"],"| camera moved:",before!=after,"| tools hidden:",await pg.evaluate("()=>getComputedStyle(document.getElementById('tools')).display")); await pg.screenshot(path=f"{OUT}/m_run_card.png")
        await pg.click("#dSave"); await pg.click("#dClose"); await pg.wait_for_timeout(300)
        # 4. add a place
        await pg.click("#tPoi"); await pg.wait_for_timeout(300); await pg.screenshot(path=f"{OUT}/m_mode_poi.png")
        await pg.touchscreen.tap(box[0]+150,box[1]+300); await pg.wait_for_timeout(1200)
        print("place card:",await pg.input_value("#dInput"),"| meta",await pg.inner_text("#dMeta"),"| altitude",await pg.inner_text("#sTop"),"| pins",await pg.evaluate("()=>document.querySelectorAll('.poi').length"))
        await pg.fill("#dInput","Lunch spot"); await pg.press("#dInput","Enter"); await pg.wait_for_timeout(300)
        print("renamed pin:",await pg.evaluate("()=>document.querySelector('.poi span').textContent")); await pg.screenshot(path=f"{OUT}/m_place_card.png"); await pg.click("#dClose")
        # 5. draw a run
        await pg.click("#tDraw"); await pg.wait_for_timeout(300)
        for x,y in [(300,180),(250,300),(180,380),(120,470)]: await pg.touchscreen.tap(box[0]+x,box[1]+y); await pg.wait_for_timeout(450)
        print("draw bar:",await pg.inner_text("#mbStat"),"|",await pg.inner_text("#mbHint")); await pg.screenshot(path=f"{OUT}/m_mode_draw.png")
        await pg.click("#mbUndo"); await pg.wait_for_timeout(200); print("after undo:",await pg.inner_text("#mbStat"))
        await pg.click("#mbDone"); await pg.wait_for_timeout(1800)
        print("own run card:",await pg.input_value("#dInput"),"| top",await pg.inner_text("#sTop"),"bottom",await pg.inner_text("#sBot"),"drop",await pg.inner_text("#sDrop"))
        await pg.click("#dMore"); await pg.wait_for_timeout(400); print("  length",await pg.inner_text("#sLen"),"avg",await pg.inner_text("#sAvg"),"steepest",await pg.inner_text("#sMax"),"| profile nodes",await pg.evaluate("()=>document.getElementById('profSvg').childNodes.length")); await pg.screenshot(path=f"{OUT}/m_own_card.png")
        await pg.click("#dClose")
        # 6. saved list, reload, delete
        await pg.click("#tSaved"); await pg.wait_for_timeout(400); print("saved rows:",await pg.evaluate("()=>[...document.querySelectorAll('#list .sec, #list .row-name')].map(e=>e.textContent)")); await pg.screenshot(path=f"{OUT}/m_saved.png")
        await pg.reload(wait_until="load"); await pg.wait_for_function("()=>window.__map&&window.__map.loaded()",timeout=90000); await pg.wait_for_timeout(2500)
        print("after reload: saved count",await pg.inner_text("#savedCount"),"| pins",await pg.evaluate("()=>document.querySelectorAll('.poi').length"),"| own lines",await pg.evaluate("()=>window.__map.getSource('mine')._data.features.length"))
        await pg.click("#tSaved"); await pg.wait_for_timeout(300); await pg.click('#list .row-main[data-kind="own"]'); await pg.wait_for_timeout(2200)
        await pg.screenshot(path=f"{OUT}/m_own_from_list.png"); await pg.click("#dDelete"); t1=await pg.inner_text("#dDelete"); await pg.click("#dDelete"); await pg.wait_for_timeout(300)
        print("delete: armed text '%s' | saved count now"%t1,await pg.inner_text("#savedCount"))
        await ctx.close()
        # 7. desktop: layout, wheel zoom, drag
        ctx,pg=await page(1280,800,False)
        await pg.click('.chip[data-area="0"]'); await pg.wait_for_timeout(2800); await settle(pg)
        z0=await pg.evaluate("()=>window.__map.getZoom()"); await pg.mouse.move(700,420)
        for _ in range(14): await pg.mouse.wheel(0,-300); await pg.wait_for_timeout(120)
        await pg.wait_for_timeout(1500); z1=await pg.evaluate("()=>window.__map.getZoom()")
        c0=await pg.evaluate("()=>window.__map.getCenter().toArray()"); await pg.mouse.move(700,420); await pg.mouse.down(); await pg.mouse.move(560,470,steps=8); await pg.mouse.up(); await pg.wait_for_timeout(1200)
        c1=await pg.evaluate("()=>window.__map.getCenter().toArray()"); z2=await pg.evaluate("()=>window.__map.getZoom()")
        print(f"desktop wheel zoom {z0:.2f} -> {z1:.2f} | drag moved centre {abs(c1[0]-c0[0])*88000:.0f} m, {abs(c1[1]-c0[1])*111000:.0f} m | zoom after drag {z2:.2f}")
        await settle(pg,1500); await pg.screenshot(path=f"{OUT}/d_happo_zoomed.png")
        await pg.evaluate("()=>window.__map.jumpTo({zoom:14.3})"); await settle(pg,800)
        await pg.click("#tDraw"); await pg.wait_for_timeout(200)
        for x,y in [(820,250),(760,380),(690,470)]: await pg.mouse.click(x,y); await pg.wait_for_timeout(400)
        await pg.screenshot(path=f"{OUT}/d_draw.png"); await pg.click("#mbDone"); await pg.wait_for_timeout(1800); await pg.screenshot(path=f"{OUT}/d_own_card.png")
        print("desktop own card:",await pg.input_value("#dInput"),await pg.inner_text("#sLen"),"| tools display",await pg.evaluate("()=>getComputedStyle(document.getElementById('tools')).display"))
        await ctx.close()
        print("errors:",errs[:10])
        await b.close()
    finally: srv.terminate()
asyncio.run(main())
