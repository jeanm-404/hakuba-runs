# Fetch GSI elevation PNG tiles and mosaic to float32 arrays (Web Mercator pixel grids).
import sys, io, math, time, numpy as np, requests
from PIL import Image
from concurrent.futures import ThreadPoolExecutor
S=requests.Session()
def fetch(z,x,y):
    for attempt in range(4):
        try:
            r=S.get(f"https://cyberjapandata.gsi.go.jp/xyz/dem_png/{z}/{x}/{y}.png",timeout=40)
            if r.status_code==404: return None
            r.raise_for_status()
            a=np.asarray(Image.open(io.BytesIO(r.content)).convert("RGB"),dtype=np.int64)
            v=a[...,0]*65536+a[...,1]*256+a[...,2]
            h=np.where(v<2**23, v*0.01, (v-2**24)*0.01).astype(np.float32)
            h[v==2**23]=np.nan
            return h
        except Exception as e:
            time.sleep(1.5*(attempt+1)); err=e
    print("FAILED",z,x,y,repr(err)[:100]); return None
def mosaic(z,x0,x1,y0,y1,out):
    W=(x1-x0+1)*256; H=(y1-y0+1)*256
    M=np.full((H,W),np.nan,dtype=np.float32)
    jobs=[(x,y) for y in range(y0,y1+1) for x in range(x0,x1+1)]
    with ThreadPoolExecutor(6) as ex:
        for (x,y),h in zip(jobs, ex.map(lambda p: fetch(z,*p), jobs)):
            if h is not None: M[(y-y0)*256:(y-y0+1)*256,(x-x0)*256:(x-x0+1)*256]=h
    print(out, M.shape, "nan%%=%.2f"%(100*np.isnan(M).mean()), "min/max", np.nanmin(M), np.nanmax(M)); sys.stdout.flush()
    np.save(out,M)
if __name__=="__main__":
    # core: z12 tiles x 3614..3617, y 1596..1600  -> z14 tiles
    mosaic(14, 3614*4, 3617*4+3, 1596*4, 1600*4+3, "data/dem_core_z14.npy")
    # context: z10 tiles x 903..904, y 399..400 -> z12 tiles
    mosaic(12, 903*4, 904*4+3, 399*4, 400*4+3, "data/dem_ctx_z12.npy")
