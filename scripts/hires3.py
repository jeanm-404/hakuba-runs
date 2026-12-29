# 0.5 m winter imagery for one resort.
#  - colour and darkness: the real winter satellite image (10 m)
#  - where trees and edges are: GSI aerial photo (0.5 m, snow-free, autumn)
#  - fine relief on the snow: GSI laser-scan elevation (5 m), lit from where the sun stood in the winter image
#  - crown texture inside stands the photo shows only as shadow: generated, not observed
# Usage: hires3.py <name> <x0> <x1> <y0> <y1>  <fx0> <fx1> <fy0> <fy1>   (z14 block; z17 range that gets 0.5 m tiles)
import sys, io, os, time, math, gc, json, numpy as np, requests, cv2
from PIL import Image
from concurrent.futures import ThreadPoolExecutor
Image.MAX_IMAGE_PIXELS=None
name=sys.argv[1]; x0,x1,y0,y1,fx0,fx1,fy0,fy1=map(int,sys.argv[2:10])
SUN_AZ,SUN_EL=float(os.environ.get("SUN_AZ","163")),float(os.environ.get("SUN_EL","30.7"))
f=16; k=2.0; p=256                                  # winter grid -> z17/512 grid; tuning lengths were in 0.96 m px; margin
S=requests.Session()
def fetch(x,y):
    for a in range(4):
        try:
            r=S.get(f"https://cyberjapandata.gsi.go.jp/xyz/seamlessphoto/18/{x}/{y}.jpg",timeout=40)
            if r.status_code==404: return None
            r.raise_for_status(); return np.asarray(Image.open(io.BytesIO(r.content)).convert("RGB"))
        except Exception: time.sleep(1.5*(a+1))
    return None
X0,X1,Y0,Y1=x0*16-1,(x1+1)*16,y0*16-1,(y1+1)*16
cache=f"data/aerial18_{name}.npy"
if os.path.exists(cache): A8=np.load(cache)
else:
    A8=np.zeros(((Y1-Y0+1)*256,(X1-X0+1)*256,3),np.uint8); jobs=[(x,y) for y in range(Y0,Y1+1) for x in range(X0,X1+1)]; miss=0
    with ThreadPoolExecutor(8) as ex:
        for (x,y),t in zip(jobs,ex.map(lambda q:fetch(*q),jobs)):
            if t is None: miss+=1; continue
            A8[(y-Y0)*256:(y-Y0+1)*256,(x-X0)*256:(x-X0+1)*256]=t
    print("aerial",A8.shape,"missing tiles",miss); sys.stdout.flush(); np.save(cache,A8)
H,Wd=A8.shape[:2]
core=np.asarray(Image.open("data/core_mosaic.png")).astype(np.float32)/255
ox=(x0*8*512-p)//f-7228*512; oy=(y0*8*512-p)//f-3192*512; n=Wd//f; m=H//f
W=core[oy:oy+m,ox:ox+n].copy(); del core; assert W.shape[:2]==(m,n)
blur=lambda x,sg: cv2.GaussianBlur(x,(0,0),sg)
step=lambda lo,hi,x: np.clip((x-lo)/(hi-lo),0,1)
# --- photo -> saturation, value, luminance (in strips, to keep memory low)
sat=np.empty((H,Wd),np.float32); val=np.empty((H,Wd),np.float32); L=np.empty((H,Wd),np.float32)
for r0 in range(0,H,1024):
    a=A8[r0:r0+1024].astype(np.float32)/255; hsv=cv2.cvtColor(a,cv2.COLOR_RGB2HSV); sat[r0:r0+1024]=hsv[...,1]; val[r0:r0+1024]=hsv[...,2]; L[r0:r0+1024]=a.mean(-1)
del A8; gc.collect()
Lm=blur(L,2.0*k); std=np.sqrt(np.maximum(blur(L*L,2.0*k)-Lm*Lm,0)); del Lm
m0=np.maximum.reduce([step(0.42,0.62,sat), step(0.38,0.22,val), 0.8*step(0.035,0.08,std)]); del sat,val
m0=blur(m0,1.0*k)
Lb=blur(L,2.5*k); hp=(L-Lb)/(Lb+0.1); del L,Lb; gc.collect()
# crown texture where the photo has none (stands lying in shadow): band-limited noise at tree-crown size
rng=np.random.default_rng(20250119); N=rng.standard_normal((H,Wd),dtype=np.float32); N=blur(N,3.0)-blur(N,7.0); N/=N.std()   # blobs about 5 m across, the size of a crown
wt=step(0.02,0.05,std); del std
hp=wt*hp+(1-wt)*0.27*np.clip(N,-2,2); del N,wt; gc.collect()
mfine=m0*np.clip(1-1.2*hp,0.3,1.8); del hp; gc.collect()
# --- winter darkness at its own scale
S_lr=np.stack([cv2.GaussianBlur(cv2.dilate(W[...,c],np.ones((25,25),np.uint8)),(0,0),6.0) for c in range(3)],-1)
S_lr=np.maximum(S_lr,W); dark_lr=(S_lr-W).mean(-1)
best=None; st=int(4*k); small=cv2.resize(m0,(Wd//4,H//4),interpolation=cv2.INTER_AREA)
for dy in range(-4*st,4*st+1,st):
    for dx in range(-4*st,4*st+1,st):
        c=cv2.resize(np.roll(small,(dy//4,dx//4),(0,1)),(n,m),interpolation=cv2.INTER_AREA); v=np.corrcoef(c[8:-8,8:-8].ravel(),dark_lr[8:-8,8:-8].ravel())[0,1]
        if best is None or v>best[0]: best=(v,dx,dy)
v,dx,dy=best; print("photo shift: dx %.1f m, dy %.1f m, correlation %.3f"%(dx*7.66/f,dy*7.66/f,v)); sys.stdout.flush(); del small
m0=np.roll(m0,(dy,dx),(0,1)); mfine=np.roll(mfine,(dy,dx),(0,1))
R=np.clip((mfine+0.12)/(blur(m0,6.0*k)+0.12),0,3.0); del m0,mfine; gc.collect()
# --- fine relief from the laser-scan terrain, lit like the winter image
D=np.load(f"data/dem_hi_{name}.npy"); o=json.load(open(f"data/dem_hi_{name}.json"))
dx0=(x0*512-p//8)-o["gx0"]*512; dy0=(y0*512-p//8)-o["gy0"]*512; dn=Wd//8; dm=H//8
d=D[dy0:dy0+dm,dx0:dx0+dn]; assert d.shape==(dm,dn),(d.shape,dm,dn)
res=40075016.686*math.cos(math.radians(36.77))/(2**14*512)
gx=cv2.Sobel(d,cv2.CV_32F,1,0,ksize=3)/(8*res); gy=cv2.Sobel(d,cv2.CV_32F,0,1,ksize=3)/(8*res)
az,el=math.radians(SUN_AZ),math.radians(SUN_EL); se,sn,su=math.sin(az)*math.cos(el),math.cos(az)*math.cos(el),math.sin(el)
hs=np.clip((-gx*se+gy*sn+su)/np.sqrt(gx*gx+gy*gy+1),0,1); hb=blur(hs,5.0)
rel=cv2.resize(np.clip((hs-hb)/(hb+0.25),-0.4,0.4),(Wd,H),interpolation=cv2.INTER_CUBIC); del D,d,gx,gy,hs,hb
# --- compose, one channel at a time
out=np.zeros((H-2*p,Wd-2*p,3),np.uint8)
for c in range(3):
    Wu=np.clip(cv2.resize(W[...,c],(Wd,H),interpolation=cv2.INTER_CUBIC),0,1); Su=np.maximum(cv2.resize(S_lr[...,c],(Wd,H),interpolation=cv2.INTER_CUBIC),Wu)
    o_=Su-(Su-Wu)*R; o_=o_+0.5*blur(Wu-o_,8.0*k)             # stay faithful to the winter image at its own scale
    o_=o_*(1+0.6*rel)                                        # relief shows mostly on snow, where the tone is bright
    out[...,c]=(np.clip(o_,0.015,1)[p:H-p,p:Wd-p]*255+0.5).astype(np.uint8); del Wu,Su,o_
del R,rel; gc.collect()
im=Image.fromarray(out); tot={}; 
def put(z,tx,ty,t):
    pth=f"site/img/{z}_{tx}_{ty}.webp"; t.save(pth,"WEBP",quality=80,method=6); tot[z]=tot.get(z,[0,0]); tot[z][0]+=1; tot[z][1]+=os.path.getsize(pth)
for ty in range(fy0,fy1+1):
    for tx in range(fx0,fx1+1):
        px_,py_=(tx-x0*8)*512,(ty-y0*8)*512; put(17,tx,ty,im.crop((px_,py_,px_+512,py_+512)))
for z,q in ((16,2),(15,4),(14,8)):
    sm=im.resize((im.width//q,im.height//q),Image.LANCZOS)
    for ty in range(sm.height//512):
        for tx in range(sm.width//512): put(z,(x0*8)//q+tx,(y0*8)//q+ty,sm.crop((tx*512,ty*512,(tx+1)*512,(ty+1)*512)))
print({z:(a,round(b/1e6,2)) for z,(a,b) in tot.items()})
cy,cx=(fy0+5-y0*8)*512+656,(fx0+6-x0*8)*512-456
im.crop((cx-700,cy-450,cx+700,cy+450)).save(f"data/fused3_{name}_1to1.jpg",quality=90)
im.crop((cx-1400,cy-900,cx+1400,cy+900)).resize((1400,900),Image.LANCZOS).save(f"data/fused3_{name}_half.jpg",quality=90)
