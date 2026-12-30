# Browser tests. python3 scripts/t_all.py runs every part side by side; add names to run some: resorts1 resorts2 ground ridge edit photos sizes share area face1 face2 rose dock steep offline tracks desktop
import asyncio, io, os, json, math, socket, subprocess, sys, time, traceback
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
RESORTS=[(7,"cortina"),(5,"norikura"),(1,"tsugaike"),(2,"iwatake"),(0,"happo"),(4,"h47"),(8,"goryu"),(9,"sanosaka"),(3,"kashimayari"),(6,"jiigatake")]
GPU=["--use-angle=metal"] if sys.platform=="darwin" and not os.environ.get("SOFT_GL") else ["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"]
class Part:
    """One browser, its own printout and its own error list."""
    def __init__(s,pw,port,name): s.pw,s.port,s.name,s.out,s.errs=pw,port,name,[],[]; s.loop=asyncio.get_running_loop()
    def say(s,*a): s.out.append(" ".join(str(x) for x in a))
    async def page(s,w,h,touch,init=None,wait=4200):
        ctx=await s.b.new_context(viewport={"width":w,"height":h},device_scale_factor=2,has_touch=touch,is_mobile=touch); await ctx.add_init_script(HOOK)
        if init: await ctx.add_init_script(init)
        async def none(r): await r.fulfill(status=200,content_type="application/json",headers={"Access-Control-Allow-Origin":"*"},body="[]")
        await ctx.route("https://*.supabase.co/**",none)                                     # the tests never see, or touch, the photos people have really shared
        pg=await ctx.new_page()
        pg.on("pageerror",lambda e: s.errs.append("pageerror: "+str(e)[:300])); pg.on("console",lambda m: s.errs.append("console: "+m.text[:200]) if m.type=="error" and "favicon" not in m.text and "404" not in m.text else None)
        await pg.goto(f"http://127.0.0.1:{s.port}/index.html",wait_until="load"); await pg.wait_for_function("()=>window.__map&&window.__map.loaded()",timeout=90000); await pg.wait_for_timeout(wait); return ctx,pg
    async def run(s,fn):
        t0=time.time(); s.b=await s.pw.chromium.launch(channel="chrome",headless=True,**PROXY,args=GPU+["--ignore-gpu-blocklist"]); ok=True
        try: await fn(s)
        except Exception as e: ok=False; t=traceback.extract_tb(e.__traceback__)[1:]; s.say("FAILED:",repr(e)[:900],"at",[f"{os.path.basename(f.filename)}:{f.lineno}" for f in t if "/scripts/" in f.filename])
        finally: await s.b.close()
        print(f"== {s.name} ({time.time()-t0:.0f} s)\n"+"\n".join(s.out)+f"\nerrors: {s.errs[:10]}",flush=True); return ok and not s.errs
async def resorts(s,part):
    print=s.say; ctx,pg=await s.page(390,760,True)
    if part==0: await pg.screenshot(path=f"{OUT}/m_home.png")
    for area,name in RESORTS[part::2]:
        await pg.click(f'.chip[data-area="{area}"]'); await pg.wait_for_timeout(2600); await settle(pg)
        i=await pg.evaluate(INFO); print(f"{name:12s}",json.dumps(i))
        if name in ("happo","goryu","kashimayari","tsugaike"): await pg.screenshot(path=f"{OUT}/m_{name}.png")
async def ground(s):
    print=s.say; ctx,pg=await s.page(390,760,True)
    # 2. close zoom at Happo, the three views
    await pg.evaluate("()=>window.__map.jumpTo({center:[137.8262,36.7006],zoom:16.9,pitch:55,bearing:-95})"); await settle(pg,2500)
    print("happo close",json.dumps(await pg.evaluate(INFO))); await pg.screenshot(path=f"{OUT}/m_happo_close.png")
    await pg.click('#seg [data-view="bare"]'); await settle(pg,2500); print("no snow",json.dumps(await pg.evaluate(INFO))); await pg.screenshot(path=f"{OUT}/m_happo_bare.png")
    await pg.evaluate("()=>window.__map.jumpTo({center:[137.8262,36.7006],zoom:14.6,pitch:50,bearing:-95})"); await settle(pg,1500); await pg.screenshot(path=f"{OUT}/m_happo_bare_wide.png")
    await pg.click('#seg [data-view="elev"]'); await settle(pg,3500)
    print("elevation: 10 m contour features",await pg.evaluate("()=>(window.__map.getSource('ct-hi')._data.features||[]).length")); await pg.screenshot(path=f"{OUT}/m_happo_elev.png")
    await pg.click('#seg [data-view="snow"]'); await settle(pg,800)
async def edit(s):
    print=s.say; ctx,pg=await s.page(390,760,True)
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
    print("renamed pin:",await pg.evaluate("()=>document.querySelector('.poi span').textContent")); await pg.screenshot(path=f"{OUT}/m_place_card.png");  await pg.click("#dClose")
    # 5. draw a run
    await pg.click("#tDraw"); await pg.wait_for_timeout(300)
    for x,y in [(300,180),(250,300),(180,380),(120,470)]: await pg.touchscreen.tap(box[0]+x,box[1]+y); await pg.wait_for_timeout(450)
    print("draw bar:",await pg.inner_text("#mbStat")); await pg.screenshot(path=f"{OUT}/m_mode_draw.png")
    await pg.click("#mbUndo"); await pg.wait_for_timeout(200); print("after undo:",await pg.inner_text("#mbStat"))
    await pg.click("#mbDone"); await pg.wait_for_timeout(1800)
    print("own run card:",await pg.input_value("#dInput"),"| top",await pg.inner_text("#sTop"),"bottom",await pg.inner_text("#sBot"),"drop",await pg.inner_text("#sDrop"))
    await pg.click("#dMore"); await pg.wait_for_timeout(400); print("  length",await pg.inner_text("#sLen"),"avg",await pg.inner_text("#sAvg"),"steepest",await pg.inner_text("#sMax"),"| profile nodes",await pg.evaluate("()=>document.getElementById('profSvg').childNodes.length")); await pg.screenshot(path=f"{OUT}/m_own_card.png")
    await pg.click("#dClose")
    # 6. saved list, reload, delete
    await pg.click("#tSaved"); await pg.wait_for_timeout(400); print("saved rows:",await pg.evaluate("()=>[...document.querySelectorAll('#list .sec, #list .row-name')].map(e=>e.textContent)"),await pg.evaluate("()=>[...document.querySelectorAll('#list .row-sub')].map(e=>e.textContent)")); await pg.screenshot(path=f"{OUT}/m_saved.png")
    await pg.reload(wait_until="load"); await pg.wait_for_function("()=>window.__map&&window.__map.loaded()",timeout=90000); await pg.wait_for_timeout(2500)
    print("after reload: saved count",await pg.inner_text("#savedCount"),"| pins",await pg.evaluate("()=>document.querySelectorAll('.poi').length"),"| own lines",await pg.evaluate("()=>window.__map.getSource('mine')._data.features.length"))
    await pg.click("#tSaved"); await pg.wait_for_timeout(300); await pg.click('#list .row-main[data-kind="own"]'); await pg.wait_for_timeout(2200)
    await pg.screenshot(path=f"{OUT}/m_own_from_list.png"); await pg.click("#dDelete"); t1=await pg.inner_text("#dDelete"); await pg.click("#dDelete"); await pg.wait_for_timeout(300)
    print("delete: armed text '%s' | saved count now"%t1,await pg.inner_text("#savedCount"))
    await ctx.close()
async def area(s):
    print=s.say; ctx,pg=await s.page(390,760,True)
    await pg.evaluate("async()=>{const r=await (await fetch('runs.json')).json();const run=r.find(q=>q.a===0&&q.n&&q.len>900);window.__map.jumpTo({center:run.c[Math.floor(run.c.length/2)],zoom:15.2,pitch:50,bearing:-95})}"); await settle(pg,1000)
    box=await pg.evaluate("()=>{const r=document.getElementById('map').getBoundingClientRect();return [r.left,r.top]}")
    fit="()=>{const t=document.getElementById('tools').getBoundingClientRect(),k=[...document.querySelectorAll('.tool')].map(e=>e.getBoundingClientRect());return [innerWidth,Math.round(t.left),Math.round(innerWidth-t.right),k[0].left>=t.left&&k[k.length-1].right<=t.right+.5,new Set(k.map(e=>Math.round(e.height))).size]}"
    for w in (320,360,390):
        await pg.set_viewport_size({"width":w,"height":760}); await pg.wait_for_timeout(250); a=await pg.evaluate(fit); print("toolbar fits at",a); assert a[1]>=0 and a[2]>=0 and a[3] and a[4]==1
    await settle(pg,300); await pg.screenshot(path=f"{OUT}/m_tools.png")
    await pg.click("#tArea"); await pg.wait_for_timeout(300); assert await pg.is_disabled("#mbDone"); ring=[(90,200),(210,170),(300,260),(260,400),(110,380),(60,300)]
    lls=await pg.evaluate("(q)=>q.map(p=>window.__map.unproject(p).toArray())",ring)
    for x,y in ring: await pg.touchscreen.tap(box[0]+x,box[1]+y); await pg.wait_for_timeout(350)
    await pg.wait_for_timeout(400); print("area bar:",await pg.inner_text("#mbStat"),"|",await pg.inner_text("#mbDone")); await pg.screenshot(path=f"{OUT}/m_mode_area.png")
    await pg.click("#mbUndo"); await pg.click("#mbDone"); await pg.wait_for_timeout(1800); lls=lls[:5]
    kx=111320*math.cos(math.radians(lls[0][1])); q=[((x-lls[0][0])*kx,(y-lls[0][1])*110540) for x,y in lls]; want=abs(sum(q[i][0]*q[(i+1)%5][1]-q[(i+1)%5][0]*q[i][1] for i in range(5)))/2e4
    card="()=>({name:dInput.value,meta:dMeta.textContent,top:sTop.textContent,bot:sBot.textContent,drop:sDrop.textContent,on:[...document.querySelectorAll('.cat[aria-pressed=true]')].map(b=>b.textContent),mark:getComputedStyle(dMark).backgroundColor,more:dMore.hidden,save:dSave.hidden,count:savedCount.textContent})"
    a=await pg.evaluate(card); print("area card:",json.dumps(a,ensure_ascii=False),f"| expected {want:.1f} ha"); assert a["name"]=="Area 1" and a["on"]==["Want to ski"] and a["mark"]=="rgb(255, 176, 32)" and a["more"] and a["save"] and abs(float(a["meta"].split(" · ")[1].split()[0])-want)<max(.6,want*.03) and "–" not in a["top"]+a["bot"]
    await settle(pg,300); await pg.screenshot(path=f"{OUT}/m_area_card.png")
    tint="()=>window.__map.getSource('area')._data.features[0].properties.tint"
    await pg.click('.cat[data-cat="want"]'); assert await pg.evaluate(tint)=="#9680ff" and (await pg.evaluate(card))["on"]==[]
    await pg.click('.cat[data-cat="powder"]'); assert await pg.evaluate(tint)=="#3fbcff" and (await pg.evaluate(card))["on"]==["Powder day"]
    await pg.fill("#dInput","North bowl"); await pg.press("#dInput","Enter"); await pg.click("#dClose"); await settle(pg,500); b=await pg.screenshot(path=f"{OUT}/m_area.png")
    from PIL import Image; n=sum(k for k,c in Image.open(io.BytesIO(b)).convert("RGB").getcolors(1<<24) if abs(c[0]-63)+abs(c[1]-188)+abs(c[2]-255)<8); print("edge back in its own color after closing:",n,"px"); assert n>300
    free=await pg.evaluate("()=>{const m=window.__map;for(let y=200;y<390;y+=8)for(let x=80;x<290;x+=8){const b=[[x-14,y-14],[x+14,y+14]];if(!m.queryRenderedFeatures(b,{layers:['runs-hit','mine-hit']}).length&&m.queryRenderedFeatures([x,y],{layers:['area']}).length&&document.elementFromPoint(x,y+m.getContainer().getBoundingClientRect().top).tagName==='CANVAS')return [x,y];}return null}"); print("tap inside at",free)
    await pg.touchscreen.tap(box[0]+free[0],box[1]+free[1]); await pg.wait_for_timeout(900); a=await pg.evaluate(card); print("  opens:",a["name"],a["on"]); assert a["name"]=="North bowl"; await pg.click("#dClose")
    await pg.click("#tSaved"); await pg.wait_for_timeout(400); print("saved rows:",await pg.evaluate("()=>[...document.querySelectorAll('#list .sec, #list .row-name, #list .row-sub, #list .row-num')].map(e=>e.textContent)")); await pg.screenshot(path=f"{OUT}/m_area_saved.png")
    await pg.reload(wait_until="load"); await pg.wait_for_function("()=>window.__map&&window.__map.loaded()",timeout=90000); await pg.wait_for_timeout(2500)
    a=await pg.evaluate("()=>window.__map.getSource('area')._data.features.map(f=>[f.properties.tint,f.geometry.coordinates[0].length])"); print("after reload:",a); assert a==[["#3fbcff",6]]
    await pg.click("#tSaved"); await pg.wait_for_timeout(300); await pg.click('#list .row-main[data-kind="own"]'); await pg.wait_for_timeout(2200); assert await pg.input_value("#dInput")=="North bowl"; await settle(pg,500); await pg.screenshot(path=f"{OUT}/m_area_from_list.png")
    await pg.click("#dDelete"); await pg.click("#dDelete"); await pg.wait_for_timeout(300); a=[await pg.inner_text("#savedCount"),await pg.evaluate("()=>window.__map.getSource('area')._data.features.length")]; print("after delete:",a); assert a==["0",0]
    await ctx.close()
async def ridge(s):
    n=sum(len(f) for _,_,f in os.walk(SITE)); s.say("site files:",n,"(limit 512)"); assert n<512
    ctx,pg=await s.page(1280,800,False)
    for name,c,h in [("Kashimayari",[137.74705,36.62452],2889),("Karamatsu-dake",[137.75461,36.68718],2696),("Shirouma-dake",[137.75856,36.75852],2932)]:
        await pg.evaluate("c=>window.__map.jumpTo({center:c,zoom:14.6,pitch:50,bearing:-80})",c); await settle(pg,900); i=await pg.evaluate(INFO); s.say(f"{name:15s}",json.dumps(i)); assert i["hi"].get("15:loaded") and i["dem"].get("13:loaded") and abs(i["elev"]-h)<25
    await pg.evaluate("()=>window.__map.jumpTo({center:[137.862,36.697],zoom:15,pitch:0,bearing:0})"); await settle(pg,900)
    a=await pg.evaluate("()=>{const m=window.__map,o=m.getStyle().layers.map(l=>l.id),n=l=>m.queryRenderedFeatures({layers:[l]}).length;return {lines:m.getSource('roads')._data.features.length,main:n('road'),small:n('road-small'),under:o.indexOf('road')<o.indexOf('area')&&o.indexOf('road')<o.indexOf('lifts')&&o.indexOf('road-small')>o.indexOf('road-small-case')&&o.indexOf('road-small-case')>o.indexOf('fine')}}"); s.say("roads in Hakuba village:",json.dumps(a)); assert a["lines"]>3000 and a["main"] and a["small"] and a["under"]; await pg.screenshot(path=f"{OUT}/d_roads.png")
    await pg.click('#seg [data-view="bare"]'); await pg.evaluate("()=>window.__map.jumpTo({center:[137.815,36.712],zoom:11.75,pitch:59,bearing:-78})"); await settle(pg,1500); i=await pg.evaluate(INFO); s.say("no snow, whole side:",json.dumps(i["rawhi"])); assert any(k.endswith(":loaded") and int(k.split(":")[0])<=13 for k in i["rawhi"]); await pg.screenshot(path=f"{OUT}/d_ridge_bare.png")
    await ctx.close()
async def desktop(s):
    print=s.say
    # 7. desktop: layout, wheel zoom, drag
    ctx,pg=await s.page(1280,800,False)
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
    for w in (1280,1010,905): await pg.set_viewport_size({"width":w,"height":800}); await pg.wait_for_timeout(250); a=await pg.evaluate("()=>[innerWidth,Math.round(document.getElementById('tools').getBoundingClientRect().left-document.getElementById('detail').getBoundingClientRect().right)]"); print("gap between card and toolbar at",a); assert a[1]>=0
    print("desktop own card:",await pg.input_value("#dInput"),await pg.inner_text("#sLen"),"| tools display",await pg.evaluate("()=>getComputedStyle(document.getElementById('tools')).display"))
    await ctx.close()
async def face(s,half):                                # slope direction: the tint and the tapped reading against the elevation files, read here on their own
    import numpy as np; from PIL import Image
    Z=2**14; pts=[]; demo=[]; pg_=lambda px,py,x,y:((x+px/512)/Z*360-180,math.degrees(math.atan(math.sinh(math.pi*(1-2*(y+py/512)/Z)))))
    for f in sorted(os.listdir(os.path.join(SITE,"dem"))):
        if not f.startswith("14_"): continue
        _,x,y=f[:-5].split("_"); x,y=int(x),int(y); a=np.asarray(Image.open(os.path.join(SITE,"dem",f)).convert("RGB")).astype(float); h=a[...,0]*256+a[...,1]+a[...,2]/256
        mpp=40075017*math.cos(math.radians(pg_(256,256,x,y)[1]))/Z/512; w=8; best={}
        for py in range(40,472,24):
            for px in range(40,472,24):
                q=h[py-w:py+w+1,px-w:px+w+1]; j,i=np.mgrid[-w:w+1,-w:w+1]; k=np.linalg.lstsq(np.c_[i.ravel()*mpp,-j.ravel()*mpp,np.ones(i.size)],q.ravel(),rcond=None); (gx,gy,_c),res=k[0],k[1]
                sl=math.degrees(math.atan(math.hypot(gx,gy))); az=math.degrees(math.atan2(-gx,-gy))%360
                if sl>18 and abs((az+22.5)%45-22.5)<8 and math.sqrt(res[0]/q.size)<.8: best.setdefault(round(az/45)%8,(pg_(px+.5,py+.5,x,y),sl))
        for d,v in best.items(): demo.append((d,*v))
    for d in range(half,8,2):
        c=[v for v in demo if v[0]==d]; pts+=c[:1]
    s.say("smooth slopes found facing",[p[0] for p in pts]); assert len(pts)==4
    names=['north','north-east','east','south-east','south','south-west','west','north-west']; key=[(59,125,255),(25,180,220),(44,192,124),(188,197,42),(255,147,38),(244,86,106),(195,85,214),(123,92,242)]
    ctx,pg=await s.page(1280,800,False); assert await pg.get_attribute("#tFace","aria-pressed")=="false" and not await pg.is_visible("#legFace")
    await pg.evaluate("()=>{for(const l of ['runs','runs-case','runs-fav','runs-hit','lifts'])window.__map.setLayoutProperty(l,'visibility','none')}"); box=await pg.evaluate("()=>{const r=document.getElementById('map').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]}")
    async def px():
        b=await pg.screenshot(clip={"x":box[0]-3,"y":box[1]-3,"width":6,"height":6}); return np.asarray(Image.open(io.BytesIO(b)).convert("RGB")).astype(float).mean((0,1))
    for d,c,sl in pts:
        await pg.evaluate("c=>window.__map.jumpTo({center:c,zoom:15.5,pitch:0,bearing:0})",list(c)); await settle(pg,500); a=await px(); await pg.click("#tFace"); await settle(pg,500); b=await px()
        tint=(b-a*.73)/.27; near=min(range(8),key=lambda k:sum((tint[i]-key[k][i])**2 for i in range(3)))
        await pg.mouse.click(*box); await pg.wait_for_timeout(500); t=await pg.inner_text(".probe span"); await pg.click("#tFace")
        s.say(f"{names[d]:11s} {sl:.0f}° -> tint {[round(v) for v in tint]} = {names[near]} | tap: {t}"); assert near==d and f"faces {names[d]}," in t
    await ctx.close()
async def steep(s):                               # slope angle: the color and the tapped reading against a plane fitted to the elevation files
    import numpy as np; from PIL import Image
    Z=2**14; at=lambda px,py,x,y:((x+px/512)/Z*360-180,math.degrees(math.atan(math.sinh(math.pi*(1-2*(y+py/512)/Z))))); found={}
    for f in sorted(os.listdir(os.path.join(SITE,"dem"))):
        if not f.startswith("14_"): continue
        _,x,y=f[:-5].split("_"); x,y=int(x),int(y); a=np.asarray(Image.open(os.path.join(SITE,"dem",f)).convert("RGB")).astype(float); h=a[...,0]*256+a[...,1]+a[...,2]/256; mpp=40075017*math.cos(math.radians(at(256,256,x,y)[1]))/Z/512; w=4
        for py in range(40,472,18):
            for px in range(40,472,18):
                q=h[py-w:py+w+1,px-w:px+w+1]; j,i=np.mgrid[-w:w+1,-w:w+1]; k=np.linalg.lstsq(np.c_[i.ravel()*mpp,-j.ravel()*mpp,np.ones(i.size)],q.ravel(),rcond=None); sl=math.degrees(math.atan(math.hypot(k[0][0],k[0][1]))); e=math.sqrt(k[1][0]/q.size)
                b=min(5,int(sl//5)-4) if sl>=25 else 0
                if (15<sl<45 and abs(sl%5-2.5)<1 and e<.25 or 47<sl<60 and e<1) and (b not in found or e<found[b][2]): found[b]=(at(px+.5,py+.5,x,y),sl,e)
    s.say("even slopes found:",{["under 25","25","30","35","40","45+"][b]:round(v[1]) for b,v in sorted(found.items())}); assert len(found)==6
    key=[None,(255,224,102),(255,164,46),(242,69,61),(177,59,209),(67,48,156)]; ctx,pg=await s.page(1280,800,False); assert await pg.get_attribute("#tSteep","aria-pressed")=="false" and not await pg.is_visible("#legSteep")
    await pg.evaluate("()=>{for(const l of window.__map.getStyle().layers.map(l=>l.id))if(/^(runs|lifts|road)/.test(l))window.__map.setLayoutProperty(l,'visibility','none')}"); box=await pg.evaluate("()=>{const r=document.getElementById('map').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]}")
    async def px():
        b=await pg.screenshot(clip={"x":box[0]-2,"y":box[1]-2,"width":4,"height":4}); return np.asarray(Image.open(io.BytesIO(b)).convert("RGB")).astype(float).mean((0,1))
    for b,(c,sl,_e) in sorted(found.items()):
        await pg.evaluate("c=>window.__map.jumpTo({center:c,zoom:15.8,pitch:0,bearing:0})",list(c)); await settle(pg,400); a=await px(); await pg.click("#tSteep"); await settle(pg,400); q=await px(); t=(q-a*.58)/.42; same=float(abs(q-a).max())<3
        near=0 if same else min(range(1,6),key=lambda k:sum((t[i]-key[k][i])**2 for i in range(3))); await pg.mouse.click(*box); await pg.wait_for_timeout(450); r=await pg.inner_text(".probe span"); await pg.click("#tSteep")
        s.say(f"{sl:.1f}° -> "+("no color" if same else f"color {[round(v) for v in t]} = step {near}")+f" | tap: {r}"); assert near==b and abs(float(r.split(", ")[-1].rstrip("°"))-sl)<=2
    await pg.click("#tFace"); await pg.click("#tSteep"); a=await pg.evaluate("()=>[tFace,tSteep].map(b=>b.getAttribute('aria-pressed')).concat(['face','steep'].map(l=>window.__map.getLayoutProperty(l,'visibility')),legFace.hidden,legSteep.hidden)"); s.say("one tint at a time:",a); assert a==["false","true","none","visible",True,False]
    await pg.evaluate("()=>{for(const l of window.__map.getStyle().layers.map(l=>l.id))if(/^(runs|lifts|road)/.test(l))window.__map.setLayoutProperty(l,'visibility','visible')}"); await pg.click('.chip[data-area="0"]'); await pg.wait_for_timeout(2600); await settle(pg); await pg.screenshot(path=f"{OUT}/d_steep.png")
    a=await pg.evaluate("()=>Object.values(window.__map.style.sourceCaches.steep._tiles).reduce((a,t)=>(a[t.state]=(a[t.state]||0)+1,a),{})"); assert list(a)==["loaded"],a; await ctx.close()
    ctx,pg=await s.page(390,760,True); await pg.click("#tSteep"); await pg.click('.chip[data-area="0"]'); await pg.wait_for_timeout(2600); await settle(pg); await pg.screenshot(path=f"{OUT}/m_steep.png"); await pg.click('#seg [data-view="elev"]'); await settle(pg,1200); await pg.screenshot(path=f"{OUT}/m_steep_elev.png"); await ctx.close()
async def dock(s):                                # icon controls and the compass
    print=s.say
    for w,h,touch in ((390,760,True),(1280,800,False)):
        ctx,pg=await s.page(w,h,touch); cam="()=>[window.__map.getBearing(),window.__map.getPitch()].map(v=>Math.round(v*10)/10)"
        a=await pg.evaluate('''()=>{const R=q=>document.querySelector(q).getBoundingClientRect(),vis=e=>[...e.childNodes].some(n=>n.nodeType===3&&n.textContent.trim());
          return {arrows:document.querySelectorAll("#spin .arr").length,banner:!!document.querySelector('claude-header'),stageTop:R('#stage').top,row:[R('#seg'),R('#tFace'),R('#tSteep'),R('.chip')].map(r=>[Math.round(r.left),Math.round(r.top+r.height/2)]),names:[...document.querySelectorAll('#seg button,.way:not([hidden]),.tool')].map(e=>[e.title,e.getAttribute('aria-label')||e.textContent.trim(),vis(e),Math.min(e.offsetWidth,e.offsetHeight)]),
          mid:[Math.round(R('#spin').left+R('#spin').width/2),Math.round(R('#tools').left+R('#tools').width/2),innerWidth/2],gap:Math.round(R('#tools').top-R('#spin').bottom)}}'''); print(w,json.dumps(a)); assert not await pg.is_visible("#tTracks")      # other people's tracks stay off the public page
        assert not a["banner"] and not a["arrows"] and a["stageTop"]==0 and a["row"][0][0]<a["row"][1][0]<a["row"][2][0]<a["row"][3][0] and max(abs(q[1]-a["row"][0][1]) for q in a["row"])<=1 and len(a["names"])==10 and all(n[0] and n[1] and not n[2] and n[3]>=30 for n in a["names"]) and max(a["mid"])-min(a["mid"])<=1 and 0<=a["gap"]<16
        b=await pg.evaluate("()=>{const r=spin.getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]}"); c0=await pg.evaluate(cam); q0=await pg.evaluate("()=>window.__map.getCenter().toArray()")
        if touch:
            cdp=await ctx.new_cdp_session(pg); T=lambda t,p:cdp.send("Input.dispatchTouchEvent",{"type":t,"touchPoints":[{"x":x,"y":y} for x,y in p]})
            await T("touchStart",[b]); [await T("touchMove",[(b[0]+k*10,b[1]+k*5)]) for k in range(1,11)]; await T("touchEnd",[])
        else: await pg.mouse.move(*b); await pg.mouse.down(); await pg.mouse.move(b[0]+100,b[1]+50,steps=10); await pg.mouse.up()
        await pg.wait_for_timeout(300); c1=await pg.evaluate(cam); q1=await pg.evaluate("()=>window.__map.getCenter().toArray()"); print("  drag 100 right, 50 down: bearing, tilt",c0,"->",c1); assert abs((c1[0]-c0[0]+540)%360-180-80)<2 and abs(c0[1]-c1[1]-25)<2 and max(abs(q0[i]-q1[i]) for i in (0,1))<1e-6
        d=await pg.evaluate("()=>[spin.style.getPropertyValue('--b'),spin.style.getPropertyValue('--p')].map(parseFloat)"); assert abs((d[0]+c1[0]+540)%360-180)<.2 and abs(d[1]-c1[1])<.2
        f=await pg.evaluate("()=>{const r=spin.getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]}"); tap=pg.touchscreen.tap if touch else pg.mouse.click
        await tap(*f); await pg.wait_for_timeout(1300); a1=await pg.evaluate(cam); f=await pg.evaluate("()=>{const r=spin.getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]}"); await settle(pg,300); await pg.screenshot(path=f"{OUT}/dock_{w}_flat.png"); await tap(*f); await pg.wait_for_timeout(1300); a2=await pg.evaluate(cam)
        await pg.focus("#spin"); await pg.keyboard.press("ArrowRight"); await pg.keyboard.press("ArrowDown"); a3=await pg.evaluate(cam); print("  tap:",a1,"tap again:",a2,"arrow keys:",a3); assert a1==[0,0] and a2==[0,60] and a3==[15,52]
        await pg.click("#tDraw"); await pg.wait_for_timeout(600); g=await pg.evaluate("()=>[modebar.getBoundingClientRect().top-spin.getBoundingClientRect().bottom,spin.getBoundingClientRect().width]"); print("  while drawing, compass above the card by",round(g[0]),"px"); assert 0<=g[0]<20 and g[1]; await pg.screenshot(path=f"{OUT}/dock_{w}_draw.png"); await pg.click("#mbCancel")
        await pg.click("#tSaved"); await pg.wait_for_timeout(500); print("  list open: compass shown",await pg.is_visible("#spin")); assert (await pg.is_visible("#spin"))==(not touch); await pg.screenshot(path=f"{OUT}/dock_{w}_list.png"); await ctx.close()
async def rose(s):
    ctx,pg=await s.page(1280,800,False); await pg.click('.chip[data-area="0"]'); await pg.wait_for_timeout(2600); await pg.click("#tFace"); await settle(pg); await pg.screenshot(path=f"{OUT}/d_face.png")
    for z,p in [(None,60),(15,60),(12.2,55),(10.4,30)]:
        if z: await pg.evaluate("q=>window.__map.jumpTo({zoom:q[0],pitch:q[1],center:[137.79,36.715]})",[z,p]); await settle(pg,900)
        a=await pg.evaluate("()=>Object.values(window.__map.style.sourceCaches.face._tiles).reduce((a,t)=>(a[t.state]=(a[t.state]||0)+1,a),{})"); s.say("tint tiles at zoom",z or "resort",a); assert list(a)==["loaded"]
    await pg.screenshot(path=f"{OUT}/d_face_far.png")
    a=await pg.evaluate("()=>{const r=rose.getBoundingClientRect(),n=rose.querySelector('b').getBoundingClientRect();return [Math.atan2(n.left+n.width/2-r.left-r.width/2,r.top+r.height/2-n.top-n.height/2)*180/Math.PI,-window.__map.getBearing()]}"); s.say("key: N points",[round(v) for v in a]); assert abs((a[0]-a[1]+540)%360-180)<2
    await ctx.close(); ctx,pg=await s.page(390,760,True); await pg.click("#tFace"); await settle(pg); await pg.screenshot(path=f"{OUT}/m_face_valley.png")
    await pg.click('.chip[data-area="0"]'); await pg.wait_for_timeout(2600); await settle(pg); await pg.screenshot(path=f"{OUT}/m_face.png"); await pg.click('#seg [data-view="elev"]'); await settle(pg,1500); await pg.screenshot(path=f"{OUT}/m_face_elev.png")
    await pg.click("#tFace"); assert not await pg.is_visible("#legFace"); await ctx.close()
from t_photos import photos, photo_sizes
from t_share import shared
from t_offline import offline
from t_tracks import tracks
PARTS={"resorts1":lambda s:resorts(s,0),"resorts2":lambda s:resorts(s,1),"ground":ground,"ridge":ridge,"edit":edit,"photos":lambda s:photos(s,settle,OUT),"sizes":lambda s:photo_sizes(s,settle,OUT),"share":lambda s:shared(s,settle,OUT),"area":area,"face1":lambda s:face(s,0),"face2":lambda s:face(s,1),"rose":rose,"dock":dock,"steep":steep,"offline":lambda s:offline(s,settle,OUT,HOOK,GPU),"tracks":lambda s:tracks(s,settle,OUT,HOOK,GPU),"desktop":desktop}
async def main():
    names=sys.argv[1:] or list(PARTS); q=socket.socket(); q.bind(("127.0.0.1",0)); port=q.getsockname()[1]; q.close()
    srv=subprocess.Popen([sys.executable,"-I","-m","http.server",str(port),"--bind","127.0.0.1","--directory",SITE],cwd="/tmp",stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); time.sleep(1)
    try:
        async with async_playwright() as pw:
            gate=asyncio.Semaphore(3)                              # three browsers at a time is plenty for one machine
            async def go(n):
                async with gate: return await Part(pw,port,n).run(PARTS[n])
            ok=await asyncio.gather(*[go(n) for n in names])
    finally: srv.terminate()
    print("ALL PASSED" if all(ok) else "PROBLEMS IN: "+", ".join(n for n,k in zip(names,ok) if not k)); sys.exit(0 if all(ok) else 1)
if __name__=="__main__": asyncio.run(main())
