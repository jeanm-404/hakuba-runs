# Add one row of context to the north (z10 y=398) for elevation and imagery, so the far edge sits in haze.
import sys, os, io, math, time, numpy as np, requests, rasterio
sys.path.insert(0,"/home/claude/hakuba/scripts")
from s2lib import *
from PIL import Image
from concurrent.futures import ThreadPoolExecutor
from rasterio.warp import reproject, Resampling
from rasterio.transform import from_origin
R=6378137.0; WORLD=2*math.pi*R
# ---- imagery: two granules of the same pass, composited on the z11-512 grid
def tile_merc(z,x,y): n=2**z; return (-WORLD/2+x/n*WORLD, WORLD/2-y/n*WORLD)
def ll(mx,my): return (math.degrees(mx/R), math.degrees(2*math.atan(math.exp(my/R))-math.pi/2))
l,t=tile_merc(10,903,398); r,b=tile_merc(10,905,401)
w,s=ll(l,b); e,n=ll(r,t); res=WORLD/(2**11*512); DW=int(round((r-l)/res)); DH=int(round((t-b)/res))
acc=np.zeros((DH,DW,3),np.float32); have=np.zeros((DH,DW),bool)
for sid in ["S2A_53SQA_20250119_0_L2A","S2A_53SQB_20250119_0_L2A"]:
    it=item(sid)
    bb=(w-0.01,s-0.01,e+0.01,n+0.01)
    with rasterio.Env(**ENV), rasterio.open(it["assets"]["red"]["href"]) as ds:
        ub0=transform_bounds("EPSG:4326",ds.crs,*bb); shp=(int((ub0[3]-ub0[1])/20),int((ub0[2]-ub0[0])/20))
    refl,crs,ub,off=read_rgb(it,bb,out_shape=shp)
    H,W=refl.shape[:2]
    with rasterio.Env(**ENV), rasterio.open(it["assets"]["scl"]["href"]) as ds:   # scene classification: 0 = no data
        scl=ds.read(1,window=from_bounds(*ub,transform=ds.transform),out_shape=(H,W),boundless=True)
    valid=(scl>0).astype(np.float32)
    src_tr=from_origin(ub[0],ub[3],(ub[2]-ub[0])/W,(ub[3]-ub[1])/H); dst_tr=from_origin(l,t,res,res)
    d=np.zeros((3,DH,DW),np.float32); m=np.zeros((DH,DW),np.float32)
    for k in range(3): reproject(refl[...,k],d[k],src_transform=src_tr,src_crs=crs,dst_transform=dst_tr,dst_crs="EPSG:3857",resampling=Resampling.average)
    reproject(valid,m,src_transform=src_tr,src_crs=crs,dst_transform=dst_tr,dst_crs="EPSG:3857",resampling=Resampling.average)
    ok=(m>0.999)&~have; acc[ok]=np.transpose(d,(1,2,0))[ok]; have|=ok
    print(sid,"src",refl.shape,"offset",off,"filled %.1f%%"%(100*have.mean())); sys.stdout.flush()
rgb=tone(acc); lum=rgb.mean(-1,keepdims=True); rgb=np.clip(lum+(rgb-lum)*1.25,0,1)
rgb[~have]=np.array([0xe6,0xec,0xf5])/255.0       # nothing imaged: haze colour
im=Image.fromarray((rgb*255+0.5).astype(np.uint8)); im.save("data/ctx3_mosaic.png")
for f in os.listdir("site/img"):
    if f.startswith(("10_","11_")): os.remove("site/img/"+f)
def cut(im,zoom):
    f=2**(11-zoom); src=512*f; tot=0; n=0
    for ty in range(im.height//src):
        for tx in range(im.width//src):
            tl=im.crop((tx*src,ty*src,(tx+1)*src,(ty+1)*src))
            if f>1: tl=tl.resize((512,512),Image.LANCZOS)
            p=f"site/img/{zoom}_{(903*2)//f+tx}_{(398*2)//f+ty}.webp"; tl.save(p,"WEBP",quality=82,method=6); tot+=os.path.getsize(p); n+=1
    print(" img z",zoom,n,"tiles",round(tot/1e6,2),"MB")
cut(im,11); cut(im,10)
im.resize((im.width//3,im.height//3),Image.LANCZOS).save("data/ctx3_preview.jpg",quality=85)
print("DONE")
