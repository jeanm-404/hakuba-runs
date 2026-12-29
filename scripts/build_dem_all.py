# Laser-scan elevation (GSI 5 m: DEM5A, then 5B, 5C where A is missing) for every resort:
# one mosaic on the z14/512 grid (3.8 m), terrain tiles at zooms 13-14, and all runs re-measured.
import sys, io, os, time, math, json, numpy as np, requests, cv2
from PIL import Image
from concurrent.futures import ThreadPoolExecutor
S=json.load(open("data/sets.json")); Z14={tuple(t) for t in S["z14"]}; T13={(x>>1,y>>1) for x,y in Z14}|{tuple(t) for t in S.get("z13",[])}      # the resorts, and the mountain side up to the main ridge
ALL={(x*2+i,y*2+j) for x,y in T13 for i in (0,1) for j in (0,1)}
NEED={(x+i,y+j) for x,y in ALL for i in (-1,0,1) for j in (-1,0,1) if 14456<=x+i<=14471 and 6384<=y+j<=6403}   # stay inside the valley-wide model
gx0=min(x for x,y in NEED); gx1=max(x for x,y in NEED); gy0=min(y for x,y in NEED); gy1=max(y for x,y in NEED)
Wd=(gx1-gx0+1)*512; H=(gy1-gy0+1)*512; print("grid z14 x",gx0,gx1,"y",gy0,gy1,"->",Wd,"x",H)
os.makedirs("data/dem5",exist_ok=True); ses=requests.Session()
def fetch(layer,x,y):
    pth=f"data/dem5/{layer}_{x}_{y}.png"
    if os.path.exists(pth):
        b=open(pth,"rb").read()
        if not b: return None
    else:
        b=None
        for a in range(4):
            try:
                r=ses.get(f"https://cyberjapandata.gsi.go.jp/xyz/{layer}_png/15/{x}/{y}.png",timeout=40)
                if r.status_code==404: b=b""; break
                r.raise_for_status(); b=r.content; break
            except Exception: time.sleep(1.5*(a+1))
        if b is None: raise RuntimeError(f"fetch failed {layer} {x} {y}")
        open(pth,"wb").write(b)
        if not b: return None
    v=np.asarray(Image.open(io.BytesIO(b)).convert("RGB"),dtype=np.int64); v=v[...,0]*65536+v[...,1]*256+v[...,2]
    h=np.where(v<2**23,v*0.01,(v-2**24)*0.01).astype(np.float32); h[v==2**23]=np.nan; return h
M=np.full((H,Wd),np.nan,np.float32); src=np.zeros((H,Wd),np.uint8)
jobs=[(x*2+i,y*2+j) for x,y in sorted(NEED) for i in (0,1) for j in (0,1)]
for li,layer in enumerate(("dem5a","dem5b","dem5c"),1):
    todo=[q for q in jobs if np.isnan(M[(q[1]-gy0*2)*256:(q[1]-gy0*2+1)*256,(q[0]-gx0*2)*256:(q[0]-gx0*2+1)*256]).any()]
    with ThreadPoolExecutor(6) as ex:
        for (x,y),h in zip(todo,ex.map(lambda p:fetch(layer,*p),todo)):
            if h is None: continue
            sl=(slice((y-gy0*2)*256,(y-gy0*2+1)*256),slice((x-gx0*2)*256,(x-gx0*2+1)*256))
            fill=np.isnan(M[sl])&~np.isnan(h); M[sl][fill]=h[fill]; src[sl][fill]=li
    print(layer,"tiles asked",len(todo),"| still missing %.2f%%"%(100*np.isnan(M).mean())); sys.stdout.flush()
# the valley-wide 10 m model on the same grid: fills gaps and is what the terrain eases to at the edge of the laser area
core=np.load("data/dem_core_z14.npy"); h_,w_=core.shape; c15=core.reshape(h_//2,2,w_//2,2).mean((1,3))
ox=(gx0-3614*4)*128; oy=(gy0-1596*4)*128; assert ox>=0 and oy>=0 and ox+Wd//4<=c15.shape[1] and oy+H//4<=c15.shape[0]
coarse=cv2.resize(c15[oy:oy+H//4,ox:ox+Wd//4],(Wd,H),interpolation=cv2.INTER_LINEAR)
valid=~np.isnan(M); diff=np.where(valid,M-coarse,0)
def stat(mask,label):
    v=valid&mask; d=diff[v]; print(f"{label}: laser cover {100*v.sum()/max(mask.sum(),1):.1f}% | laser minus 10 m model: mean {d.mean():.2f} m, sd {d.std():.2f} m")
inset=np.zeros((H,Wd),bool)
for x,y in Z14: inset[(y-gy0)*512:(y-gy0+1)*512,(x-gx0)*512:(x-gx0+1)*512]=True
stat(inset,"all resort tiles")
for lab,li in (("5A",1),("5B",2),("5C",3)): print(f"  source {lab}: {100*(src[inset]==li).mean():.1f}% of resort tiles")
area=np.zeros((H,Wd),np.float32)
for x,y in ALL: area[(y-gy0)*512:(y-gy0+1)*512,(x-gx0)*512:(x-gx0+1)*512]=1
inner=cv2.erode(area,np.ones((97,97),np.uint8))                                   # 48 px (~185 m) in from the edge of the laser area
wgt=np.minimum(cv2.GaussianBlur(inner,(0,0),16),1)*cv2.GaussianBlur(valid.astype(np.float32),(0,0),4)
wgt[~valid]=0
D=coarse+wgt*diff
Hm=np.where(valid,M,coarse)
np.save("data/dem_all.npy",Hm); np.save("data/dem_all_valid.npy",valid); json.dump({"gx0":gx0,"gy0":gy0,"w":Wd,"h":H},open("data/dem_all.json","w"))
def terr(a):
    v=np.round(a*4)/4+32768.0; rgb=np.zeros(a.shape+(3,),np.uint8); iv=np.floor(v).astype(np.int64)
    rgb[...,0]=iv>>8; rgb[...,1]=iv&255; rgb[...,2]=np.round((v-iv)*256).astype(np.uint8); return rgb
def save(z,x,y,a):
    t=terr(a); p=f"site/dem/{z}_{x}_{y}.webp"; Image.fromarray(t).save(p,"WEBP",lossless=True,quality=100,method=6,exact=True)
    assert (np.asarray(Image.open(p).convert("RGB"))==t).all(); return os.path.getsize(p)
tot=0; cnt=0
for x,y in sorted(Z14):
    tot+=save(14,x,y,D[(y-gy0)*512:(y-gy0+1)*512,(x-gx0)*512:(x-gx0+1)*512]); cnt+=1
for x,y in sorted(T13):
    b=D[(y*2-gy0)*512:(y*2-gy0+2)*512,(x*2-gx0)*512:(x*2-gx0+2)*512]; tot+=save(13,x,y,b.reshape(512,2,512,2).mean((1,3))); cnt+=1
print("terrain tiles",cnt,round(tot/1e6,2),"MB")
# ---- re-measure every run on the laser model
N=2**14*512; PX0=gx0*512; PY0=gy0*512
def px(lon,lat):
    x=(lon+180)/360*N; s=math.sin(math.radians(lat)); y=(0.5-math.log((1+s)/(1-s))/(4*math.pi))*N; return x-PX0-0.5,y-PY0-0.5
def elev(lon,lat):
    x,y=px(lon,lat)
    if not (1<=x<Wd-2 and 1<=y<H-2): return None
    a=int(x); b=int(y); fx=x-a; fy=y-b
    if not valid[b:b+2,a:a+2].all(): return None
    return float(Hm[b,a]*(1-fx)*(1-fy)+Hm[b,a+1]*fx*(1-fy)+Hm[b+1,a]*(1-fx)*fy+Hm[b+1,a+1]*fx*fy)
def dist(a,b):
    la=math.radians((a[1]+b[1])/2); return math.hypot(math.radians(b[0]-a[0])*math.cos(la)*6371008.8,math.radians(b[1]-a[1])*6371008.8)
def densify(c,step=5.0):
    out=[c[0]]
    for a,b in zip(c,c[1:]):
        n=max(1,int(math.ceil(dist(a,b)/step)))
        for i in range(1,n+1): t=i/n; out.append((a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t))
    return out
runs=json.load(open("site/runs.json")); ch=0; skip=0; dt=[]; db=[]
for r in runs:
    d=densify(r["c"]); e=[elev(*q) for q in d]
    if any(v is None for v in e): skip+=1; r.pop("lidar",None) if False else None; continue
    e=np.array(e); cum=np.concatenate([[0],np.cumsum([dist(a,b) for a,b in zip(d,d[1:])])]); L=cum[-1]
    mx=0.0; j=0
    for i in range(len(d)):
        while cum[i]-cum[j]>60: j+=1
        if i>j and cum[i]-cum[j]>=40: mx=max(mx,abs(e[i]-e[j])/(cum[i]-cum[j]))
    top=float(e.max()); bot=float(e.min())
    if not r.get("lidar"): dt.append(round(top)-r["top"]); db.append(round(bot)-r["bot"])
    r.update({"top":round(top),"bot":round(bot),"drop":round(top-bot),"avg":round(math.degrees(math.atan2(top-bot,max(L,1))),1),"max":round(math.degrees(math.atan(mx)),1),
              "p":[int(round(v)) for v in np.interp(np.linspace(0,L,len(r["p"])),cum,e)],"lidar":1}); ch+=1
with open("site/runs.json","w") as fo:
    fo.write("[\n"+",\n".join(json.dumps(r,ensure_ascii=False,separators=(",",":")) for r in runs)+"\n]\n")
dt=np.array(dt); db=np.array(db)
print(f"runs re-measured {ch} of {len(runs)} (not fully on laser data: {skip}) | newly measured {len(dt)}: top changed by median {np.median(np.abs(dt)):.0f} m, max {np.abs(dt).max() if len(dt) else 0} m; bottom median {np.median(np.abs(db)):.0f} m, max {np.abs(db).max() if len(db) else 0} m")
