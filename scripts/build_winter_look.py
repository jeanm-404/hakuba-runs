# The Snow view ("Powder day"): the sharp snow-free aerial photo, recoloured as a winter morning after snowfall.
#  edges, tree crowns and cast shadows: the GSI aerial photo's own (site/raw), 1.9 m on the mountain side, 1 m and 0.5 m at the resorts
#  where snow lies and how dark each forest is: the real winter satellite image (10 m, Sentinel-2)
#  soft rise and fall of the snow: the laser-scan terrain (site/dem), lit from the winter image's sun
#  a small classifier trained from these same images tells open snow from trees; at the resorts Meta's 1.2 m tree heights have a say too
# The valley beyond is the satellite image, recoloured with a curve fitted to the mountain side so the two meet.
#
# Usage: build_winter_look.py            rewrite site/img from data/winter_src and site/raw (about 3 minutes)
#        build_winter_look.py refresh    first take new satellite tiles from site/img (only right after a full rebuild, see HANDOFF.md)
# Needs numpy, opencv, scikit-learn, joblib.
import os, sys, json, glob, shutil, time
os.environ.setdefault("OMP_NUM_THREADS","2")
import numpy as np, cv2, joblib
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); SITE=ROOT+"/site"; SRC=ROOT+"/data/winter_src"; JOINS=ROOT+"/data/match.npz"; MODELS=ROOT+"/data/winter_models.pkl"; HEIGHTS=ROOT+"/data/tree_heights"
S=json.load(open(ROOT+"/data/sets.json")); Z13={tuple(t) for t in S["z13"]}; Z14={tuple(t) for t in S["z14"]}; FINE={tuple(t) for t in S["fine"]}
SATS=("10_","11_","12_","a11_"); PAD=64; N=2048; WORKERS=max(1,min(6,(os.cpu_count() or 4)//2)); cv2.setNumThreads(2)
hx=lambda s:np.float32([int(s[i:i+2],16)/255 for i in (1,3,5)])
SNOW,SHADE,GAP,CROWN,TOP=map(hx,("#fbfcfe","#98abc9","#2a3543","#7a8794","#c5ced8"))       # sunlit snow, snow in shadow; between trees, crowns, lit crown tops
FROST,EVERGREEN,GRAIN,TINT=.80,.22,.30,.03                                                  # snow on the crowns; extra darkness of evergreens; surface texture; what is left of the photo's colour
K=np.float32([.3,.55,.15])
HPAD,CAP=96,8                                                                              # the height tiles: px of neighbours round each, metres they are capped at
TOUCH=[(14464,6394,1085,905,130)]                                                          # z14 tile, px, radius: a wedge the height model cut dead straight, softened

# ---- small tools
def rd(p):
    if not os.path.exists(p): return None
    a=cv2.imread(p,cv2.IMREAD_COLOR); return None if a is None else cv2.cvtColor(a,cv2.COLOR_BGR2RGB)
def blur(a,s):
    if s<20: return cv2.GaussianBlur(a,(0,0),s)
    return cv2.resize(cv2.GaussianBlur(cv2.resize(a,None,fx=.125,fy=.125,interpolation=cv2.INTER_AREA),(0,0),s/8),(a.shape[1],a.shape[0]),interpolation=cv2.INTER_LINEAR)
box=lambda a,r:cv2.blur(a,(2*r+1,2*r+1),borderType=cv2.BORDER_REFLECT_101)
def ss(lo,hi,x): t=np.clip((x-lo)/(hi-lo),0,1); return t*t*(3-2*t)
mix=lambda a,b,t:a+(b-a)*t[...,None]
logit=lambda p:np.log(np.clip(p,.01,.99)/(1-np.clip(p,.01,.99))); sig=lambda x:1/(1+np.exp(-x))
def guided(g,p,r,eps):                        # the values of p with the edges of g
    mg,mp=box(g,r),box(p,r); a=(box(g*p,r)-mg*mp)/(box(g*g,r)-mg*mg+eps); b=mp-a*mg; return box(a,r)*g+box(b,r)
u8=lambda v:(np.clip(v,0,1)*255+.5).astype(np.uint8)
def save(name,im,q): cv2.imwrite(f"{SITE}/img/{name}.webp",im[...,::-1],[cv2.IMWRITE_WEBP_QUALITY,q])

# ---- the sources on one grid: a z13 tile at 1.9 m or a z14 tile at 1 m, with PAD px of its neighbours. k = pixels per metre, about
K_={13:.5,14:1.0}; SETS={13:Z13,14:Z14}
@lru_cache(12)
def sheet(z,x,y):
    a=cv2.imread(f"{SITE}/raw/a{z}_{x}_{y}.webp",cv2.IMREAD_UNCHANGED) if (x,y) in SETS[z] else None
    return None if a is None else a[...,[2,1,0,3]] if a.shape[2]==4 else np.dstack([a[...,::-1],np.full(a.shape[:2],255,np.uint8)])
@lru_cache(6)
def a11(x,y): return rd(f"{SRC}/a11_{x}_{y}.webp")
def photo(z,tx,ty):                           # colour, and how much of it is really there (the z13 sheets fade out at the edge of the area)
    out=cv2.copyMakeBorder(sheet(z,tx,ty),PAD,PAD,PAD,PAD,cv2.BORDER_REFLECT_101).copy()
    f=lambda d:(slice(0,PAD),slice(N-PAD,N)) if d<0 else (slice(PAD+N,2*PAD+N),slice(0,PAD)) if d>0 else (slice(PAD,PAD+N),slice(0,N))
    for dy in (-1,0,1):
        for dx in (-1,0,1):
            nb=sheet(z,tx+dx,ty+dy) if dx or dy else None
            if nb is not None: (oy,sy),(ox,sx)=f(dy),f(dx); out[oy,ox]=nb[sy,sx]
    return out[...,:3],out[...,3].astype(np.float32)/255
def satellite(z,tx,ty):                       # moved by (-3.8 m, +5.7 m) to sit on the photo, as in build_img_all.py
    w=2048>>(z-11); m=N//w; q=PAD//m+2; n=w+2*q; X0,Y0=tx*w-q,ty*w-q; out=np.zeros((n,n,3),np.uint8)
    for sy in range(Y0//2048,(Y0+n-1)//2048+1):
        for sx in range(X0//2048,(X0+n-1)//2048+1):
            sh=a11(sx,sy)
            if sh is None: continue
            x0,x1=max(X0,sx*2048),min(X0+n,sx*2048+2048); y0,y1=max(Y0,sy*2048),min(Y0+n,sy*2048+2048)
            out[y0-Y0:y1-Y0,x0-X0:x1-X0]=sh[y0-sy*2048:y1-sy*2048,x0-sx*2048:x1-sx*2048]
    out=cv2.warpAffine(out.astype(np.float32)/255,np.float32([[1,0,-.5],[0,1,.75]]),(n,n),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,borderMode=cv2.BORDER_REPLICATE)
    big=cv2.resize(out,(n*m,n*m),interpolation=cv2.INTER_CUBIC); o=q*m-PAD; return np.clip(big[o:o+N+2*PAD,o:o+N+2*PAD],0,1)
def relief(z,tx,ty):                          # terrain lit from azimuth 160.3, elevation 30.7, as lighter or darker than its surroundings
    n=512; q=PAD//4+8; res=3.83*(2 if z==13 else 1); big=np.zeros((3*n,3*n),np.float32); ok=np.zeros((3*n,3*n),np.float32)
    for j in range(3):
        for i in range(3):
            t=rd(f"{SITE}/dem/{z}_{tx+i-1}_{ty+j-1}.webp"); sl=(slice(j*n,(j+1)*n),slice(i*n,(i+1)*n))
            if t is not None: t=t.astype(np.float32); big[sl]=t[...,0]*256+t[...,1]+t[...,2]/256-32768; ok[sl]=1
    w=slice(n-q,2*n+q); d,o=big[w,w],ok[w,w]
    if not o.all(): d=d*o+cv2.copyMakeBorder(big[n:2*n,n:2*n],q,q,q,q,cv2.BORDER_REPLICATE)*(1-o)
    gx=cv2.Sobel(d,cv2.CV_32F,1,0,ksize=3)/(8*res); gy=cv2.Sobel(d,cv2.CV_32F,0,1,ksize=3)/(8*res); az,el=np.radians(160.3),np.radians(30.7)
    hs=np.clip((-gx*np.sin(az)*np.cos(el)+gy*np.cos(az)*np.cos(el)+np.sin(el))/np.sqrt(gx*gx+gy*gy+1),0,1); hb=cv2.GaussianBlur(hs,(0,0),27/res)
    r=cv2.resize(np.clip((hs-hb)/(hb+.25),-.45,.35),None,fx=4,fy=4,interpolation=cv2.INTER_CUBIC); k=q*4-PAD; return r[k:k+N+2*PAD,k:k+N+2*PAD]
@lru_cache(1)
def joins(): return np.load(JOINS)["L"]
def flights(z,tx,ty):                         # which survey flight each pixel comes from (build_area.py match: 3.8 m cells from z13 tile 7230,3193)
    L=joins(); c=N//(1024>>(z-13)); at=lambda t,o,n:np.clip((np.arange(-PAD,N+PAD)+(t-(o<<(z-13)))*N)//c,0,n-1)
    return L[np.ix_(at(ty,3193,L.shape[0]),at(tx,7230,L.shape[1]))]

@lru_cache(1)
def shifts(): return np.float32(json.load(open(HEIGHTS+"/shift.json"))).T
def heights(tx,ty):                           # tree height in metres (0 to CAP) on the photo's grid, from fetch_tree_heights.py
    h=cv2.imread(f"{HEIGHTS}/{tx}_{ty}.webp",cv2.IMREAD_GRAYSCALE).astype(np.float32)/31; H=N+2*PAD; r=np.abs((np.arange(N+2*HPAD)-HPAD+N//2)%N-N//2+.5)
    b=1-ss(5,18,np.minimum(r[None],r[:,None])); h=h*(1-b)+blur(h,7)*b    # the height model worked in squares that end where our tiles end: heal the steps between them
    for x,y,cx,cy,rad in TOUCH:
        if (x,y)==(tx,ty): yy,xx=np.ogrid[:h.shape[0],:h.shape[1]]; b=(1-ss(.6,1,np.hypot(xx-HPAD-cx,yy-HPAD-cy)/rad)).astype(np.float32); h=h*(1-b)+blur(h,24)*b
    X,Y,U,V=shifts(); g=np.linspace(-PAD,N+PAD,18); gx,gy=np.meshgrid(tx*N+g,ty*N+g); w=np.exp(-((gx[...,None]-X)**2+(gy[...,None]-Y)**2)/(2*450.**2)); w/=w.sum(-1,keepdims=True)
    d=[cv2.resize((w*v).sum(-1).astype(np.float32),(H,H),interpolation=cv2.INTER_LINEAR) for v in (U,V)]; yy,xx=np.mgrid[:H,:H].astype(np.float32); o=HPAD-PAD
    return cv2.remap(h,xx+o+d[0],yy+o+d[1],cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)

# ---- learning what the photo shows
def feats(ph,k):                              # colour, colour nearby, roughness at three sizes
    a=ph.astype(np.float32)/255; L=a@K; f=[a[...,0],a[...,1],a[...,2]]+[blur(a[...,c],s*k) for s in (3,9) for c in range(3)]
    for s in (1.5,4,9): m=blur(L,s*k); f.append(np.sqrt(np.maximum(blur(L*L,s*k)-m*m,0))/(m+.06))
    return np.stack(f+[L-blur(L,2*k),blur(L,25*k)],-1)
def sample(t,n=9000):                         # labels: clearly white or clearly wooded in the satellite image, away from any edge
    ph,al=photo(*t); W=satellite(*t); k=K_[t[0]]; F=feats(ph,k).reshape(-1,14); r=np.random.default_rng(t[1]*7+t[2]); lum=W.mean(-1); blue=W[...,2]-W[...,0]
    e=int(8*k)|1; er=lambda m:cv2.erode(m.astype(np.uint8),np.ones((e,e),np.uint8))>0; inn=np.zeros(lum.shape,bool); inn[PAD:-PAD,PAD:-PAD]=True; inn&=al>.99; X,y=[],[]
    for m,lab in ((er(lum>.86),1),(er((lum<.70)&(blue<.03)),0)): i=np.flatnonzero(m&inn); i=r.choice(i,min(n//2,len(i)),False) if len(i) else i; X.append(F[i]); y.append(np.full(len(i),lab))
    return np.vstack(X),np.concatenate(y)
def train():
    from sklearn.ensemble import HistGradientBoostingClassifier as H
    out={}
    for z in (13,14):
        with ProcessPoolExecutor(WORKERS) as ex: R=list(ex.map(sample,[(z,*t) for t in sorted(SETS[z])]))
        X,y=(np.concatenate([r[i] for r in R]) for i in range(2)); g=np.concatenate([np.full(len(r[1]),i) for i,r in enumerate(R)]); te=g%5==0
        h=lambda:H(max_iter=120,max_leaf_nodes=24,learning_rate=.12,l2_regularization=1.0,random_state=0)
        print(f"snow or trees at {2/(1<<(z-13)):.0f} m, on tiles left out of training: {h().fit(X[~te],y[~te]).score(X[te],y[te]):.3f} right"); out[z]=h().fit(X,y)
    joblib.dump(out,MODELS)
@lru_cache(1)
def models(): return joblib.load(MODELS)
def level(a,fl,k):                            # brightness, with the joins between flights healed; they were shot at different hours, so a shadow
    Ln=np.clip((a@K-.05)/.60,0,1.3); ids=np.unique(fl)      # that stops dead at a join fades out over some 30 m
    if len(ids)<2: return Ln
    e=np.ones((3,3),np.uint8); edge=(cv2.dilate(fl,e)!=cv2.erode(fl,e)).astype(np.uint8); r=int(4*k)*2+1; band=(cv2.dilate(edge,np.ones((r,r),np.uint8))>0).astype(np.float32)
    w=1-band+1e-3; b=blur(band,1.5*k); Ln=Ln*(1-b)+blur(Ln*w,5*k)/blur(w,5*k)*b; near=0; avg=0; own=np.zeros_like(Ln)
    for i in ids: m=(fl==i).astype(np.float32); c=blur(Ln*(m+1e-3),14*k)/blur(m+1e-3,14*k); v=blur(m,22*k); avg=avg+c*v; near=np.maximum(near,v); own+=c*m
    return np.clip(Ln+np.clip(2*(1-near),0,1)*(avg-own),0,1.3)
def analyse(z,tx,ty,trees=True):              # per pixel: open snow (op), brightness (Ln), and the sources they came from
    k=K_[z]; ph,al=photo(z,tx,ty); W=satellite(z,tx,ty); a=ph.astype(np.float32)/255; fl=flights(z,tx,ty); Ln=level(a,fl,k); H=a.shape[0]
    q=2 if z==14 else 1; F=feats(ph,k)[::q,::q]; p=models()[z].predict_proba(F.reshape(-1,14))[:,1].reshape(F.shape[:2]).astype(np.float32); del F
    if q>1: p=cv2.warpAffine(p,np.float32([[1/q,0,0],[0,1/q,0]]),(H,H),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,borderMode=cv2.BORDER_REPLICATE)
    lum=W.mean(-1); blue=np.maximum(W[...,2]-W[...,0],0); s=ss(.58,.90,lum+1.6*blue)
    dark=1-ss(.10,.32,blur(Ln,3*k))                                      # the photo says little in deep shade, so lean on the satellite there
    trees=trees and z==14 and os.path.exists(f"{HEIGHTS}/{tx}_{ty}.webp"); g=np.sqrt(np.clip(Ln,0,1))
    if trees:                                                            # three votes. Something tall counts for more than nothing tall: a shadow can hide trees from the height model
        h=heights(tx,ty); raw=sig(.8*(1-.7*dark)*logit(p)+.8*logit(s)+2.94*(.65*(1-ss(.8,2.5,h))-.9*ss(2,5,h))).astype(np.float32); o=ss(.30,.70,np.clip(guided(g,raw,3,.004),0,1))
    else: raw=sig((1.25-.85*dark)*logit(p)+(.60+.30*dark)*logit(s)); o=ss(.30,.70,np.clip(guided(g,raw,max(3,int(5*k)),.002),0,1))
    n,lab,st,_=cv2.connectedComponentsWithStats((o>.5).astype(np.uint8),connectivity=4); sm=st[:,4]<(200 if trees else 800*k*k); sm[0]=False; e=(2 if trees else int(3*k))*2+1
    o=o*(1-.85*np.clip(blur(cv2.dilate(sm[lab].astype(np.float32),np.ones((e,e),np.float32)),1.5*k),0,1))      # no confetti of tiny clearings
    o=o*(1-dark)+blur(raw,5*k)*.68*dark                                  # shade fades in and out instead of drawing a hard edge
    return dict(op=o.astype(np.float32),W=W,a=a,Ln=Ln,rel=relief(z,tx,ty),fl=fl,ph=ph,al=al)
def closer(A,sl,ph):                          # the same fields for a quarter of a resort tile at 0.5 m, edges re-cut on the finer photo
    H=ph.shape[0]; R=lambda v,i=cv2.INTER_LINEAR:cv2.resize(v[sl],(H,H),interpolation=i); a=ph.astype(np.float32)/255; Ln=level(a,R(A["fl"],cv2.INTER_NEAREST),2.0)
    return dict(op=np.clip(guided(np.sqrt(np.clip(Ln,0,1)),R(A["op"]),5,.004),0,1),W=R(A["W"]),a=a,Ln=Ln,rel=R(A["rel"]))

# ---- the look
def render(A,k):
    Ln,W,a,rel=A["Ln"],A["W"],A["a"],A["rel"]; lum=W.mean(-1); blue=np.maximum(W[...,2]-W[...,0],0)
    lit=ss(.12,.46,blur(Ln,.7*k)); soft=ss(.42,.97,lum+.30*blue)         # cast shadows from the photo, broad shading from the winter image
    fine=np.clip((Ln-blur(Ln,4*k))*GRAIN,-.16,.06); mid=np.clip((blur(Ln,3*k)-blur(Ln,22*k))*.16,-.07,.05)
    t=np.clip(lit*(1-.50*(1-soft))*(1+1.15*np.minimum(rel+.02,0)),0,1)+.10*(1-lit)*np.clip(rel,-.4,.4)
    snow=mix(SHADE,SNOW,np.clip(t,-.15,1))*(1+fine+mid)[...,None]
    m=blur(Ln,9*k); cr=np.clip(.5+.55*(Ln-m)/(m+.10),0,1.15); ev=1-ss(.22,.55,lum+.5*blue)     # crown tops against gaps; evergreen or bare
    big=.55*ss(.08,.52,blur(Ln,7*k))+.45*ss(.15,.70,lum+blue)            # forest brightness, anchored to the winter image so all flights agree
    t=np.clip(cr*.80+big*.42-.18,0,1); tree=np.where((t<.5)[...,None],mix(GAP,CROWN,t*2),mix(CROWN,TOP,t*2-1))
    tree=(tree+(a-(a@K)[...,None])*TINT)*(1-EVERGREEN*ev)[...,None]
    tree=mix(tree,mix(SHADE,SNOW,.25+.75*big),np.clip(FROST*ss(.40,.90,cr)*(1-.45*ev)*(.30+.70*big),0,1))
    return np.clip(mix(tree,snow,A["op"]),0,1)
def basis(W): l=W.mean(-1,keepdims=True); b=np.maximum(W[...,2:3]-W[...,0:1],0); return np.concatenate([np.ones_like(l),W,l*l,l**3,b,b*l,b*b],-1)
def resort(t):                                # a resort tile: the 1 m sheet, the 0.5 m sheets along its runs, and a small copy for the 1.9 m sheet
    tx,ty=t; A=analyse(14,tx,ty); c=slice(PAD,-PAD); o=u8(render(A,1.0)[c,c]); save(f"a14_{tx}_{ty}",o,76); q=40
    for qy in (0,1):
        for qx in (0,1):
            X,Y=tx*2+qx,ty*2+qy; have=[(i,j) for j in range(4) for i in range(4) if (X*4+i,Y*4+j) in FINE]
            if not have: continue
            y0,x0=PAD+qy*1024-q//2,PAD+qx*1024-q//2; sl=(slice(y0,y0+1024+q),slice(x0,x0+1024+q)); hi=cv2.resize(A["ph"][sl],None,fx=2,fy=2,interpolation=cv2.INTER_CUBIC)
            src=rd(f"{SITE}/raw/a15_{X}_{Y}.webp"); keep=np.zeros((4,4),np.uint8)
            for i,j in have: hi[q+j*512:q+(j+1)*512,q+i*512:q+(i+1)*512]=src[j*512:(j+1)*512,i*512:(i+1)*512]; keep[j,i]=1
            save(f"a15_{X}_{Y}",u8(render(closer(A,sl,hi),2.0)[q:-q,q:-q])*np.kron(keep,np.ones((512,512),np.uint8))[...,None],76)      # blank where a tile is not in the fine set
    return t,cv2.resize(o,(1024,1024),interpolation=cv2.INTER_AREA)
def mountain(t):                              # a 1.9 m tile, and how the look answers the satellite image 30 m at a time
    A=analyse(13,*t); c=slice(PAD,-PAD); o=render(A,.5)[c,c]; al=A["al"][c,c]; lo=lambda v:cv2.resize(v,(128,128),interpolation=cv2.INTER_AREA)
    ok=lo(al).ravel()>.995; W=lo(A["W"][c,c]).reshape(-1,3); return t,u8(o),W[ok],lo(o).reshape(-1,3)[ok]
def finish(job):                              # resorts blended in over 90 m, the edge of the area faded into the valley as the photo sheet fades
    (tx,ty),o,small,co=job; o=o.astype(np.float32)/255; r=np.clip((np.arange(1024,dtype=np.float32)+.5)/48,0,1); c=slice(PAD,-PAD)
    for (x,y),s in small.items():
        w=np.ones((1024,1024),np.float32); sl=(slice((y&1)*1024,(y&1)*1024+1024),slice((x&1)*1024,(x&1)*1024+1024))
        if (x-1,y) not in Z14: w*=r[None]
        if (x+1,y) not in Z14: w*=r[::-1][None]
        if (x,y-1) not in Z14: w*=r[:,None]
        if (x,y+1) not in Z14: w*=r[::-1][:,None]
        o[sl]=mix(o[sl],s.astype(np.float32)/255,w)
    al=photo(13,tx,ty)[1][c,c]
    if al.min()<1: o=mix(np.clip(basis(satellite(13,tx,ty)[c,c])@co,0,1),o,al)
    save(f"a13_{tx}_{ty}",u8(o),80)
def around(job): f,co=job; save(f,u8(basis(rd(f"{SRC}/{f}.webp").astype(np.float32)/255)@co),84)
if __name__=="__main__":
    t0=time.time(); say=lambda s:print(f"{time.time()-t0:4.0f} s  {s}",flush=True); files=lambda d:[p for s in SATS for p in glob.glob(f"{d}/{s}*.webp")]
    if "refresh" in sys.argv[1:]:
        os.makedirs(SRC,exist_ok=True); [shutil.copy2(p,SRC) for p in files(SITE+"/img")]
        if os.path.exists(MODELS): os.remove(MODELS)
    assert files(SRC),"data/winter_src is empty: run the full rebuild first, then this with 'refresh'"
    if not os.path.exists(MODELS): train(); say("classifiers trained")
    with ProcessPoolExecutor(WORKERS) as ex:
        a,b=ex.map(resort,sorted(Z14)),ex.map(mountain,sorted(Z13)); small=dict(a); say("resort tiles"); M=list(b)
        X=basis(np.vstack([m[2] for m in M]+[np.full((3000,3),v,np.float32) for v in (.97,1.0)])); y=np.vstack([m[3] for m in M]+[np.tile(SNOW,(6000,1))])      # the brightest snow is SNOW exactly
        co=np.linalg.solve(X.T@X+np.eye(X.shape[1])*3,X.T@y).astype(np.float32); say("mountain side, and valley colours fitted")
        list(ex.map(finish,[(t,o,{q:v for q,v in small.items() if (q[0]>>1,q[1]>>1)==t},co) for t,o,_,_ in M]))
        list(ex.map(around,[(os.path.basename(p)[:-5],co) for p in files(SRC)])); say("valley tiles")
    n=sum(len(f) for _,_,f in os.walk(SITE)); print("site files:",n,"(limit 512)")
