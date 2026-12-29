# 0.5 m winter imagery and the plain aerial photo for every resort, one z14 tile (about 2 km) at a time.
#  winter colour and darkness: the real winter satellite image (10 m), moved by a fixed few metres to sit on the aerial photo
#  where trees and edges are: GSI aerial photo (0.5 m, snow-free, autumn)
#  fine relief on the snow: GSI laser-scan elevation (5 m), lit from where the sun stood in the winter image
#  crown texture inside stands the photo shows only as shadow: generated, not observed
# Usage: build_img_all.py pilot            estimate the shift between winter image and aerial photo on a few tiles
#        build_img_all.py run <part> <n>   build every n-th tile starting at <part>
#        build_img_all.py one <x> <y>      build a single z14 tile
import sys, io, os, time, math, gc, json, zlib, numpy as np, requests, cv2
from PIL import Image
from concurrent.futures import ThreadPoolExecutor
Image.MAX_IMAGE_PIXELS=None
SETS=json.load(open("data/sets.json")); Z14=sorted(tuple(t) for t in SETS["z14"]); FINE={tuple(t) for t in SETS["fine"]}
SUN_AZ,SUN_EL=float(os.environ.get("SUN_AZ","160.3")),float(os.environ.get("SUN_EL","30.7"))
DX,DY=float(os.environ.get("SHIFT_DX","0")),float(os.environ.get("SHIFT_DY","0"))     # in 0.48 m pixels: winter(y+DY,x+DX) sits on the photo
f=16; k=2.0; p=256
os.makedirs("data/a18",exist_ok=True); os.makedirs("data/a17",exist_ok=True); os.makedirs("site/raw",exist_ok=True)
ses=requests.Session()
def get(z,x,y):
    pth=f"data/a{z}/{x}_{y}.jpg"
    if os.path.exists(pth): b=open(pth,"rb").read()
    else:
        b=None
        for a in range(5):
            try:
                r=ses.get(f"https://cyberjapandata.gsi.go.jp/xyz/seamlessphoto/{z}/{x}/{y}.jpg",timeout=40)
                if r.status_code==404: b=b""; break
                r.raise_for_status(); b=r.content; break
            except Exception: time.sleep(1.5*(a+1))
        if b is None: raise RuntimeError(f"aerial fetch failed {z}/{x}/{y}")
        tmp=pth+f".{os.getpid()}.tmp"; open(tmp,"wb").write(b); os.replace(tmp,pth)
    return np.asarray(Image.open(io.BytesIO(b)).convert("RGB")) if b else None
def tile18(q):
    x,y=q; t=get(18,x,y)
    if t is not None: return t,0
    t=get(17,x>>1,y>>1)
    if t is None: return None,2
    i,j=x&1,y&1; return cv2.resize(t[j*128:(j+1)*128,i*128:(i+1)*128],(256,256),interpolation=cv2.INTER_CUBIC),1
blur=lambda x,sg: cv2.GaussianBlur(x,(0,0),sg)
step=lambda lo,hi,x: np.clip((x-lo)/(hi-lo),0,1)
core=None; DEM=np.load("data/dem_all.npy",mmap_mode="r"); DO=json.load(open("data/dem_all.json"))
def window(tx,ty,pilot=False):
    global core
    if core is None: core=np.asarray(Image.open("data/core_mosaic.png")).astype(np.float32)/255
    X0,Y0=tx*16-1,ty*16-1; H=Wd=18*256
    A8=np.zeros((H,Wd,3),np.uint8); jobs=[(X0+i,Y0+j) for j in range(18) for i in range(18)]; low=miss=0; missing=np.zeros((H,Wd),bool)
    with ThreadPoolExecutor(8) as ex:
        for (x,y),(t,st) in zip(jobs,ex.map(tile18,jobs)):
            sl=(slice((y-Y0)*256,(y-Y0+1)*256),slice((x-X0)*256,(x-X0+1)*256))
            if t is None: miss+=1; missing[sl]=True; continue
            low+=st; A8[sl]=t
    n=Wd//f; m=H//f; wx0=tx*256-16-7228*512; wy0=ty*256-16-3192*512; pad=8
    ys=np.clip(np.arange(wy0-pad,wy0+m+pad),0,core.shape[0]-1); xs=np.clip(np.arange(wx0-pad,wx0+n+pad),0,core.shape[1]-1)
    crop=core[np.ix_(ys,xs)]
    Mx=np.float32([[1,0,DX/f],[0,1,DY/f]])
    W=np.clip(cv2.warpAffine(crop,Mx,(n+2*pad,m+2*pad),flags=cv2.INTER_CUBIC|cv2.WARP_INVERSE_MAP,borderMode=cv2.BORDER_REPLICATE)[pad:-pad,pad:-pad],0,1).copy()
    sat=np.empty((H,Wd),np.float32); val=np.empty((H,Wd),np.float32); L=np.empty((H,Wd),np.float32)
    for r0 in range(0,H,1024):
        a=A8[r0:r0+1024].astype(np.float32)/255; hsv=cv2.cvtColor(a,cv2.COLOR_RGB2HSV); sat[r0:r0+1024]=hsv[...,1]; val[r0:r0+1024]=hsv[...,2]; L[r0:r0+1024]=a.mean(-1)
    Lm=blur(L,2.0*k); std=np.sqrt(np.maximum(blur(L*L,2.0*k)-Lm*Lm,0)); del Lm
    m0=np.maximum.reduce([step(0.42,0.62,sat), step(0.38,0.22,val), 0.8*step(0.035,0.08,std)]); del sat,val
    m0[missing]=0; m0=blur(m0,1.0*k)
    S_lr=np.stack([cv2.GaussianBlur(cv2.dilate(W[...,c],np.ones((25,25),np.uint8)),(0,0),6.0) for c in range(3)],-1)
    S_lr=np.maximum(S_lr,W); dark_lr=(S_lr-W).mean(-1)
    if pilot:
        small=cv2.resize(m0,(Wd//4,H//4),interpolation=cv2.INTER_AREA); res=[]
        for dy in range(-32,33,4):
            for dx in range(-32,33,4):
                c=cv2.resize(np.roll(small,(dy//4,dx//4),(0,1)),(n,m),interpolation=cv2.INTER_AREA); res.append((np.corrcoef(c[16:-16,16:-16].ravel(),dark_lr[16:-16,16:-16].ravel())[0,1],dx,dy))
        res.sort(reverse=True); top=res[:5]; w=np.array([r[0] for r in top]); w=w-res[len(res)//2][0]
        return res[0], (float((w*[r[1] for r in top]).sum()/w.sum()), float((w*[r[2] for r in top]).sum()/w.sum())), [r[0] for r in res if r[1]==0 and r[2]==0][0]
    Lb=blur(L,2.5*k); hp=(L-Lb)/(Lb+0.1); del L,Lb
    N=np.empty((H,Wd),np.float32)
    for (x,y) in jobs:                                           # the same noise for a place whichever tile is being built
        N[(y-Y0)*256:(y-Y0+1)*256,(x-X0)*256:(x-X0+1)*256]=np.random.default_rng(zlib.crc32(b"%d_%d"%(x,y))).standard_normal((256,256),dtype=np.float32)
    N=(blur(N,3.0)-blur(N,7.0))/0.0585                           # blobs about 5 m across; the divisor is the field's standard deviation
    wt=step(0.02,0.05,std); del std
    hp=wt*hp+(1-wt)*0.27*np.clip(N,-2,2); del N,wt
    mfine=m0*np.clip(1-1.2*hp,0.3,1.8); del hp
    R=np.clip((mfine+0.12)/(blur(m0,6.0*k)+0.12),0,3.0); R[missing]=1.0; del m0,mfine; gc.collect()
    d=np.asarray(DEM[(ty-DO["gy0"])*512-p//8:(ty-DO["gy0"])*512-p//8+H//8,(tx-DO["gx0"])*512-p//8:(tx-DO["gx0"])*512-p//8+Wd//8]); assert d.shape==(H//8,Wd//8),d.shape
    lat=math.degrees(math.atan(math.sinh(math.pi*(1-2*(ty+0.5)/2**14)))); res=40075016.686*math.cos(math.radians(lat))/(2**14*512)
    gx=cv2.Sobel(d,cv2.CV_32F,1,0,ksize=3)/(8*res); gy=cv2.Sobel(d,cv2.CV_32F,0,1,ksize=3)/(8*res)
    az,el=math.radians(SUN_AZ),math.radians(SUN_EL); se,sn,su=math.sin(az)*math.cos(el),math.cos(az)*math.cos(el),math.sin(el)
    hs=np.clip((-gx*se+gy*sn+su)/np.sqrt(gx*gx+gy*gy+1),0,1); hb=blur(hs,5.0)
    rel=cv2.resize(np.clip((hs-hb)/(hb+0.25),-0.4,0.4),(Wd,H),interpolation=cv2.INTER_CUBIC); del d,gx,gy,hs,hb
    out=np.zeros((H-2*p,Wd-2*p,3),np.uint8)
    for c in range(3):
        Wu=np.clip(cv2.resize(W[...,c],(Wd,H),interpolation=cv2.INTER_CUBIC),0,1); Su=np.maximum(cv2.resize(S_lr[...,c],(Wd,H),interpolation=cv2.INTER_CUBIC),Wu)
        o_=Su-(Su-Wu)*R; o_=o_+0.5*blur(Wu-o_,8.0*k)
        o_=o_*(1+0.6*rel)
        out[...,c]=(np.clip(o_,0.015,1)[p:H-p,p:Wd-p]*255+0.5).astype(np.uint8); del Wu,Su,o_
    del R,rel; gc.collect()
    return out, A8[p:H-p,p:Wd-p].copy(), low, miss
tot={}
def put(kind,z,x,y,im,q):
    pth=f"site/{kind}/{z}_{x}_{y}.webp"; im.save(pth,"WEBP",quality=q,method=6); t=tot.setdefault((kind,z),[0,0]); t[0]+=1; t[1]+=os.path.getsize(pth)
def pyramid(kind,arr,tx,ty,q):
    # Files per z14 tile: the z14 tile itself; one 2048 px sheet holding its sixteen z16 tiles (a14_x_y);
    # and for each z15 quarter that has 0.5 m tiles, one 2048 px sheet of its z17 tiles (a15_x_y), blank where there are none.
    # The page cuts tiles out of the sheets, so a resort is a few dozen files instead of hundreds.
    im=Image.fromarray(arr)
    put(kind,14,tx,ty,im.resize((512,512),Image.LANCZOS),q)
    sheet=im.resize((2048,2048),Image.LANCZOS); pth=f"site/{kind}/a14_{tx}_{ty}.webp"; sheet.save(pth,"WEBP",quality=q,method=6); t=tot.setdefault((kind,"a14"),[0,0]); t[0]+=1; t[1]+=os.path.getsize(pth)
    for qy in range(2):
        for qx in range(2):
            have=[(i,j) for j in range(4) for i in range(4) if (tx*8+qx*4+i,ty*8+qy*4+j) in FINE]
            if not have: continue
            sub=arr[qy*2048:(qy+1)*2048,qx*2048:(qx+1)*2048].copy(); keep=np.zeros((4,4),bool)
            for i,j in have: keep[j,i]=True
            sub[~np.kron(keep,np.ones((512,512),bool))]=0
            pth=f"site/{kind}/a15_{tx*2+qx}_{ty*2+qy}.webp"; Image.fromarray(sub).save(pth,"WEBP",quality=q,method=6); t=tot.setdefault((kind,"a15"),[0,0]); t[0]+=1; t[1]+=os.path.getsize(pth)
def build(tx,ty):
    t0=time.time(); out,raw,low,miss=window(tx,ty); pyramid("img",out,tx,ty,80); pyramid("raw",raw,tx,ty,76)
    print(f"z14 {tx},{ty}: {time.time()-t0:.0f} s | aerial tiles at half detail {low}, missing {miss}"); sys.stdout.flush()
    return out,raw
if __name__=="__main__":
    mode=sys.argv[1]
    if mode=="pilot":
        for tx,ty in [(14466,6389),(14463,6394),(14464,6396),(14465,6390),(14464,6401),(14462,6402),(14465,6392)]:
            best,cen,zero=window(tx,ty,True); print(f"z14 {tx},{ty}: best dx {best[1]} dy {best[2]} px (corr {best[0]:.3f}; at zero shift {zero:.3f}) | weighted centre dx {cen[0]:.1f} dy {cen[1]:.1f} px = {cen[0]*0.479:.1f} m, {cen[1]*0.479:.1f} m"); sys.stdout.flush()
    elif mode=="one":
        tx,ty=int(sys.argv[2]),int(sys.argv[3]); out,raw=build(tx,ty)
        Image.fromarray(out).save(f"data/one_{tx}_{ty}_fused.jpg",quality=88); Image.fromarray(raw).save(f"data/one_{tx}_{ty}_raw.jpg",quality=88)
    else:
        part,nparts=int(sys.argv[2]),int(sys.argv[3])
        for tx,ty in Z14[part::nparts]: build(tx,ty)
    print({f"{a} {z}":(n,round(b/1e6,2)) for (a,z),(n,b) in sorted(tot.items(),key=str)})
