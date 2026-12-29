import numpy as np, os, shutil
from PIL import Image
core=np.load("data/dem_core_z14.npy"); ctx=np.load("data/dem_ctx_z12.npy")
H,W=core.shape
core15=core.reshape(H//2,2,W//2,2).mean((1,3)); core30=core.reshape(H//4,4,W//4,4).mean((1,3))
ctx30=ctx.copy(); ox=(3614-903*4)*256; oy=(1596-399*4)*256
ctx30[oy:oy+core30.shape[0], ox:ox+core30.shape[1]]=core30
north=np.nan_to_num(np.load('data/dem_ctxN_z12.npy'),nan=0.0)
ctx30=np.vstack([north,ctx30])
ctx61=ctx30.reshape(1536,2,1024,2).mean((1,3))
out="site/dem"; shutil.rmtree(out,ignore_errors=True); os.makedirs(out)
for f in ("site/dem_core.png","site/dem_ctx.png"):
    if os.path.exists(f): os.remove(f)
def terr(a):
    v=np.round(np.nan_to_num(a,nan=0.0)*2)/2+32768.0            # 0.5 m steps
    rgb=np.zeros(a.shape+(3,),np.uint8); iv=np.floor(v).astype(np.int64)
    rgb[...,0]=iv>>8; rgb[...,1]=iv&255; rgb[...,2]=np.round((v-iv)*256).astype(np.uint8)
    return rgb
def cut(a,z,x0,y0):
    tot=0; n=0
    for ty in range(a.shape[0]//512):
        for tx in range(a.shape[1]//512):
            t=terr(a[ty*512:(ty+1)*512,tx*512:(tx+1)*512]); p=f"{out}/{z}_{x0+tx}_{y0+ty}.webp"
            Image.fromarray(t).save(p,"WEBP",lossless=True,quality=100,method=6,exact=True); tot+=os.path.getsize(p); n+=1
            back=np.asarray(Image.open(p).convert("RGB")); assert (back==t).all(), "lossless round-trip failed"
    print("z",z,n,"tiles",round(tot/1e6,2),"MB")
cut(core15,12,3614,1596); cut(ctx30,11,903*2,398*2); cut(ctx61,10,903,398)
# low zooms so the far field and the zoomed-out view keep their relief (sea level where nothing is mapped)
for z in (9,8,7):
    f=2**(10-z); tx0=903//f; ty0=398//f
    small=ctx61.reshape(1536//f,f,1024//f,f).mean((1,3))
    canvas=np.zeros((1024,1024),np.float32)
    oy=(398-ty0*f)*(512//f); ox=(903-tx0*f)*(512//f)
    canvas[oy:oy+small.shape[0],ox:ox+small.shape[1]]=small
    cut(canvas,z,tx0,ty0)
