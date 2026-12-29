# Shared photos: two separate visitors against a small stand-in for the Supabase project (same paths, same ownership rules).
import json, re, tempfile, threading, uuid, os
from http.server import BaseHTTPRequestHandler, SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote
from t_photos import make, WHERE, PINS
class Fake:
    def __init__(s): s.rows={}; s.files={}; s.users={}; s.fail=False; s.down=False; s.expire=False; s.log=[]; s.boss=set()
def serve(db):
    class H(BaseHTTPRequestHandler):
        protocol_version="HTTP/1.1"
        def log_message(s,*a): pass
        def out(s,code,obj=None,raw=None,ct="application/json"):
            b=raw if raw is not None else json.dumps(obj).encode() if obj is not None else b""
            s.send_response(code); s.send_header("Access-Control-Allow-Origin","*"); s.send_header("Access-Control-Allow-Headers","*,authorization,apikey,content-type,prefer,cache-control"); s.send_header("Access-Control-Allow-Methods","GET,POST,PATCH,DELETE,OPTIONS"); s.send_header("Content-Type",ct); s.send_header("Content-Length",str(len(b))); s.end_headers(); s.wfile.write(b)
        def do_OPTIONS(s): s.out(204)
        def go(s):
            u=urlparse(s.path); q=parse_qs(u.query); p=unquote(u.path); n=int(s.headers.get("Content-Length") or 0); body=s.rfile.read(n) if n else b""; m=s.command; db.log.append((m,p))
            if p.startswith("/storage/v1/object/public/photos/"):
                f=db.files.get(p[33:]); return s.out(200,raw=f,ct="image/jpeg") if f else s.out(400,{"statusCode":"404"})
            if db.down: return s.out(503,{"message":"paused"})
            if s.headers.get("apikey")!="test-key": return s.out(401,{"message":"no key"})
            if db.fail and m!="GET": return s.out(503,{"message":"down"})
            uid=db.users.get((s.headers.get("Authorization") or "")[7:])
            if p=="/auth/v1/signup" or p=="/auth/v1/token":
                if p.endswith("token"):
                    w=json.loads(body)["refresh_token"]; owner=next((v for k,v in db.users.items() if k=="r-"+w or k==w),None)
                    if not owner: return s.out(400,{"msg":"bad refresh"})
                else: owner=str(uuid.uuid4())
                t,r=uuid.uuid4().hex,uuid.uuid4().hex; db.users[t]=owner; db.users["r-"+r]=owner; return s.out(200,{"access_token":t,"refresh_token":r,"expires_in":30 if db.expire else 3600,"user":{"id":owner}})
            if p=="/rest/v1/photos" and m=="GET": a=sorted(db.rows.values(),key=lambda r:r["at"],reverse=True); o=int(q["offset"][0]); return s.out(200,a[o:o+1000])
            if not uid: return s.out(401,{"message":"sign in"})
            if p=="/rest/v1/rpc/is_boss": return s.out(200,uid in db.boss)
            if p=="/rest/v1/photos":
                if m=="POST":
                    r=json.loads(body); assert set(r)=={"id","name","lng","lat","ele","taken","acc","w","h"},r
                    if r["id"] in db.rows: return s.out(409,{"code":"23505","message":"duplicate"})
                    r.update(owner=uid,at="2026-12-29T21:00:%02d+00:00"%len(db.rows)); db.rows[r["id"]]=r; return s.out(201,[r])
                i=q["id"][0][3:]; r=db.rows.get(i)
                if not r or (r["owner"]!=uid and not (m=="DELETE" and uid in db.boss)): return s.out(200,[])
                if m=="DELETE": del db.rows[i]
                else: r.update(json.loads(body))
                return s.out(200,[r])
            if p.startswith("/storage/v1/object/photos"):
                if m=="DELETE": [db.files.pop(k,None) for k in json.loads(body)["prefixes"] if k.startswith(uid) or uid in db.boss]; return s.out(200,[])
                k=p[26:]
                if not k.startswith(uid+"/"): return s.out(400,{"statusCode":"403","message":"not your folder"})
                if k in db.files: return s.out(400,{"statusCode":"409","message":"Duplicate"})
                assert body[:2]==b"\xff\xd8" and len(body)<614400 and b"Exif" not in body[:4000]; db.files[k]=body; return s.out(200,{"Key":k})
            s.out(404,{"message":p})
        do_GET=do_POST=do_PATCH=do_DELETE=go
    h=ThreadingHTTPServer(("127.0.0.1",0),H); threading.Thread(target=h.serve_forever,daemon=True).start(); return h
def site(root,html):                             # the page with the stand-in's address in it; Chrome would not let a page patched in flight reach this machine
    class H(SimpleHTTPRequestHandler):
        def __init__(s,*a,**k): super().__init__(*a,directory=root,**k)
        def log_message(s,*a): pass
        def do_GET(s):
            if s.path.split("?")[0]!="/index.html": return super().do_GET()
            b=html.encode(); s.send_response(200); s.send_header("Content-Type","text/html; charset=utf-8"); s.send_header("Content-Length",str(len(b))); s.end_headers(); s.wfile.write(b)
    h=ThreadingHTTPServer(("127.0.0.1",0),H); threading.Thread(target=h.serve_forever,daemon=True).start(); return h
async def shared(s,settle,OUT):
    say=s.say; db=Fake(); srv=serve(db); url=f"http://127.0.0.1:{srv.server_port}"; here=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    html=open(os.path.join(here,"site","index.html"),encoding="utf-8").read(); html,n=re.subn(r"\(u=>u\?\{url:u,key:'[^']*'\}:null\)\('[^']*'\)",lambda m:"({url:'"+url+"',key:'test-key'})",html); assert n==1; web=site(os.path.join(here,"site"),html)
    async def visitor(w,h,touch):
        ctx=await s.b.new_context(viewport={"width":w,"height":h},device_scale_factor=2,has_touch=touch,is_mobile=touch); from t_all import HOOK; await ctx.add_init_script(HOOK)
        pg=await ctx.new_page(); pg.on("pageerror",lambda e:s.errs.append("pageerror: "+str(e)[:300])); await open_(pg); return ctx,pg
    async def open_(pg):
        await pg.goto(f"http://127.0.0.1:{web.server_port}/index.html",wait_until="load"); await pg.wait_for_function("()=>window.__map&&window.__map.loaded()",timeout=90000); await pg.wait_for_timeout(3300)
    row=lambda t:f'#list .row-main[data-kind="own"]:has-text("{t}")'
    pins="()=>[document.querySelectorAll('.pho').length,document.querySelectorAll('.pho.theirs').length,[...document.querySelectorAll('.pho img')].filter(i=>i.complete&&i.naturalWidth).length]"
    with tempfile.TemporaryDirectory() as d:
        f,heic=make(d); a,pa=await visitor(390,760,True); b,pb=await visitor(1280,800,False)
        await pa.set_input_files("#fPhotos",[f("happo.jpg"),f("portrait.jpg"),f("tsugaike.png"),f("nogps.jpg")]); await pa.wait_for_selector("#nShare:not([hidden])",timeout=30000); await pa.wait_for_timeout(2200); await settle(pa)
        say("before sharing:",await pa.inner_text("#nTitle"),"|",await pa.inner_text("#nHint"),"|",await pa.inner_text("#nDone"),"/",await pa.inner_text("#nShare")); await pa.screenshot(path=f"{OUT}/s_offer.png"); assert not db.rows and not db.files and not db.users      # nothing leaves the device before the tap
        await pa.click("#nShare"); await pa.wait_for_function("()=>/shared$/.test(document.getElementById('nTitle').textContent)",timeout=30000); db.rows or say("nothing arrived:",await pa.inner_text("#nHint"),db.log[-12:]); say("shared:",await pa.inner_text("#nTitle"),"|",await pa.inner_text("#nHint"),"| rows",len(db.rows),"files",len(db.files),"largest",max(map(len,db.files.values()))//1024,"KB"); assert len(db.rows)==3 and len(db.files)==6 and len(set(r["owner"] for r in db.rows.values()))==1
        local=await pa.evaluate("()=>Object.keys(JSON.parse(localStorage.getItem('hakuba-runs.v1.mine')||'{}')).length"); assert local==0; await pa.click("#nDone")
        await open_(pb); p=await pb.evaluate(pins); say("second visitor sees pins, theirs, loaded thumbnails:",p); assert p==[3,3,3]
        q=await pb.evaluate(PINS,WHERE); assert all(x["px"]<4 for x in q),q
        await pb.click("#tSaved"); await pb.wait_for_timeout(300); say("  their list:",await pb.evaluate("()=>[...document.querySelectorAll('#list .sec,#list .row-name')].map(e=>e.textContent)")); await pb.click(row("Photo 1")); await pb.wait_for_timeout(2300); await settle(pb)
        c=await pb.evaluate("()=>({meta:dMeta.textContent,name:dName.textContent,nameShown:!dName.hidden,edit:!dInput.hidden,del:!dDelete.hidden,share:!dShare.hidden,pic:dPhoto.naturalWidth})"); say("  card:",json.dumps(c,ensure_ascii=False)); assert c["nameShown"] and not c["edit"] and not c["del"] and not c["share"] and c["pic"]>700; await pb.screenshot(path=f"{OUT}/s_theirs.png")
        db.expire=True; await pa.reload(wait_until="load"); await pa.wait_for_function("()=>window.__map&&window.__map.loaded()"); await pa.wait_for_timeout(3000); p=await pa.evaluate(pins); say("first visitor after reload: pins, theirs, thumbnails:",p); assert p==[3,0,3]
        await pa.click("#tSaved"); await pa.wait_for_timeout(300); await pa.click(row("Photo 1")); await pa.wait_for_timeout(2300); await pa.fill("#dInput","First chair"); await pa.press("#dInput","Enter"); await pa.wait_for_timeout(500); say("renamed by its owner:",[r["name"] for r in db.rows.values()]); assert "First chair" in [r["name"] for r in db.rows.values()]; await pa.screenshot(path=f"{OUT}/s_mine.png")
        await pa.click("#dDelete"); await pa.click("#dDelete"); await pa.wait_for_timeout(700); say("deleted by its owner: rows",len(db.rows),"files",len(db.files)); assert len(db.rows)==2 and len(db.files)==4
        await pb.set_input_files("#fPhotos",[f("web.webp")]); await pb.wait_for_selector("#nShare:not([hidden])"); db.fail=True; await pb.click("#nShare"); await pb.wait_for_function("()=>/Nothing was shared/.test(document.getElementById('nTitle').textContent)",timeout=20000); say("server down:",await pb.inner_text("#nHint")); assert (await pb.evaluate("()=>Object.keys(JSON.parse(localStorage.getItem('hakuba-runs.v1.mine'))).length"))==1
        db.fail=False; await pb.click("#nShare"); await pb.wait_for_selector("#detail:not([hidden])",timeout=20000); say("then again:",await pb.inner_text("#dMeta"),"| rows",len(db.rows)); assert len(db.rows)==3 and len(set(r["owner"] for r in db.rows.values()))==2
        await pb.set_input_files("#fPhotos",[f("portrait.jpg")]); await pb.wait_for_timeout(1800); assert len(db.rows)==3; say("a photo somebody already shared opens instead of doubling:",await pb.inner_text("#dMeta"))
        me=next(r["owner"] for r in db.rows.values() if r["taken"].startswith("2025-02-17")); db.boss.add(me); other=[r for r in db.rows.values() if r["owner"]!=me]; n,m=len(db.rows),len(db.files); await open_(pb); await pb.wait_for_timeout(500); await pb.click("#tSaved"); await pb.click(row(other[0]["name"])); await pb.wait_for_timeout(2300)
        assert await pb.is_visible("#dDelete") and not await pb.is_visible("#dInput"); await pb.click("#dDelete"); await pb.click("#dDelete"); await pb.wait_for_timeout(700); say("the map's owner removes somebody else's photo: rows",n,"->",len(db.rows),"files",m,"->",len(db.files)); assert len(db.rows)==n-1 and len(db.files)==m-2 and other[0]["id"] not in db.rows
        db.down=True; await open_(pb); t=await pb.evaluate("()=>document.getElementById('sync').textContent"); say("project paused: map loads, note in the list:",t); assert "could not be loaded" in t; srv.shutdown(); await a.close(); await b.close(); web.shutdown()
