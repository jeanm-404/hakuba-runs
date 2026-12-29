# Laser-scan elevation (GSI DEM5A, 5 m) for one resort: terrain tiles at zooms 13-14 and re-measured run altitudes.
# Usage: build_dem_hi.py <name> <x0> <x1> <y0> <y1> <area index>    z13 tile range for the terrain files
import sys, io, os, time, math, json, numpy as np, requests, cv2
from PIL import Image
from concurrent.futures import ThreadPoolExecutor
name,x0,x1,y0,y1,AREA=sys.argv[1],*map(int,sys.argv[2:7])
S=requests.Session()
def fetch(x,y):
    for a in range(4):
        try:
            r=S.get(f"https://cyberjapandata.gsi.go.jp/xyz/dem5a_png/15/{x}/{y}.png",timeout=40)
            if r.status_code==404: return None
            r.raise_for_status()
            v=np.asarray(Image.open(io.BytesIO(r.content)).convert("RGB"),dtype=np.int64); v=v[...,0]*65536+v[...,1]*256+v[...,2]
            h=np.where(v<2**23,v*0.01,(v-2**24)*0.01).astype(np.float32); h[v==2**23]=np.nan; return h
        except Exception: time.sleep(1.5*(a+1))
    return None
# mosaic on the z14/512 grid (3.8 m): the z13 block plus one z14 tile of margin all round
gx0,gx1,gy0,gy1=x0*2-1,(x1+1)*2,y0*2-1,(y1+1)*2            # z14 tiles
X0,X1,Y0,Y1=gx0*2,(gx1+1)*2-1,gy0*2,(gy1+1)*2-1            # z15 tiles of 256 px
M=np.full(((Y1-Y0+1)*256,(X1-X0+1)*256),np.nan,np.float32); jobs=[(x,y) for y in range(Y0,Y1+1) for x in range(X0,X1+1)]
with ThreadPoolExecutor(6) as ex:
    for (x,y),h in zip(jobs,ex.map(lambda p:fetch(*p),jobs)):
        if h is not None: M[(y-Y0)*256:(y-Y0+1)*256,(x-X0)*256:(x-X0+1)*256]=h
print("laser DEM",M.shape,"missing %.2f%%"%(100*np.isnan(M).mean()))
# the valley-wide 10 m model on the same grid, to fill gaps and to meet the surrounding terrain without a step
core=np.load("data/dem_core_z14.npy"); H,W=core.shape; c15=core.reshape(H//2,2,W//2,2).mean((1,3))      # z12/512 grid, 15 m
ox=(gx0-3614*4)*128; oy=(gy0-1596*4)*128; ww=(gx1-gx0+1)*128; hh=(gy1-gy0+1)*128
coarse=cv2.resize(c15[oy:oy+hh,ox:ox+ww],(M.shape[1],M.shape[0]),interpolation=cv2.INTER_LINEAR)
diff=np.where(np.isnan(M),0,M-coarse); print("laser minus 10 m model: mean %.2f m, sd %.2f m, max abs %.1f m"%(diff.mean(),diff.std(),np.abs(diff).max()))
valid=(~np.isnan(M)).astype(np.float32)
# feather: full laser detail inside the z13 block, easing to the coarse model over ~120 m at its border
wgt=np.zeros_like(M); wgt[512:-512,512:-512]=1; wgt=cv2.GaussianBlur(wgt,(0,0),16); inner=np.zeros_like(M); inner[512+48:-512-48,512+48:-512-48]=1
wgt=np.minimum(cv2.GaussianBlur(inner,(0,0),16)*1.0,1)*cv2.GaussianBlur(valid,(0,0),4)
D=coarse+wgt*diff
np.save(f"data/dem_hi_{name}.npy",np.where(np.isnan(M),coarse,M)); json.dump({"gx0":gx0,"gy0":gy0},open(f"data/dem_hi_{name}.json","w"))
def terr(a):
    v=np.round(a*4)/4+32768.0; rgb=np.zeros(a.shape+(3,),np.uint8); iv=np.floor(v).astype(np.int64)
    rgb[...,0]=iv>>8; rgb[...,1]=iv&255; rgb[...,2]=np.round((v-iv)*256).astype(np.uint8); return rgb
tot=0; cnt=0
blk=D[512:-512,512:-512]                                   # exactly the z13 block
for z,fz,arr in ((14,1,blk),(13,2,blk.reshape(blk.shape[0]//2,2,blk.shape[1]//2,2).mean((1,3)))):
    for ty in range(arr.shape[0]//512):
        for tx in range(arr.shape[1]//512):
            t=terr(arr[ty*512:(ty+1)*512,tx*512:(tx+1)*512]); p=f"site/dem/{z}_{(x0*2)//fz+tx}_{(y0*2)//fz+ty}.webp"
            Image.fromarray(t).save(p,"WEBP",lossless=True,quality=100,method=6,exact=True); assert (np.asarray(Image.open(p).convert("RGB"))==t).all()
            tot+=os.path.getsize(p); cnt+=1
print("terrain tiles",cnt,round(tot/1e6,2),"MB")
# ---- re-measure this resort's runs on the laser model
Hm=np.where(np.isnan(M),coarse,M); N=2**14*512; PX0=gx0*512; PY0=gy0*512
def px(lon,lat):
    x=(lon+180)/360*N; s=math.sin(math.radians(lat)); y=(0.5-math.log((1+s)/(1-s))/(4*math.pi))*N; return x-PX0-0.5,y-PY0-0.5
def elev(lon,lat):
    x,y=px(lon,lat)
    if not (1<=x<Hm.shape[1]-2 and 1<=y<Hm.shape[0]-2): return None
    a=int(x); b=int(y); fx=x-a; fy=y-b
    return float(Hm[b,a]*(1-fx)*(1-fy)+Hm[b,a+1]*fx*(1-fy)+Hm[b+1,a]*(1-fx)*fy+Hm[b+1,a+1]*fx*fy)
def dist(a,b):
    la=math.radians((a[1]+b[1])/2); return math.hypot(math.radians(b[0]-a[0])*math.cos(la)*6371008.8,math.radians(b[1]-a[1])*6371008.8)
def densify(c,step=5.0):
    out=[c[0]]
    for a,b in zip(c,c[1:]):
        n=max(1,int(math.ceil(dist(a,b)/step)))
        for i in range(1,n+1): t=i/n; out.append((a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t))
    return out
runs=json.load(open("site/runs.json")); ch=0; dl=[]
for r in runs:
    if r["a"]!=AREA: continue
    d=densify(r["c"]); e=[elev(*q) for q in d]
    if any(v is None for v in e): continue
    e=np.array(e); cum=np.concatenate([[0],np.cumsum([dist(a,b) for a,b in zip(d,d[1:])])]); L=cum[-1]
    mx=0.0; j=0
    for i in range(len(d)):
        while cum[i]-cum[j]>60: j+=1
        if i>j and cum[i]-cum[j]>=40: mx=max(mx,abs(e[i]-e[j])/(cum[i]-cum[j]))
    top=float(e.max()); bot=float(e.min()); dl.append((round(top)-r["top"],round(bot)-r["bot"]))
    r.update({"top":round(top),"bot":round(bot),"drop":round(top-bot),"avg":round(math.degrees(math.atan2(top-bot,max(L,1))),1),"max":round(math.degrees(math.atan(mx)),1),
              "p":[int(round(v)) for v in np.interp(np.linspace(0,L,len(r["p"])),cum,e)],"lidar":1}); ch+=1
with open("site/runs.json","w") as fo:
    fo.write("[\n"+",\n".join(json.dumps(r,ensure_ascii=False,separators=(",",":")) for r in runs)+"\n]\n")
print("runs re-measured",ch,"| change in top/bottom vs 10 m model (m):",dl[:8])
