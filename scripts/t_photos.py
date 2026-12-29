# Photo pins: makes photos with known GPS positions, adds them through the button and checks each pin against the coordinates.
import io, json, math, os, subprocess, tempfile
from PIL import Image, ImageDraw
from PIL.TiffImagePlugin import IFDRational as R
WHERE={"happo":(36.7006,137.8262),"goryu":(36.6655,137.8290),"tsugaike":(36.7560,137.8600),"iphone":(36.7101,137.8205),"tokyo":(35.6812,139.7671)}
def dms(v): v=abs(v); d=int(v); m=int((v-d)*60); return (R(d,1),R(m,1),R(round(((v-d)*60-m)*600000),10000))
def pic(w,h,c):                                 # red corner top left, so a wrong rotation shows
    im=Image.new("RGB",(w,h),c); g=ImageDraw.Draw(im); g.polygon([(0,h),(w*.45,h*.25),(w,h)],fill=(245,247,252)); g.rectangle((0,0,w*.2,h*.2),fill=(255,40,40)); return im
def exif(at=None,when="2025:02:14 10:32:05",ori=None,acc=None):
    e=Image.Exif(); e[0x010F]="Test camera"; e.get_ifd(0x8769)[0x9003]=when
    if ori: e[0x0112]=ori
    if at:
        g=e.get_ifd(0x8825); g[1]="N"; g[2]=dms(at[0]); g[3]="E"; g[4]=dms(at[1])
        if acc: g[31]=R(int(acc*1000),1000)
    return e
def make(d):
    f=lambda n: os.path.join(d,n)
    pic(4032,3024,(70,120,190)).save(f("happo.jpg"),exif=exif(WHERE["happo"],acc=4.7),quality=88)
    pic(4032,3024,(60,140,110)).save(f("portrait.jpg"),exif=exif(WHERE["goryu"],"2025:02:15 14:05:00",6),quality=88)
    pic(1600,1200,(150,90,170)).save(f("tsugaike.png"),exif=exif(WHERE["tsugaike"]))
    pic(1600,1200,(90,150,170)).save(f("web.webp"),exif=exif(WHERE["tsugaike"],"2025:02:17 08:00:00"))
    pic(800,600,(90,90,90)).save(f("nogps.jpg"),exif=exif()); pic(800,600,(90,90,90)).save(f("tokyo.jpg"),exif=exif(WHERE["tokyo"]))
    open(f("broken.jpg"),"wb").write(b"\xff\xd8\xff\xe1\x00\x10Exif\x00\x00II*\x00\xff\xff")
    pic(4032,3024,(200,110,60)).save(f("h.jpg"),exif=exif(WHERE["iphone"],"2025:02:16 09:00:00",acc=6),quality=88)
    r=subprocess.run(["sips","-s","format","heic",f("h.jpg"),"--out",f("iphone.heic")],capture_output=True) if os.path.exists("/usr/bin/sips") else None
    return f, bool(r and r.returncode==0)
# distance in metres and in pixels between the photo's position and the middle of the pin's dot on the screen
PINS="""(want)=>{const m=window.__map,box=document.getElementById('map').getBoundingClientRect();return [...document.querySelectorAll('.pho')].map(e=>{const r=e.getBoundingClientRect(),dot=[r.left+r.width/2-box.left,r.bottom-6-box.top];
 const best=Object.entries(want).map(([k,[la,ln]])=>{const p=m.project([ln,la]);return [k,Math.hypot(p.x-dot[0],p.y-dot[1])]}).sort((a,b)=>a[1]-b[1])[0];return {at:best[0],px:+best[1].toFixed(1),img:!!e.querySelector('img'),label:e.getAttribute('aria-label')}})}"""
SAVED="()=>Object.values(JSON.parse(localStorage.getItem('hakuba-runs.v1.mine')||'{}'))"
def off(it):
    la,ln=min(WHERE.values(),key=lambda w:abs(w[0]-it["lat"])+abs(w[1]-it["lng"])); return math.hypot((it["lat"]-la)*111000,(it["lng"]-ln)*111320*math.cos(math.radians(la)))
async def photos(s,settle,OUT):
    say=s.say
    with tempfile.TemporaryDirectory() as d:
        f,heic=make(d); ctx,pg=await s.page(390,760,True)
        await pg.screenshot(path=f"{OUT}/p_tools.png")
        async with pg.expect_file_chooser() as fc: await pg.click("#tPhoto")                  # the button itself opens the picker
        ch=await fc.value; assert ch.is_multiple(); sent=[]; pg.on("request",lambda r: sent.append(r.method+" "+r.url) if ".supabase.co" in r.url and r.method!="GET" else None); await ch.set_files(f("happo.jpg")); await pg.wait_for_selector("#detail:not([hidden]),#nRow:not([hidden])",timeout=20000)
        if await pg.is_visible("#nShare"):                                                   # sharing is switched on: the choice comes first
            say("offer:",await pg.inner_text("#nHint"),"|",await pg.inner_text("#nDone"),"/",await pg.inner_text("#nShare")); assert "anyone with the link" in await pg.inner_text("#nHint"); await pg.click("#nDone"); await pg.click("#tSaved"); await pg.click('#list .row-main[data-kind="own"]')
        await pg.wait_for_timeout(2200); await settle(pg)
        it=(await pg.evaluate(SAVED))[0]; say("one photo:",json.dumps(it),f"| {off(it):.2f} m from the GPS position"); assert off(it)<.2
        say("  card:",await pg.inner_text("#dMeta"),"|",await pg.input_value("#dInput"),"|",await pg.inner_text("#dTags"),"| picture",await pg.evaluate("()=>{const i=document.getElementById('dPhoto');return [i.hidden,i.naturalWidth,i.naturalHeight,Math.round(i.offsetWidth),Math.round(i.offsetHeight)]}"))
        p=await pg.evaluate(PINS,WHERE); say("  pin:",p); assert p[0]["at"]=="happo" and p[0]["px"]<4 and p[0]["img"]; await pg.screenshot(path=f"{OUT}/p_card.png")
        await pg.fill("#dInput","First chair"); await pg.press("#dInput","Enter"); await pg.click("#dClose")
        names=["happo.jpg","portrait.jpg","tsugaike.png","web.webp","nogps.jpg","tokyo.jpg","broken.jpg"]+(["iphone.heic"] if heic else [])
        await pg.set_input_files("#fPhotos",[f(n) for n in names]); await pg.wait_for_selector("#nRow:not([hidden])",timeout=60000); await pg.wait_for_timeout(2200); await settle(pg)
        say("batch:",await pg.inner_text("#nTitle"),"|",await pg.inner_text("#nHint")); await pg.screenshot(path=f"{OUT}/p_batch.png")
        its=await pg.evaluate(SAVED); say("  worst distance from the GPS position: %.2f m"%max(off(i) for i in its)); assert max(off(i) for i in its)<.2 and len(its)==(5 if heic else 4)
        p=await pg.evaluate(PINS,WHERE); say("  pins:",p); assert all(q["px"]<4 for q in p)
        if heic: assert next(q for q in p if q["at"]=="iphone")["img"] or say("  note: this browser has no HEVC decoder, HEIC pin shows the icon") is None
        await pg.click("#nDone"); await pg.click("#tSaved"); await pg.wait_for_timeout(400)
        say("saved:",await pg.evaluate("()=>[...document.querySelectorAll('#list .sec,#list .row-name')].map(e=>e.textContent)")); await pg.screenshot(path=f"{OUT}/p_saved.png")
        await pg.reload(wait_until="load"); await pg.wait_for_function("()=>window.__map&&window.__map.loaded()",timeout=90000); await pg.wait_for_timeout(2500)
        n=await pg.evaluate("()=>[document.querySelectorAll('.pho').length,document.querySelectorAll('.pho img').length]"); say("after reload: pins, with thumbnail:",n); assert n[0]==len(its)
        await pg.click("#tSaved"); await pg.click('#list .row-main[data-kind="own"]:has-text("Photo 1")'); await pg.wait_for_timeout(2400); await settle(pg)
        up=await pg.evaluate("()=>{const i=document.getElementById('dPhoto');return i.naturalHeight>i.naturalWidth}"); say("portrait photo is upright:",up); assert up; await pg.screenshot(path=f"{OUT}/p_portrait.png")
        await pg.click("#dDelete"); await pg.click("#dDelete"); await pg.wait_for_timeout(400)
        left=await pg.evaluate("()=>new Promise(r=>{const q=indexedDB.open('hakuba-runs',1);q.onsuccess=()=>{const g=q.result.transaction('im').objectStore('im').count();g.onsuccess=()=>r([document.querySelectorAll('.pho').length,g.result])}})"); say("after delete: pins, stored pictures:",left); assert left[0]==len(its)-1
        await pg.set_input_files("#fPhotos",[f("nogps.jpg")]); await pg.wait_for_selector("#nRow:not([hidden])"); say("photo without GPS:",await pg.inner_text("#nTitle"),"|",await pg.inner_text("#nHint")); say("sent to the shared map without a tap on Share:",sent); assert not sent; await pg.screenshot(path=f"{OUT}/p_nogps.png")
        await ctx.close()
async def photo_sizes(s,settle,OUT):             # the note, the card and the four-tool bar on wide, in-between and very narrow screens
    say=s.say
    with tempfile.TemporaryDirectory() as d:
        f,_=make(d)
        for w in (1280,920,320):
            ctx,pg=await s.page(w,800 if w>400 else 640,False,wait=3200); await pg.set_input_files("#fPhotos",[f("happo.jpg"),f("portrait.jpg")]); await pg.wait_for_selector("#nRow:not([hidden])"); await pg.wait_for_timeout(2300); await settle(pg); await pg.screenshot(path=f"{OUT}/p_w{w}_note.png")
            await pg.click("#nDone"); over=await pg.evaluate("()=>{const t=document.getElementById('tools').getBoundingClientRect();return [Math.round(t.left),Math.round(innerWidth-t.right),Math.round(t.height)]}")
            await pg.click("#tSaved"); await pg.click('#list .row-main[data-kind="own"]'); await pg.wait_for_timeout(2300); await settle(pg); await pg.screenshot(path=f"{OUT}/p_w{w}_card.png")
            cl=await pg.evaluate("()=>{const t=document.getElementById('tools').getBoundingClientRect(),d=document.getElementById('detail').getBoundingClientRect();return t.width?Math.round(t.left-d.right):'tools hidden'}"); say(f"{w} px wide: toolbar margins left/right/height {over} | gap between card and toolbar {cl}"); assert over[0]>=0 and over[1]>=0; await ctx.close()
