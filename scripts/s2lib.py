import os, numpy as np, rasterio, requests
from rasterio.windows import from_bounds
from rasterio.warp import transform_bounds
CA=next((p for p in ("/root/.ccr/ca-bundle.crt","/etc/ssl/cert.pem","/etc/ssl/certs/ca-certificates.crt") if os.path.exists(p)),"")
ENV=dict(GDAL_CURL_CA_BUNDLE=CA,GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",GDAL_HTTP_MAX_RETRY="4",GDAL_HTTP_RETRY_DELAY="2",VSI_CACHE="TRUE",GDAL_HTTP_MULTIPLEX="NO")
def item(i):
    r=requests.get(f"https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/{i}",timeout=60); r.raise_for_status(); return r.json()
def tone(refl):
    x=np.clip(refl,0,None)
    y=(1.0-np.exp(-x*2.2))/(1.0-np.exp(-2.2*1.4))
    return np.clip(y,0,1)
def read_rgb(it, bbox, out_shape=None, res=None):
    """Read red/green/blue for lon/lat bbox -> reflectance float array (H,W,3), plus (crs, utm bounds)."""
    bands=[]
    with rasterio.Env(**ENV):
        for b in ("red","green","blue"):
            with rasterio.open(it["assets"][b]["href"]) as ds:
                ub=transform_bounds("EPSG:4326",ds.crs,*bbox)
                # snap to 10 m grid
                ub=(np.floor(ub[0]/10)*10,np.floor(ub[1]/10)*10,np.ceil(ub[2]/10)*10,np.ceil(ub[3]/10)*10)
                w=from_bounds(*ub,transform=ds.transform)
                kw={} if out_shape is None else {"out_shape":out_shape}
                bands.append(ds.read(1,window=w,boundless=True,**kw).astype(np.float32)); crs=ds.crs
    dn=np.stack(bands,-1)
    off = 0.0 if np.percentile(dn[dn>0],1)<600 else 1000.0   # auto-detect whether the BOA offset is baked in
    return (dn-off)/10000.0, crs, ub, off
