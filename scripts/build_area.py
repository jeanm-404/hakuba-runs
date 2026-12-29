# The mountain side of the valley at 1.9 m: everything from the valley floor up to the main ridge, Kashimayari to Shirouma,
# and round to the north of Cortina. One 2048 px sheet per zoom-13 tile (about 3.9 km), winter and snow-free.
#  winter: colour from the winter satellite image (10 m), rock and tree positions from the GSI aerial photo, relief from the laser scan,
#          the same recipe as build_img_all.py but at 1.9 m and with no generated texture; resort tiles keep their finer version
#  snow-free: the GSI aerial photo, its summer flights colour-matched to the autumn one, fading out over 300 m outside the area
# Usage: build_area.py sets     which zoom-13 tiles belong to the area, written to data/sets.json
#        build_area.py fetch    aerial photo tiles (zoom 16) into data/a16
#        build_area.py match    find where the photo's flights join and match their colours to the autumn one (data/match.npz)
#        build_area.py img [n]  build the sheets with n processes; needs data/core_mosaic.png and data/dem_all.npy
import sys, io, os, time, math, json, glob, numpy as np
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
AREA=[(137.745,36.622),(137.7475,36.64),(137.7505,36.658),(137.7515,36.672),(137.7525,36.687),(137.7555,36.7),(137.7535,36.716),(137.7525,36.731),(137.7555,36.745),(137.7555,36.7585),   # the ridge
      (137.7527,36.775),(137.7633,36.7818),(137.7757,36.788),(137.8104,36.7877),(137.8292,36.7951),(137.846,36.8074),(137.8618,36.8217),(137.876,36.8285),(137.8948,36.8294),(137.9042,36.8224),  # north side
      (137.9109,36.806),(137.9114,36.7853),(137.9029,36.7585),(137.8916,36.7239),(137.8775,36.7053),(137.8671,36.6959),(137.8526,36.6704),(137.8414,36.6452),(137.8311,36.6335),(137.807,36.6267),(137.7678,36.6222)]  # valley floor, south side
S=json.load(open("data/sets.json")); Z14={tuple(t) for t in S["z14"]}; Z13=sorted(tuple(t) for t in S.get("z13",[]))
def px(lng,lat,n):                                   # Mercator position in units of 1/n of the world
    s=math.sin(math.radians(lat)); return (lng+180)/360*n,(0.5-math.log((1+s)/(1-s))/(4*math.pi))*n
def sets():
    from shapely.geometry import Polygon, box
    P=Polygon([px(a,b,8192) for a,b in AREA]).buffer(0.08); x0,y0,x1,y1=map(int,P.bounds)       # 0.08 of a tile is about 300 m
    R={(x,y) for x in range(x0,x1+1) for y in range(y0,y1+1) if P.intersects(box(x,y,x+1,y+1))}|{(x>>1,y>>1) for x,y in Z14}
    S["z13"]=sorted(R); json.dump(S,open("data/sets.json","w")); print("z13 tiles:",len(R))
def aerial(ses,x,y):
    import requests
    p=f"data/a16/{x}_{y}.jpg"
    if os.path.exists(p): return 0
    for a in range(5):
        try:
            r=ses.get(f"https://cyberjapandata.gsi.go.jp/xyz/seamlessphoto/16/{x}/{y}.jpg",timeout=40)
            if r.status_code==404: b=b""
            else: r.raise_for_status(); b=r.content
            open(p+".tmp","wb").write(b); os.replace(p+".tmp",p); return 1
        except requests.RequestException: time.sleep(1.5*(a+1))
    raise RuntimeError(f"aerial fetch failed {x}/{y}")
def fetch():
    import requests
    os.makedirs("data/a16",exist_ok=True); ses=requests.Session(); t=time.time()
    todo=sorted({(x*8+i,y*8+j) for x,y in Z13 for i in range(-1,9) for j in range(-1,9)})
    with ThreadPoolExecutor(8) as ex: n=sum(ex.map(lambda q:aerial(ses,*q),todo))
    print(f"aerial tiles {len(todo)}, fetched {n}, {time.time()-t:.0f} s")
if __name__=="__main__" and sys.argv[1] in ("sets","fetch"): {"sets":sets,"fetch":fetch}[sys.argv[1]](); sys.exit()
import cv2
from PIL import Image
Image.MAX_IMAGE_PIXELS=None; cv2.setNumThreads(2)
SUN_AZ,SUN_EL=160.3,30.7; DX,DY=-8/4,12/4            # winter image against the aerial photo, in 1.9 m pixels (build_img_all.py's shift)
K,p=0.5,128; SZ=2048+2*p
blur=lambda a,s: cv2.GaussianBlur(a,(0,0),s)
step=lambda lo,hi,a: np.clip((a-lo)/(hi-lo),0,1)
# --- the photo is stitched from several flights: autumn in the valley, hazy teal and dark green summer ones on the high ground, joined in hard steps
X0,Y0=7230,3193; NX,NY=5,9; G=1024                  # the grid the joins are found on: 3.8 m, z13 tiles X0.. and Y0..
def photo16(x,y):
    p_=f"data/a16/{x}_{y}.jpg"; b=open(p_,"rb").read() if os.path.exists(p_) else b""; return np.asarray(Image.open(io.BytesIO(b)).convert("RGB")) if b else None
# Corners of the joins, on a grid of 256 steps per z13 tile from X0,Y0: read off the photo, then snapped to the join by match().
STAIR=[(860,0),(860,156),(796,156),(796,403),(667,403),(667,551),(537,551),(537,603),(341,603),(341,700),(408,700),(408,848),(279,848),(279,995),(408,995),(408,1044),(476,1044),(476,1142),(347,1142),(347,1191),(412,1191),(412,1436),(480,1436),(480,1683),(350,1683),(350,1829),(417,1829),(417,2073),(288,2073),(288,2304)]   # summer flights to the west
DARK=[(0,240),(150,256),(150,440),(160,480),(195,505),(225,530),(255,515),(330,515),(370,492),(400,480),(425,488),(437,465),(470,440),(480,422),(518,412),(540,385),(548,340),(575,295),(600,270),(600,-40),(0,-40)]      # the dark one north of Shirouma
LUSH=[(600,-40),(600,338),(690,330),(730,322),(730,255),(796,255),(900,255),(900,-40)]                                                                                    # the bright green one north of Tsugaike
def match():
    t0=time.time(); M=np.zeros((NY*G,NX*G,3),np.uint8); have=np.zeros((NY*G,NX*G),bool); jobs=[(i,j) for j in range(NY*8) for i in range(NX*8)]
    with ThreadPoolExecutor(8) as ex:
        for (i,j),a in zip(jobs,ex.map(lambda q:photo16(X0*8+q[0],Y0*8+q[1]),jobs)):
            if a is not None: M[j*128:j*128+128,i*128:i*128+128]=cv2.resize(a,(128,128),interpolation=cv2.INTER_AREA); have[j*128:j*128+128,i*128:i*128+128]=True
    a=cv2.GaussianBlur(M,(0,0),1.5).astype(np.float32)+4; g=np.clip(np.log(a[...,1]/np.sqrt(a[...,0]*a[...,2])),-.3,.5)
    P=[[x*4,y*4] for x,y in STAIR]; moved=[]
    for n in range(1,len(P)-2):                          # snap every straight piece to where the colour jumps
        (xa,ya),(xb,yb)=P[n],P[n+1]; v=xa==xb; lo,hi=sorted((ya,yb) if v else (xa,xb)); at=xa if v else ya; lo+=12; hi-=12
        prof=(g[lo:hi,at-40:at+41].mean(0) if v else g[at-40:at+41,lo:hi].mean(1)); e=[abs(prof[k-8:k].mean()-prof[k:k+8].mean()) for k in range(8,73)]; d=int(np.argmax(e))+8-40; moved.append(d)
        for q in (P[n],P[n+1]): q[0 if v else 1]=at+d
    L=np.zeros((NY*G,NX*G),np.uint8); cv2.fillPoly(L,[np.int32([[0,0]]+P+[[0,NY*G]])],1); summer=L.copy()
    for poly,k in ((DARK,2),(LUSH,3)):                   # their other edges are irregular: let a graph cut find them within 150 m of the traced line
        t=np.zeros_like(L); cv2.fillPoly(t,[np.int32([[x*4,y*4] for x,y in poly])],1); box=(slice(0,2300),slice(400,3500)); c=t[box]; e=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(79,79))
        m=np.where(c>0,3,2).astype(np.uint8); m[cv2.erode(c,e,borderValue=1)>0]=1; m[cv2.dilate(c,e)==0]=0; m[~have[box]]=0
        cv2.grabCut(cv2.GaussianBlur(M[box],(0,0),2)[...,::-1].copy(),m,None,np.zeros((1,65)),np.zeros((1,65)),4,cv2.GC_INIT_WITH_MASK); r=cv2.medianBlur(((m==1)|(m==3)).astype(np.uint8),21); L[box][(r>0)&(summer[box]>0)]=k
    area=np.zeros_like(L); cv2.fillPoly(area,[np.int32([[(v-o)*G for v,o in zip(px(p_[0],p_[1],8192),(X0,Y0))] for p_ in AREA])],1); area=cv2.dilate(area,np.ones((160,160),np.uint8))>0
    near=lambda k,r:cv2.dilate((L==k).astype(np.uint8),cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*r+1,)*2))>0
    Q=[0,1,5,15,30,50,70,85,95,99,100]; lut=np.tile(np.arange(256,dtype=np.float32),(4,3,1)); N=M.copy()
    for k,ref,r in ((1,0,330),(2,1,200),(3,1,200)):      # match k to what lies across the join, within r cells of it
        src=(L==k)&near(ref,r)&have&area; dst=(L==ref)&near(k,r)&have&area
        for c in range(3):
            u=np.percentile(M[...,c][src],Q); v=np.percentile(N[...,c][dst],Q); u[0]=v[0]=0; u[-1]=v[-1]=255; u=np.maximum.accumulate(u+np.arange(len(u))*1e-3); lut[k,c]=np.interp(np.arange(256),u,np.maximum.accumulate(v))
            N[...,c][L==k]=lut[k,c].astype(np.uint8)[M[...,c][L==k]]
    lut=np.stack([[np.convolve(np.pad(l,8,mode="edge"),np.ones(17)/17,"valid") if k else l for l in lut[k]] for k in range(4)]).astype(np.float32)
    np.savez_compressed("data/match.npz",L=L,lut=lut); print(f"{time.time()-t0:.0f} s | join lines moved by {moved} cells of 3.8 m | share of area: "+", ".join(f"{n} {100*((L==k)&area).sum()/area.sum():.0f}%" for k,n in enumerate(("autumn","teal","dark","green"))))
    pre=np.concatenate([M,recolour(M,0,0,1)],1)[::4,::4]; Image.fromarray(pre).save("data/match_preview.jpg",quality=88)
_m={}
def recolour(A,x,y,f):                               # A is f times finer than the 3.8 m grid; x,y = its top left on the grid at A's own scale
    if not _m: z=np.load("data/match.npz"); _m.update(L=z["L"],lut=z["lut"])
    H,W=A.shape[:2]; L=_m["L"]; ys=np.clip((np.arange(H)+y)//f,0,L.shape[0]-1); xs=np.clip((np.arange(W)+x)//f,0,L.shape[1]-1); l=L[np.ix_(ys,xs)]
    if not l.any(): return A
    out=np.zeros(A.shape,np.float32)
    for k in np.unique(l):
        w=blur((l==k).astype(np.float32),2.5*f)[...,None]; out+=w*np.stack([_m["lut"][k,c][A[...,c]] for c in range(3)],-1)      # the join itself is softened over about 40 m
    return np.clip(out+.5,0,255).astype(np.uint8)
_c={}
def shared():
    if _c: return _c
    W=np.asarray(Image.open("data/core_mosaic.png").convert("RGB")).astype(np.float32)/255          # 7.6 m, origin z13 tile 7228,3192
    B=np.stack([blur(cv2.dilate(W[...,c],np.ones((25,25),np.uint8)),6.0) for c in range(3)],-1)     # how bright the snow is around each spot
    _c.update(W=W,B=np.maximum(B,W),D=np.load("data/dem_all.npy",mmap_mode="r"),O=json.load(open("data/dem_all.json")))
    m=np.zeros((16*256,16*256),np.uint8); q=lambda a,b:[round((v-o)*256) for v,o in zip(px(a,b,8192),(7224,3190))]   # 15 m grid from z13 tile 7224,3190
    cv2.fillPoly(m,[np.array([q(*t) for t in AREA],np.int32)],1)
    for x,y in Z14: m[int((y/2-3190)*256):int((y/2-3190+.5)*256),int((x/2-7224)*256):int((x/2-7224+.5)*256)]=1
    d=cv2.distanceTransform(1-m,cv2.DIST_L2,5)*15.3; t=np.clip(1-d/300,0,1); _c["A"]=(t*t*(3-2*t)).astype(np.float32)
    return _c
def grab(a,x,y,f,shift=(0,0)):                       # window of a coarser image on this tile's 1.9 m grid; x,y = its top left there
    M=np.float32([[1/f,0,(x+.5)/f-.5+shift[0]/f],[0,1/f,(y+.5)/f-.5+shift[1]/f]])
    return cv2.warpAffine(a,M,(SZ,SZ),flags=cv2.INTER_CUBIC|cv2.WARP_INVERSE_MAP,borderMode=cv2.BORDER_REPLICATE)
def tile(q):
    tx,ty=q; c=shared(); t0=time.time(); A=np.zeros((SZ,SZ,3),np.uint8); gone=np.zeros((SZ,SZ),bool)
    for j in range(-1,9):
        for i in range(-1,9):
            b=open(f"data/a16/{tx*8+i}_{ty*8+j}.jpg","rb").read(); y0,x0=j*256+p,i*256+p; ys,xs=slice(max(0,y0),min(SZ,y0+256)),slice(max(0,x0),min(SZ,x0+256))
            if not b: gone[ys,xs]=True; continue
            A[ys,xs]=np.asarray(Image.open(io.BytesIO(b)).convert("RGB"))[ys.start-y0:ys.stop-y0,xs.start-x0:xs.stop-x0]
    A=recolour(A,(tx-X0)*2048-p,(ty-Y0)*2048-p,2); a=A.astype(np.float32)/255; hsv=cv2.cvtColor(a,cv2.COLOR_RGB2HSV); L=a.mean(-1)
    std=np.sqrt(np.maximum(blur(L*L,2*K)-blur(L,2*K)**2,0))
    m0=np.maximum.reduce([step(.42,.62,hsv[...,1]),step(.38,.22,hsv[...,2]),.8*step(.035,.08,std)]); m0[gone]=0; m0=blur(m0,K)
    Lb=blur(L,2.5*K); hp=step(.02,.05,std)*(L-Lb)/(Lb+.1)
    R=np.clip((m0*np.clip(1-1.2*hp,.3,1.8)+.12)/(blur(m0,6*K)+.12),0,3); R[gone]=1
    ox,oy=(tx-7228)*2048-p,(ty-3192)*2048-p; W=np.clip(grab(c["W"],ox,oy,4,(DX,DY)),0,1); B=np.maximum(grab(c["B"],ox,oy,4,(DX,DY)),W)
    R+=(1-R)*step(.03,.12,blur(W[...,2]-W[...,0],2))       # blue means a slope in shadow, not trees: leave the photo's texture out of it
    o=B-(B-W)*R[...,None]; o+=.5*blur(W-o,8*K)
    gx0,gy0=c["O"]["gx0"],c["O"]["gy0"]; dx,dy=(tx*2-gx0)*512-p//2,(ty*2-gy0)*512-p//2
    H,Wd=c["D"].shape; d=np.asarray(c["D"][np.ix_(np.clip(np.arange(dy,dy+SZ//2),0,H-1),np.clip(np.arange(dx,dx+SZ//2),0,Wd-1))])
    lat=math.degrees(math.atan(math.sinh(math.pi*(1-2*(ty+.5)/8192)))); res=40075016.686*math.cos(math.radians(lat))/(2**14*512)
    gx=cv2.Sobel(d,cv2.CV_32F,1,0,ksize=3)/(8*res); gy=cv2.Sobel(d,cv2.CV_32F,0,1,ksize=3)/(8*res)
    az,el=math.radians(SUN_AZ),math.radians(SUN_EL); hs=np.clip((-gx*math.sin(az)*math.cos(el)+gy*math.cos(az)*math.cos(el)+math.sin(el))/np.sqrt(gx*gx+gy*gy+1),0,1); hb=blur(hs,5.0)
    o*=1+.6*cv2.resize(np.clip((hs-hb)/(hb+.25),-.4,.4),(SZ,SZ),interpolation=cv2.INTER_CUBIC)[...,None]
    out=np.clip(o[p:-p,p:-p],.015,1)*255
    for i in (0,1):                                  # the resorts' own 0.5 m version, scaled down, blended in over 90 m
        for j in (0,1):
            z=(tx*2+i,ty*2+j)
            if z not in Z14: continue
            s=np.asarray(Image.open(f"site/img/a14_{z[0]}_{z[1]}.webp").convert("RGB").resize((1024,1024),Image.LANCZOS)).astype(np.float32); w=np.ones((1024,1024),np.float32); r=np.clip((np.arange(1024)+.5)/48,0,1)
            if (z[0]-1,z[1]) not in Z14: w*=r[None]
            if (z[0]+1,z[1]) not in Z14: w*=r[::-1][None]
            if (z[0],z[1]-1) not in Z14: w*=r[:,None]
            if (z[0],z[1]+1) not in Z14: w*=r[::-1][:,None]
            sl=(slice(j*1024,j*1024+1024),slice(i*1024,i*1024+1024)); out[sl]=out[sl]*(1-w[...,None])+s*w[...,None]
    Image.fromarray((out+.5).astype(np.uint8)).save(f"site/img/a13_{tx}_{ty}.webp","WEBP",quality=80,method=6)
    al=cv2.resize(c["A"][(ty-3190)*256:(ty-3189)*256,(tx-7224)*256:(tx-7223)*256],(2048,2048),interpolation=cv2.INTER_LINEAR); raw=A[p:-p,p:-p]
    if al.min()>.999: im=Image.fromarray(raw)
    else: im=Image.fromarray(np.dstack([raw,(np.clip(al,0,1)*255+.5).astype(np.uint8)]),"RGBA")
    im.save(f"site/raw/a13_{tx}_{ty}.webp","WEBP",quality=76,method=6,alpha_quality=70)
    pm=np.dstack([raw.astype(np.float32)*al[...,None],al*255]); return q,cv2.resize(pm,(256,256),interpolation=cv2.INTER_AREA),int(gone[p:-p,p:-p].sum()),time.time()-t0
def resort_sheet(f):                             # the resorts' finer snow-free sheets get the same colours, always from the untouched copy
    k,x,y=os.path.basename(f)[1:-5].split("_"); s=1<<(int(k)-13); src="data/raw_src/"+os.path.basename(f); size=G//s; gx,gy=int(x)*size-X0*G,int(y)*size-Y0*G
    if not os.path.exists(src): os.makedirs("data/raw_src",exist_ok=True); import shutil; shutil.copy2(f,src)
    A=np.asarray(Image.open(src).convert("RGB")); B=recolour(A,gx*(2048//size),gy*(2048//size),2048//size)
    if B is A: return 0
    B=np.where(A.max(-1,keepdims=True)<4,0,B).astype(np.uint8); Image.fromarray(B).save(f,"WEBP",quality=78,method=6); return 1
def img(n):
    t=time.time(); far={}
    with ProcessPoolExecutor(n) as ex:
        for (x,y),small,gone,s in ex.map(tile,Z13):
            print(f"z13 {x},{y}: {s:.0f} s"+(f" | {gone} px without aerial photo" if gone else ""),flush=True)
            sh=far.setdefault((x>>3,y>>3),np.zeros((2048,2048,4),np.float32)); sh[(y&7)*256:(y&7)*256+256,(x&7)*256:(x&7)*256+256]=small
    for (x,y),sh in far.items():                     # one sheet per zoom-10 tile for the snow-free view from far away (zooms 10 to 12)
        a=sh[...,3:]; rgb=np.where(a>0,sh[...,:3]/np.maximum(a/255,1e-3),0); Image.fromarray((np.clip(np.dstack([rgb,a]),0,255)+.5).astype(np.uint8),"RGBA").save(f"site/raw/a10_{x}_{y}.webp","WEBP",quality=80,method=6,alpha_quality=80)
    with ProcessPoolExecutor(n) as ex: k=sum(ex.map(resort_sheet,sorted(glob.glob("site/raw/a14_*.webp")+glob.glob("site/raw/a15_*.webp")))); print("resort sheets recoloured:",k)
    for f in glob.glob("site/img/14_*.webp"): os.remove(f)      # zoom 14 is now cut from the zoom-13 sheets
    z=lambda g:round(sum(os.path.getsize(f) for f in glob.glob(g))/1e6,1); print(f"{time.time()-t:.0f} s | winter {z('site/img/a13_*')} MB, snow-free {z('site/raw/a13_*')} MB, far {z('site/raw/a10_*')} MB | site files",sum(len(f) for _,_,f in os.walk("site")))
if __name__=="__main__" and sys.argv[1]=="match": match(); sys.exit()
if __name__=="__main__": img(int(sys.argv[2]) if len(sys.argv)>2 else 4)
