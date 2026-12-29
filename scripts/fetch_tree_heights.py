# Tree heights for the resort tiles, read by build_winter_look.py to tell snow from forest.
# Source: Meta and World Resources Institute, Canopy Height Map v2 (CC BY 4.0), 1.2 m, whole metres.
#   https://registry.opendata.aws/dataforgood-fb-forestsv2/
# Writes data/tree_heights/{x}_{y}.webp (one per z14 tile, 96 px of its neighbours all round, heights capped at 8 m, 31 grey levels per metre)
# and data/tree_heights/shift.json: how far the heights sit from our photo. They are off by up to 20 px (16 m), differently from place to place,
# so the move is fitted window by window against the photo's own forest edges and smoothed over about 1 km.
#
# Usage: fetch_tree_heights.py            (about a minute; needs rasterio besides what build_winter_look.py needs, and its trained classifier)
import os, json, numpy as np, cv2
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
from build_winter_look import HEIGHTS, HPAD, CAP, N, PAD, Z14, WORKERS, analyse, blur
U="/vsicurl/https://dataforgood-fb-data.s3.amazonaws.com/forests/v2/global/dinov3_global_chm_v2_ml3/chm/%s.tif"; F=32768; R=12      # one file per zoom-10 tile
qk=lambda x,y,z:"".join(str(((x>>i)&1)+2*((y>>i)&1)) for i in range(z-1,-1,-1))
def fetch(t):
    import rasterio; from rasterio.windows import Window
    X,Y,w=t[0]*N-HPAD,t[1]*N-HPAD,N+2*HPAD; o=np.zeros((w,w),np.uint8)
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",GDAL_HTTP_MAX_RETRY=4,GDAL_HTTP_RETRY_DELAY=1):
        for fy in range(Y//F,(Y+w-1)//F+1):
            for fx in range(X//F,(X+w-1)//F+1):
                x0,x1=max(X,fx*F),min(X+w,fx*F+F); y0,y1=max(Y,fy*F),min(Y+w,fy*F+F)
                with rasterio.open(U%qk(fx,fy,10)) as r: a=r.read(1,window=Window(x0-fx*F,y0-fy*F,x1-x0,y1-y0)); o[y0-Y:y1-Y,x0-X:x1-X]=a if r.nodata is None else np.where(a==r.nodata,0,a)
    cv2.imwrite(f"{HEIGHTS}/{t[0]}_{t[1]}.webp",np.minimum(o,CAP)*31,[cv2.IMWRITE_WEBP_QUALITY,101])      # above 100: lossless
def score(t):                                   # nine windows a tile: how well heights and photo agree for every move up to 24 px
    op=analyse(14,*t,trees=False)["op"][PAD:-PAD,PAD:-PAD]; q=HPAD-2*R; h=cv2.imread(f"{HEIGHTS}/{t[0]}_{t[1]}.webp",0)[q:-q,q:-q].astype(np.float32)/31
    g=lambda v:cv2.magnitude(cv2.Sobel(v,cv2.CV_32F,1,0),cv2.Sobel(v,cv2.CV_32F,0,1)); a,b=blur(1-op,2),blur((h>2.5).astype(np.float32),2); v=0
    for x,y,w in ((a,b,1.0),(g(a),g(b),2.0)):
        x,y=x[::2,::2],y[::2,::2]; v=v+np.nan_to_num(np.array([w*cv2.matchTemplate(y[j:j+512+2*R,i:i+512+2*R],x[j:j+512,i:i+512],cv2.TM_CCOEFF_NORMED) for j in (0,256,512) for i in (0,256,512)]))
    return [(t[0]*N+512*(i+1),t[1]*N+512*(j+1)) for j in range(3) for i in range(3)],v-v.mean((1,2),keepdims=True)
if __name__=="__main__":
    os.makedirs(HEIGHTS,exist_ok=True); T=sorted(Z14)
    with ThreadPoolExecutor(6) as ex: list(ex.map(fetch,T))
    with ProcessPoolExecutor(WORKERS) as ex: r=list(ex.map(score,T))
    C=np.array([c for a,_ in r for c in a],float); V=np.concatenate([v for _,v in r]); w=np.exp(-((C[:,None]-C[None])**2).sum(-1)/(2*1100.**2)); s=np.tensordot(w,V,1)/w.sum(1)[:,None,None]
    yy,xx=np.mgrid[-R:R+1,-R:R+1]*2.0; e=np.exp((s-s.max((1,2),keepdims=True))/.012); e/=e.sum((1,2),keepdims=True); D=np.stack([(e*xx).sum((1,2)),(e*yy).sum((1,2))],-1)
    json.dump([[int(a),int(b),round(float(c),1),round(float(d),1)] for (a,b),(c,d) in zip(C,D)],open(f"{HEIGHTS}/shift.json","w")); print(len(T),"tiles, moves up to %.0f px"%np.hypot(*D.T).max())
