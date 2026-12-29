# Winter Sentinel-2 scene -> Web Mercator tile pyramid (WebP) for the core valley block and a wider context block.
import sys, os, math, numpy as np
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from s2lib import *
from rasterio.warp import reproject, Resampling
from rasterio.transform import from_origin
from PIL import Image, ImageFilter
SCENE="S2A_53SQA_20250119_0_L2A"
R=6378137.0; WORLD=2*math.pi*R
def tile_merc(z,x,y):  # (left, top) in EPSG:3857
    n=2**z; return (-WORLD/2 + x/n*WORLD, WORLD/2 - y/n*WORLD)
def merc_to_lonlat(mx,my):
    return (math.degrees(mx/R), math.degrees(2*math.atan(math.exp(my/R))-math.pi/2))
def block_bbox(z,x0,x1,y0,y1):
    l,t=tile_merc(z,x0,y0); r,b=tile_merc(z,x1+1,y1+1)
    w,s=merc_to_lonlat(l,b); e,n=merc_to_lonlat(r,t); return (l,t,r,b),(w,s,e,n)
it=item(SCENE)
out="site/img"; os.makedirs(out,exist_ok=True)
def build(name, z, x0,x1,y0,y1, pxz, decim=None, levels=()):
    """mosaic for tile block at zoom z, rendered on the 512px grid of zoom pxz"""
    (l,t,r,b),(w,s,e,n)=block_bbox(z,x0,x1,y0,y1)
    pad=0.01
    refl,crs,ub,off=read_rgb(it,(w-pad,s-pad,e+pad,n+pad)) if decim is None else read_rgb(it,(w-pad,s-pad,e+pad,n+pad),out_shape=decim)
    H,W=refl.shape[:2]; print(name,"src",refl.shape,"offset",off); sys.stdout.flush()
    src_tr=from_origin(ub[0],ub[3],(ub[2]-ub[0])/W,(ub[3]-ub[1])/H)
    res=WORLD/(2**pxz*512); DW=int(round((r-l)/res)); DH=int(round((t-b)/res))
    dst=np.zeros((3,DH,DW),dtype=np.float32)
    for k in range(3):
        reproject(refl[...,k],dst[k],src_transform=src_tr,src_crs=crs,dst_transform=from_origin(l,t,res,res),dst_crs="EPSG:3857",resampling=Resampling.cubic)
    rgb=tone(np.transpose(dst,(1,2,0)))
    # gentle saturation lift so blue snow shadows and forest read clearly
    lum=rgb.mean(-1,keepdims=True); rgb=np.clip(lum+(rgb-lum)*1.25,0,1)
    im=Image.fromarray((rgb*255+0.5).astype(np.uint8))
    im.save(f"data/{name}_mosaic.png")
    print(name,"mosaic",im.size); sys.stdout.flush()
    return im
def cut(im, z, x0, y0, pxz_tiles, zoom):
    """im is on the 512 grid of zoom pxz_tiles starting at tile (x0,y0) of that zoom; write tiles for `zoom` <= pxz_tiles"""
    f=2**(pxz_tiles-zoom); src=512*f; n=0; tot=0
    for ty in range(im.height//src):
        for tx in range(im.width//src):
            t=im.crop((tx*src,ty*src,(tx+1)*src,(ty+1)*src))
            if f>1: t=t.resize((512,512),Image.LANCZOS)
            p=f"{out}/{zoom}_{x0//f+tx}_{y0//f+ty}.webp"; t.save(p,"WEBP",quality=82,method=6); n+=1; tot+=os.path.getsize(p)
    print("  z",zoom,n,"tiles",round(tot/1e6,2),"MB"); sys.stdout.flush()
def main():
    core=build("core",12,3614,3617,1596,1600,13)
    core=core.filter(ImageFilter.UnsharpMask(radius=1.2,percent=45,threshold=2))
    cut(core,13,3614*2,1596*2,13,13); cut(core,13,3614*2,1596*2,13,12)
    ctx=build("ctx",10,903,904,399,400,11,decim=None)
    cut(ctx,11,903*2,399*2,11,11); cut(ctx,11,903*2,399*2,11,10)
    core.resize((core.width//5,core.height//5),Image.LANCZOS).save("data/core_preview.jpg",quality=88)
    ctx.resize((ctx.width//2,ctx.height//2),Image.LANCZOS).save("data/ctx_preview.jpg",quality=88)
    print("ALL DONE")
if __name__=="__main__": main()
