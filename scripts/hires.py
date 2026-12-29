# Sharpen the winter satellite image over one resort by borrowing fine structure from GSI's sub-metre aerial photos.
# The winter image (10 m) keeps deciding colour and brightness; the aerial photo (snow-free, another date) only says
# where edges and texture are. Usage: hires.py <name> <x0> <x1> <y0> <y1>   (z14 tile range)
import sys, io, os, time, math, numpy as np, requests, cv2
from PIL import Image
from concurrent.futures import ThreadPoolExecutor
name,x0,x1,y0,y1=sys.argv[1],*map(int,sys.argv[2:6])
S=requests.Session()
def fetch(z,x,y):
    for a in range(4):
        try:
            r=S.get(f"https://cyberjapandata.gsi.go.jp/xyz/seamlessphoto/{z}/{x}/{y}.jpg",timeout=40)
            if r.status_code==404: return None
            r.raise_for_status(); return np.asarray(Image.open(io.BytesIO(r.content)).convert("RGB"))
        except Exception: time.sleep(1.5*(a+1))
    return None
cache=f"data/aerial_{name}.npy"
if os.path.exists(cache): A=np.load(cache)
else:
    f=8; X0,X1,Y0,Y1=x0*f,(x1+1)*f-1,y0*f,(y1+1)*f-1               # z17 tiles, 256 px each = the z16/512 grid
    A=np.zeros(((Y1-Y0+1)*256,(X1-X0+1)*256,3),np.uint8); jobs=[(x,y) for y in range(Y0,Y1+1) for x in range(X0,X1+1)]; miss=0
    with ThreadPoolExecutor(6) as ex:
        for (x,y),t in zip(jobs,ex.map(lambda p:fetch(17,*p),jobs)):
            if t is None: miss+=1; continue
            A[(y-Y0)*256:(y-Y0+1)*256,(x-X0)*256:(x-X0+1)*256]=t
    print("aerial",A.shape,"missing tiles",miss); np.save(cache,A)
A=A.astype(np.float32)/255
core=np.asarray(Image.open("data/core_mosaic.png")).astype(np.float32)/255          # winter image on the z13/512 grid
ox=(x0-7228*2)*256; oy=(y0-3192*2)*256; n=(x1-x0+1)*256; m=(y1-y0+1)*256
W=core[oy:oy+m,ox:ox+n]; assert W.shape[:2]==(m,n), W.shape
H,Wd=A.shape[:2]; assert (H,Wd)==(m*8,n*8)
# --- where are trees? (autumn photo: canopy is saturated orange/green or in shadow and rough; open ground is pale, smooth grass)
hsv=cv2.cvtColor(A,cv2.COLOR_RGB2HSV); sat=hsv[...,1]; val=hsv[...,2]; L=A.mean(-1)
blur=lambda x,sg: cv2.GaussianBlur(x,(0,0),sg)
std=np.sqrt(np.maximum(blur(L*L,2.0)-blur(L,2.0)**2,0))
step=lambda lo,hi,x: np.clip((x-lo)/(hi-lo),0,1)
m0=np.maximum.reduce([step(0.42,0.62,sat), step(0.38,0.22,val), 0.8*step(0.035,0.08,std)])
m0=blur(m0,1.0)
hp=(L-blur(L,2.5))/(blur(L,2.5)+0.1)
mfine=m0*np.clip(1-1.2*hp,0.3,1.8)                      # crown-scale texture: what is dark in the photo stays dark
# --- how much darker than open snow is the winter image here? (at its own 7.7 m scale)
k=25; S_lr=np.stack([cv2.GaussianBlur(cv2.dilate(W[...,c],np.ones((k,k),np.uint8)),(0,0),6.0) for c in range(3)],-1)
S_lr=np.maximum(S_lr,W)
dark_lr=(S_lr-W).mean(-1)
# --- register the two sources: slide the canopy map until it best explains winter darkness
def lr(x): return cv2.resize(x,(n,m),interpolation=cv2.INTER_AREA)
best=None
for dy in range(-16,17,4):
    for dx in range(-16,17,4):
        c=lr(np.roll(m0,(dy,dx),(0,1))); v=np.corrcoef(c[8:-8,8:-8].ravel(),dark_lr[8:-8,8:-8].ravel())[0,1]
        if best is None or v>best[0]: best=(v,dx,dy)
v,dx,dy=best; print("shift of aerial photo (px of 0.96 m): dx",dx,"dy",dy,"correlation %.3f"%v)
A=np.roll(A,(dy,dx),(0,1)); m0=np.roll(m0,(dy,dx),(0,1)); mfine=np.roll(mfine,(dy,dx),(0,1))
# --- put the winter image's darkness where the trees actually are
up=lambda x: cv2.resize(x,(Wd,H),interpolation=cv2.INTER_CUBIC)
Wup=np.clip(up(W),0,1); Sup=np.maximum(up(S_lr),Wup)
R=np.clip((mfine+0.12)/(blur(m0,6.0)+0.12),0,3.0)[...,None]
out=Sup-(Sup-Wup)*R
out=out+0.5*np.stack([blur((Wup-out)[...,c],8.0) for c in range(3)],-1)   # stay faithful to the winter image at its own scale
out=np.clip(out,0.015,1)
np.save(f"data/fused_{name}.npy",(out*255+0.5).astype(np.uint8))
im=Image.fromarray((out*255+0.5).astype(np.uint8)); os.makedirs("site/img",exist_ok=True); tot=0; cnt=0
for z,f in ((16,1),(15,2),(14,4)):
    src=512*f
    for ty in range(H//src):
        for tx in range(Wd//src):
            t=im.crop((tx*src,ty*src,(tx+1)*src,(ty+1)*src))
            if f>1: t=t.resize((512,512),Image.LANCZOS)
            p=f"site/img/{z}_{x0*4//f+tx}_{y0*4//f+ty}.webp"; t.save(p,"WEBP",quality=80,method=6); tot+=os.path.getsize(p); cnt+=1
print("tiles",cnt,round(tot/1e6,2),"MB")
# before/after crops for a look
cy,cx=H//2+300,Wd//2-200; s=700
bef=Image.fromarray((np.clip(Wup[cy-s:cy+s,cx-s:cx+s],0,1)*255).astype(np.uint8)); aft=im.crop((cx-s,cy-s,cx+s,cy+s)); aer=Image.fromarray((A[cy-s:cy+s,cx-s:cx+s]*255).astype(np.uint8))
sheet=Image.new("RGB",(3*2*s,2*s)); sheet.paste(bef,(0,0)); sheet.paste(aft,(2*s,0)); sheet.paste(aer,(4*s,0)); sheet=sheet.resize((sheet.width//2,sheet.height//2),Image.LANCZOS); sheet.save(f"data/fused_{name}_compare.jpg",quality=88)
im.resize((Wd//4,H//4),Image.LANCZOS).save(f"data/fused_{name}_overview.jpg",quality=85)
