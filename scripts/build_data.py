import json, math, re, numpy as np, os
from PIL import Image
R=6378137.0; WORLD=2*math.pi*R
core=np.load("data/dem_core_z14.npy")      # z14-256 grid, origin tile (3614*4, 1596*4)
ctx=np.load("data/dem_ctx_z12.npy")        # z12-256 grid, origin tile (903*4, 399*4)
H,W=core.shape
core15=core.reshape(H//2,2,W//2,2).mean((1,3))                 # z13-256 == z12-512 grid
core30=core.reshape(H//4,4,W//4,4).mean((1,3))
ctx30=ctx.copy(); ox=(3614-903*4)*256; oy=(1596-399*4)*256
ctx30[oy:oy+core30.shape[0], ox:ox+core30.shape[1]]=core30
def enc(a,path):
    v=np.clip(np.round(np.nan_to_num(a,nan=0.0)*4),0,65535).astype(np.uint16)
    rgb=np.zeros(a.shape+(3,),np.uint8); rgb[...,0]=v>>8; rgb[...,1]=v&255
    Image.fromarray(rgb).save(path,optimize=True); print(path,a.shape,round(os.path.getsize(path)/1e6,2),"MB")
os.makedirs("site",exist_ok=True)
enc(core15,"site/dem_core.png"); enc(ctx30,"site/dem_ctx.png")
# --- elevation sampler on the 7.66 m grid
Z=14; N=2**Z*256; X0=3614*4*256; Y0=1596*4*256
def px(lon,lat):
    x=(lon+180)/360*N; s=math.sin(math.radians(lat)); y=(0.5-math.log((1+s)/(1-s))/(4*math.pi))*N
    return x-X0-0.5, y-Y0-0.5
def elev(lon,lat):
    x,y=px(lon,lat); x=min(max(x,0),W-1.001); y=min(max(y,0),H-1.001)
    x0=int(x); y0=int(y); fx=x-x0; fy=y-y0
    return float(core[y0,x0]*(1-fx)*(1-fy)+core[y0,x0+1]*fx*(1-fy)+core[y0+1,x0]*(1-fx)*fy+core[y0+1,x0+1]*fx*fy)
def dist(a,b):
    la=math.radians((a[1]+b[1])/2); dx=math.radians(b[0]-a[0])*math.cos(la)*6371008.8; dy=math.radians(b[1]-a[1])*6371008.8
    return math.hypot(dx,dy)
CJK=re.compile(r"[\u3040-\u30ff\u3400-\u9fff]")
def names(s):
    if not s: return None,None
    parts=[p.strip() for p in re.split(r",\s*|\s*[(（]|[)）]",s) if p and p.strip()]
    ja=next((p for p in parts if CJK.search(p)),None); en=next((p for p in parts if not CJK.search(p)),None)
    return en,ja
SHORT=[("Happo","Happo-one"),("47","Hakuba 47"),("Goryu","Hakuba Goryu"),("Iwatake","Iwatake"),("Tsugaike","Tsugaike Kogen"),("Norikura","Norikura"),
       ("Cortina","Cortina"),("Sanosaka","Sanosaka"),("Kashimayari","Kashimayari"),("Jiigatake","Jiigatake")]
areas=[]; aidx={}
for f in json.load(open("data/ski_areas.geojson"))["features"]:
    p=f["properties"]
    if p.get("status")!="operating" or "downhill" not in (p.get("activities") or []): continue
    en,ja=names(p["name"]); short=next((s for k,s in SHORT if k in (en or "")),en)
    aidx[p["id"]]=len(areas); areas.append({"id":p["id"][:8],"name":short,"ja":ja,"full":en})
def densify(c,step=10.0):
    out=[c[0]]; 
    for a,b in zip(c,c[1:]):
        d=dist(a,b); n=max(1,int(math.ceil(d/step)))
        for i in range(1,n+1): t=i/n; out.append((a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t))
    return out
def line_stats(c, nprof=40):
    d=densify(c); e=[elev(*q) for q in d]; cum=[0.0]
    for a,b in zip(d,d[1:]): cum.append(cum[-1]+dist(a,b))
    L=cum[-1]; e=np.array(e); cum=np.array(cum)
    # steepest 60 m stretch
    mx=0.0; j=0
    for i in range(len(d)):
        while cum[i]-cum[j]>60: j+=1
        if i>j and cum[i]-cum[j]>=40: mx=max(mx,abs(e[i]-e[j])/(cum[i]-cum[j]))
    prof=np.interp(np.linspace(0,L,min(nprof,max(2,int(L/25)+1))),cum,e)
    return L,e,mx,prof
runs=[]; skipped=0
for f in json.load(open("data/runs.geojson"))["features"]:
    p=f["properties"]; g=f["geometry"]
    uses=p.get("uses") or []
    if g["type"]!="LineString" or not ({"downhill","snow_park"} & set(uses)): skipped+=1; continue
    c=[(q[0],q[1]) for q in g["coordinates"]]
    if len(c)<2: skipped+=1; continue
    if elev(*c[0])<elev(*c[-1]): c=c[::-1]
    L,e,mx,prof=line_stats(c)
    if L<60: skipped+=1; continue
    top=float(e.max()); bot=float(e.min()); drop=float(e[0]-e[-1])
    en,ja=names(p.get("name"))
    a=next((aidx[s["properties"]["id"]] for s in (p.get("skiAreas") or []) if s["properties"]["id"] in aidx),-1)
    d=p.get("difficulty") or "unknown"
    runs.append({"id":p["id"][:10],"n":en,"j":ja,"a":a,"d":d,"park":"snow_park" in uses,"g":p.get("grooming"),"lit":bool(p.get("lit")),
        "len":round(L),"top":round(top),"bot":round(bot),"drop":round(max(drop,top-bot) if drop>0 else top-bot),
        "avg":round(math.degrees(math.atan2(max(top-bot,0),max(L,1))),1),"max":round(math.degrees(math.atan(mx)),1),
        "c":[[round(x,5),round(y,5)] for x,y in c],"p":[int(round(v)) for v in prof]})
lifts=[]
for f in json.load(open("data/lifts.geojson"))["features"]:
    p=f["properties"]; g=f["geometry"]
    if p.get("status")!="operating" or g["type"]!="LineString": continue
    c=[(q[0],q[1]) for q in g["coordinates"]]; e0,e1=elev(*c[0]),elev(*c[-1])
    if e0>e1: c=c[::-1]; e0,e1=e1,e0
    en,ja=names(p.get("name")); L=sum(dist(a,b) for a,b in zip(c,c[1:]))
    a=next((aidx[s["properties"]["id"]] for s in (p.get("skiAreas") or []) if s["properties"]["id"] in aidx),-1)
    lifts.append({"id":p["id"][:10],"n":en,"j":ja,"a":a,"t":p.get("liftType"),"len":round(L),"bot":round(e0),"top":round(e1),"c":[[round(x,5),round(y,5)] for x,y in c]})
for i,a in enumerate(areas):
    rr=[r for r in runs if r["a"]==i]; ll=[l for l in lifts if l["a"]==i]
    pts=[q for r in rr for q in r["c"]]+[q for l in ll for q in l["c"]]
    xs=[q[0] for q in pts]; ys=[q[1] for q in pts]
    a.update({"runs":len(rr),"lifts":len(ll),"top":max([r["top"] for r in rr]+[l["top"] for l in ll]),"bot":min([r["bot"] for r in rr]+[l["bot"] for l in ll]),
              "bbox":[round(min(xs),4),round(min(ys),4),round(max(xs),4),round(max(ys),4)],"c":[round((min(xs)+max(xs))/2,4),round((min(ys)+max(ys))/2,4)]})
# peaks: snap approximate summit positions to the highest DEM cell nearby, keep only if altitude matches the surveyed height
PEAKS=[("Shirouma-dake","白馬岳",137.7586,36.7586,2932),("Shakushi-dake","杓子岳",137.7575,36.7417,2812),("Hakuba Yari-ga-take","白馬鑓ヶ岳",137.7553,36.7314,2903),
       ("Karamatsu-dake","唐松岳",137.7547,36.6875,2696),("Goryu-dake","五竜岳",137.7528,36.6583,2814),("Kashimayari-ga-take","鹿島槍ヶ岳",137.7469,36.6244,2889),
       ("Jii-ga-take","爺ヶ岳",137.7506,36.5883,2670)]
peaks=[]
for en,ja,lon,lat,h in PEAKS:
    x,y=px(lon,lat); x=int(round(x)); y=int(round(y)); r=90   # ~690 m search radius
    win=core[max(0,y-r):y+r+1,max(0,x-r):x+r+1]; iy,ix=np.unravel_index(np.argmax(win),win.shape)
    gx=max(0,x-r)+ix; gy=max(0,y-r)+iy; hh=float(core[gy,gx])
    mx=(gx+0.5+X0)/N; my=(gy+0.5+Y0)/N
    plon=mx*360-180; plat=math.degrees(math.atan(math.sinh(math.pi*(1-2*my))))
    ok=abs(hh-h)<=12; print("PEAK",en,"dem %.1f"%hh,"survey",h,"OK" if ok else "MISMATCH", round(plon,4),round(plat,4), "moved %.0f m"%dist((lon,lat),(plon,plat)))
    if ok: peaks.append({"n":en,"j":ja,"h":h,"c":[round(plon,5),round(plat,5)]})
with open("site/runs.json","w") as fo:
    fo.write("[\n"+",\n".join(json.dumps(r,ensure_ascii=False,separators=(",",":")) for r in runs)+"\n]\n")
with open("site/lifts.json","w") as fo:
    fo.write("[\n"+",\n".join(json.dumps(r,ensure_ascii=False,separators=(",",":")) for r in lifts)+"\n]\n")
json.dump({"areas":areas,"peaks":peaks},open("data/meta.json","w"),ensure_ascii=False,indent=1)
import collections
print("runs",len(runs),"skipped",skipped,"lifts",len(lifts),"sizes",os.path.getsize("site/runs.json"),os.path.getsize("site/lifts.json"))
print(collections.Counter(r["d"] for r in runs), "no area:",sum(r["a"]<0 for r in runs),"named:",sum(bool(r["n"] or r["j"]) for r in runs))
for a in areas: print(a["name"],"|",a["ja"],"|",a["runs"],"runs",a["lifts"],"lifts",a["bot"],"-",a["top"],"m")
top=sorted(runs,key=lambda r:-r["drop"])[:8]
for r in top: print(" ",r["n"],r["j"],areas[r["a"]]["name"] if r["a"]>=0 else None,r["d"],r["len"],"m",r["top"],"->",r["bot"],"drop",r["drop"],"avg",r["avg"],"max",r["max"])
