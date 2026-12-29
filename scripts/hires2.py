# Sharpen the winter satellite image over one resort with GSI's aerial photos (snow-free, another date).
# The 10 m winter image keeps deciding colour and how dark each spot is; the photo only says where trees and edges are.
# Usage: hires2.py <name> <zoom> <x0> <x1> <y0> <y1>   tile range at <zoom> (16 -> 0.96 m, 17 -> 0.48 m); writes 512 px tiles
import sys, io, os, time, math, gc, numpy as np, requests, cv2
from PIL import Image
from concurrent.futures import ThreadPoolExecutor
name,Z,x0,x1,y0,y1=sys.argv[1],*map(int,sys.argv[2:7])
f=2**(Z-13)                    # winter grid (z13/512, 7.7 m) -> output grid
k=f/8.0                        # lengths below were tuned in 0.96 m pixels
PAD=1                          # one source tile (256 px) of margin so filters see past the block's edge
S=requests.Session()
def fetch(z,x,y):
    for a in range(4):
        try:
            r=S.get(f"https://cyberjapandata.gsi.go.jp/xyz/seamlessphoto/{z}/{x}/{y}.jpg",timeout=40)
            if r.status_code==404: return None
            r.raise_for_status(); return np.asarray(Image.open(io.BytesIO(r.content)).convert("RGB"))
        except Exception: time.sleep(1.5*(a+1))
    return None
X0,X1,Y0,Y1=x0*2-PAD,(x1+1)*2-1+PAD,y0*2-PAD,(y1+1)*2-1+PAD      # source tiles at Z+1, 256 px = the Z/512 grid
cache=f"data/aerial_{name}_{Z}.npy"
if os.path.exists(cache): A8=np.load(cache)
else:
    A8=np.zeros(((Y1-Y0+1)*256,(X1-X0+1)*256,3),np.uint8); jobs=[(x,y) for y in range(Y0,Y1+1) for x in range(X0,X1+1)]; miss=0
    with ThreadPoolExecutor(6) as ex:
        for (x,y),t in zip(jobs,ex.map(lambda p:fetch(Z+1,*p),jobs)):
            if t is None: miss+=1; continue
            A8[(y-Y0)*256:(y-Y0+1)*256,(x-X0)*256:(x-X0+1)*256]=t
    print("aerial",A8.shape,"missing tiles",miss); np.save(cache,A8)
H,Wd=A8.shape[:2]; p=PAD*256                      # padding in output px
assert p%f==0
core=np.asarray(Image.open("data/core_mosaic.png")).astype(np.float32)/255          # winter image, z13/512 grid
ox=(x0*512-p)//f-7228*512; oy=(y0*512-p)//f-3192*512; n=Wd//f; m=H//f
W=core[oy:oy+m,ox:ox+n].copy(); del core; assert W.shape[:2]==(m,n),(W.shape,m,n)
blur=lambda x,sg: cv2.GaussianBlur(x,(0,0),sg)
step=lambda lo,hi,x: np.clip((x-lo)/(hi-lo),0,1)
# --- where are trees? canopy is saturated orange/green, or in shadow, and rough; open ground is pale, smooth grass
A=A8.astype(np.float32)/255; del A8
hsv=cv2.cvtColor(A,cv2.COLOR_RGB2HSV); sat=hsv[...,1].copy(); val=hsv[...,2].copy(); del hsv
L=A.mean(-1); del A; gc.collect()
std=np.sqrt(np.maximum(blur(L*L,2.0*k)-blur(L,2.0*k)**2,0))
m0=np.maximum.reduce([step(0.42,0.62,sat), step(0.38,0.22,val), 0.8*step(0.035,0.08,std)]); del sat,val,std
m0=blur(m0,1.0*k)
Lb=blur(L,2.5*k); hp=(L-Lb)/(Lb+0.1); del L,Lb
mfine=m0*np.clip(1-1.2*hp,0.3,1.8); del hp; gc.collect()      # crown-scale texture: dark in the photo stays dark
# --- how much darker than open snow is the winter image here? (at its own scale)
S_lr=np.stack([cv2.GaussianBlur(cv2.dilate(W[...,c],np.ones((25,25),np.uint8)),(0,0),6.0) for c in range(3)],-1)
S_lr=np.maximum(S_lr,W); dark_lr=(S_lr-W).mean(-1)
# --- register: slide the canopy map until it best explains winter darkness
best=None; st=int(4*k)
for dy in range(-4*st,4*st+1,st):
    for dx in range(-4*st,4*st+1,st):
        c=cv2.resize(np.roll(m0,(dy,dx),(0,1)),(n,m),interpolation=cv2.INTER_AREA); v=np.corrcoef(c[8:-8,8:-8].ravel(),dark_lr[8:-8,8:-8].ravel())[0,1]
        if best is None or v>best[0]: best=(v,dx,dy)
v,dx,dy=best; print("photo shift: dx %.1f m, dy %.1f m, correlation %.3f"%(dx*7.66/f,dy*7.66/f,v))
m0=np.roll(m0,(dy,dx),(0,1)); mfine=np.roll(mfine,(dy,dx),(0,1))
R=np.clip((mfine+0.12)/(blur(m0,6.0*k)+0.12),0,3.0); del m0,mfine; gc.collect()
# --- put the winter image's darkness where the trees are, channel by channel to keep memory low
out=np.zeros((H-2*p,Wd-2*p,3),np.uint8)
for c in range(3):
    Wu=np.clip(cv2.resize(W[...,c],(Wd,H),interpolation=cv2.INTER_CUBIC),0,1); Su=np.maximum(cv2.resize(S_lr[...,c],(Wd,H),interpolation=cv2.INTER_CUBIC),Wu)
    o=Su-(Su-Wu)*R; o=o+0.5*blur(Wu-o,8.0*k)                 # stay faithful to the winter image at its own scale
    out[...,c]=(np.clip(o,0.015,1)[p:H-p,p:Wd-p]*255+0.5).astype(np.uint8); del Wu,Su,o
np.save(f"data/fused_{name}_{Z}.npy",out)
im=Image.fromarray(out); tot=0; cnt=0
for ty in range(out.shape[0]//512):
    for tx in range(out.shape[1]//512):
        pth=f"site/img/{Z}_{x0+tx}_{y0+ty}.webp"; im.crop((tx*512,ty*512,(tx+1)*512,(ty+1)*512)).save(pth,"WEBP",quality=80,method=6); tot+=os.path.getsize(pth); cnt+=1
print("tiles",cnt,round(tot/1e6,2),"MB")
cy,cx=out.shape[0]//2+400,out.shape[1]//2-200
im.crop((cx-700,cy-450,cx+700,cy+450)).save(f"data/fused_{name}_{Z}_1to1.jpg",quality=90)
