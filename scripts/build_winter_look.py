# The Snow view ("Powder day"): the sharp snow-free aerial photo, recoloured as a winter morning after snowfall.
#  edges, tree crowns and cast shadows: the GSI aerial photo's own (site/raw), 1 m and 0.5 m
#  where snow lies and how dark each forest is: the real winter satellite image (10 m, Sentinel-2)
#  soft rise and fall of the snow: the laser-scan terrain (site/dem), lit from the winter image's sun
#  two small classifiers are trained from these same images: open snow or trees, and which aerial survey a spot comes from
# The valley around the resorts is the satellite image, recoloured with a curve fitted to the resort tiles so the two meet.
#
# Usage: build_winter_look.py            rewrite site/img from data/winter_src and site/raw (about 2 minutes)
#        build_winter_look.py refresh    first take new satellite tiles from site/img (only right after a full rebuild, see HANDOFF.md)
# Needs numpy, opencv, scikit-learn, joblib.
import os, sys, json, glob, shutil, time
os.environ.setdefault("OMP_NUM_THREADS","2")
import numpy as np, cv2, joblib
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); SITE=ROOT+"/site"; SRC=ROOT+"/data/winter_src"; MODELS=ROOT+"/data/winter_models.pkl"
S=json.load(open(ROOT+"/data/sets.json")); Z14={tuple(t) for t in S["z14"]}; FINE={tuple(t) for t in S["fine"]}
SATS=("10_","11_","12_","a11_"); PAD=64; N=2048; WORKERS=max(1,min(6,(os.cpu_count() or 4)//2)); cv2.setNumThreads(2)
hx=lambda s:np.float32([int(s[i:i+2],16)/255 for i in (1,3,5)])
SNOW,SHADE,GAP,CROWN,TOP=map(hx,("#fbfcfe","#98abc9","#2a3543","#7a8794","#c5ced8"))       # sunlit snow, snow in shadow; between trees, crowns, lit crown tops
FROST,EVERGREEN,GRAIN,TINT=.80,.22,.30,.03                                                  # snow on the crowns; extra darkness of evergreens; surface texture; what is left of the photo's colour
FEATHER=220                                                                                 # px (about 200 m) over which a resort's outer edge fades into the valley
K=np.float32([.3,.55,.15])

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

# ---- the three sources on one grid: a z14 tile at 1 m with PAD px of its neighbours
@lru_cache(12)
def a14(x,y): return rd(f"{SITE}/raw/a14_{x}_{y}.webp") if (x,y) in Z14 else None
@lru_cache(6)
def a11(x,y): return rd(f"{SRC}/a11_{x}_{y}.webp")
def photo(tx,ty):
    out=cv2.copyMakeBorder(a14(tx,ty),PAD,PAD,PAD,PAD,cv2.BORDER_REFLECT_101).copy()
    f=lambda d:(slice(0,PAD),slice(N-PAD,N)) if d<0 else (slice(PAD+N,2*PAD+N),slice(0,PAD)) if d>0 else (slice(PAD,PAD+N),slice(0,N))
    for dy in (-1,0,1):
        for dx in (-1,0,1):
            nb=a14(tx+dx,ty+dy) if dx or dy else None
            if nb is not None: (oy,sy),(ox,sx)=f(dy),f(dx); out[oy,ox]=nb[sy,sx]
    return out
def satellite(tx,ty):                         # moved by (-3.8 m, +5.7 m) to sit on the photo, as in build_img_all.py
    q=PAD//8+2; n=256+2*q; X0,Y0=tx*256-q,ty*256-q; out=np.zeros((n,n,3),np.uint8)
    for sy in range(Y0//2048,(Y0+n-1)//2048+1):
        for sx in range(X0//2048,(X0+n-1)//2048+1):
            sh=a11(sx,sy)
            if sh is None: continue
            x0,x1=max(X0,sx*2048),min(X0+n,sx*2048+2048); y0,y1=max(Y0,sy*2048),min(Y0+n,sy*2048+2048)
            out[y0-Y0:y1-Y0,x0-X0:x1-X0]=sh[y0-sy*2048:y1-sy*2048,x0-sx*2048:x1-sx*2048]
    out=cv2.warpAffine(out.astype(np.float32)/255,np.float32([[1,0,-.5],[0,1,.75]]),(n,n),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,borderMode=cv2.BORDER_REPLICATE)
    big=cv2.resize(out,(n*8,n*8),interpolation=cv2.INTER_CUBIC); o=q*8-PAD; return np.clip(big[o:o+N+2*PAD,o:o+N+2*PAD],0,1)
def relief(tx,ty):                            # terrain lit from azimuth 160.3, elevation 30.7, as lighter or darker than its surroundings
    n=512; q=PAD//4+8; big=np.zeros((3*n,3*n),np.float32); ok=np.zeros((3*n,3*n),np.float32)
    for j in range(3):
        for i in range(3):
            t=rd(f"{SITE}/dem/14_{tx+i-1}_{ty+j-1}.webp"); sl=(slice(j*n,(j+1)*n),slice(i*n,(i+1)*n))
            if t is not None: t=t.astype(np.float32); big[sl]=t[...,0]*256+t[...,1]+t[...,2]/256-32768; ok[sl]=1
    w=slice(n-q,2*n+q); d,o=big[w,w],ok[w,w]
    if not o.all(): d=d*o+cv2.copyMakeBorder(big[n:2*n,n:2*n],q,q,q,q,cv2.BORDER_REPLICATE)*(1-o)
    gx=cv2.Sobel(d,cv2.CV_32F,1,0,ksize=3)/(8*3.83); gy=cv2.Sobel(d,cv2.CV_32F,0,1,ksize=3)/(8*3.83); az,el=np.radians(160.3),np.radians(30.7)
    hs=np.clip((-gx*np.sin(az)*np.cos(el)+gy*np.cos(az)*np.cos(el)+np.sin(el))/np.sqrt(gx*gx+gy*gy+1),0,1); hb=cv2.GaussianBlur(hs,(0,0),7)
    r=cv2.resize(np.clip((hs-hb)/(hb+.25),-.45,.35),None,fx=4,fy=4,interpolation=cv2.INTER_CUBIC); k=q*4-PAD; return r[k:k+N+2*PAD,k:k+N+2*PAD]

# ---- learning what the photo shows
def feats(ph):                                # colour, colour nearby, roughness at three sizes
    a=ph.astype(np.float32)/255; L=a@K; f=[a[...,0],a[...,1],a[...,2]]+[blur(a[...,c],s) for s in (3,9) for c in range(3)]
    for s in (1.5,4,9): m=blur(L,s); f.append(np.sqrt(np.maximum(blur(L*L,s)-m*m,0))/(m+.06))
    return np.stack(f+[L-blur(L,2),blur(L,25)],-1)
def sample(t,n=9000):                         # labels: clearly white or clearly wooded in the satellite image; clearly green-cast or clearly not in the photo
    ph,W=photo(*t),satellite(*t); F=feats(ph).reshape(-1,14); r=np.random.default_rng(t[0]*7+t[1]); lum=W.mean(-1); blue=W[...,2]-W[...,0]
    er=lambda m,k:cv2.erode(m.astype(np.uint8),np.ones((k,k),np.uint8))>0; inn=np.zeros(lum.shape,bool); inn[PAD:-PAD,PAD:-PAD]=True
    a=ph.astype(np.float32)/255; c=blur(a[...,1]-a[...,0],20); X,y=[],[]
    for m,lab in ((er(lum>.86,9),1),(er((lum<.70)&(blue<.03),9),0)): i=np.flatnonzero(m&inn); i=r.choice(i,min(n//2,len(i)),False) if len(i) else i; X.append(F[i]); y.append(np.full(len(i),lab))
    old=np.where(er(c>.045,41),1,np.where(er(c<.012,41),0,-1)); i=np.flatnonzero((old>=0)&inn); i=r.choice(i,min(n//2,len(i)),False)
    return np.vstack(X),np.concatenate(y),F[i],old.ravel()[i]
def train():
    from sklearn.ensemble import HistGradientBoostingClassifier as H
    with ProcessPoolExecutor(WORKERS) as ex: R=list(ex.map(sample,sorted(Z14)))
    X,y,X2,y2=(np.concatenate([r[i] for r in R]) for i in range(4)); g=np.concatenate([np.full(len(r[1]),i) for i,r in enumerate(R)]); te=g%5==0
    h=lambda:H(max_iter=120,max_leaf_nodes=24,learning_rate=.12,l2_regularization=1.0,random_state=0)
    print("snow or trees, on tiles left out of training: %.3f right"%h().fit(X[~te],y[~te]).score(X[te],y[te]))
    joblib.dump((h().fit(X,y),H(max_iter=60,max_leaf_nodes=16,random_state=0).fit(X2,y2)),MODELS)
@lru_cache(1)
def models(): return joblib.load(MODELS)
prob=lambda m,F:m.predict_proba(F.reshape(-1,F.shape[-1]))[:,1].reshape(F.shape[:2]).astype(np.float32)
def survey(p):                                # the photo is a patchwork of a hazy green survey and a crisp autumn one: big areas, no islands
    b=(cv2.medianBlur(u8(p),21)>127).astype(np.uint8)
    for v in (1,0):
        n,lab,st,_=cv2.connectedComponentsWithStats((b==v).astype(np.uint8),connectivity=4); sm=st[:,4]<9000; sm[0]=False; b[sm[lab]]=1-v
    return b.astype(np.float32)
def snap(a,old):                              # put the join exactly where the photo's colour changes; the classifier is only right to about 10 m
    if not .001<old.mean()<.999: return old
    b=(old>.5).astype(np.uint8); e=np.ones((41,41),np.uint8); band=cv2.dilate(b,e)-cv2.erode(b,e); L=a@K; dist=0
    for c in (blur(a[...,0]-a[...,1],1.5),blur(a[...,2]-a[...,1],1.5),.4*blur(L,1.5)):
        m=[blur(c*w,18)/blur(w,18) for w in ((b==v)*(1-band.astype(np.float32))+1e-4 for v in (0,1))]; dist=dist+(c-m[0])**2-(c-m[1])**2
    b=np.where(band>0,(blur(dist,2)>0).astype(np.uint8),b); return cv2.GaussianBlur((cv2.medianBlur(b*255,31)/255).astype(np.float32),(0,0),.8)
def level(a,old,k=1.0):                       # brightness on one scale for both surveys, with the join between them healed
    L=a@K; Ln=np.clip((L-.05)/.60,0,1.3)*(1-old)+np.clip((L-.27)/.50,0,1.3)*old
    if .001<old.mean()<.999:
        near=blur(old,22*k); g=np.clip(4*near*(1-near),0,1); o2,n2=old+1e-3,1-old+1e-3                          # the two were shot at different hours: let a shadow that stops
        ao,an=blur(Ln*o2,14*k)/blur(o2,14*k),blur(Ln*n2,14*k)/blur(n2,14*k); Ln=np.clip(Ln+g*((ao+an)/2-np.where(old>.5,ao,an)),0,1.3)    # dead at the join fade out over some 30 m
        r=int(5*k)*2+1; band=cv2.dilate(((old>.03)&(old<.97)).astype(np.float32),np.ones((r,r),np.float32))
        w=1-band+1e-3; f=blur(Ln*w,5*k)/blur(w,5*k); b=blur(band,1.5*k); Ln=Ln*(1-b)+f*b
    return Ln
def analyse(ph,W,rel):                        # per metre: open snow (op), brightness (Ln), and the sources they came from
    F=feats(ph); a=ph.astype(np.float32)/255; mo,ms=models()
    old=ss(.35,.65,cv2.resize(survey(prob(ms,F[::4,::4])),(a.shape[1],a.shape[0]),interpolation=cv2.INTER_LINEAR)); old=snap(a,old); Ln=level(a,old); p=prob(mo,F); del F
    lum=W.mean(-1); blue=np.maximum(W[...,2]-W[...,0],0); s=ss(.58,.90,lum+1.6*blue)
    dark=1-ss(.10,.32,blur(Ln,3))                                        # the photo says little in deep shade, so lean on the satellite there
    raw=sig((1.25-.85*dark)*logit(p)+(.60+.30*dark)*logit(s)); o=ss(.30,.70,np.clip(guided(np.sqrt(np.clip(Ln,0,1)),raw,5,.002),0,1))
    n,lab,st,_=cv2.connectedComponentsWithStats((o>.5).astype(np.uint8),connectivity=4); sm=st[:,4]<800; sm[0]=False
    o=o*(1-.85*np.clip(blur(cv2.dilate(sm[lab].astype(np.float32),np.ones((7,7),np.float32)),1.5),0,1))      # no confetti of tiny clearings
    o=o*(1-dark)+blur(raw,5)*.68*dark                                     # shade fades in and out instead of drawing a hard edge
    return dict(old=old,op=o.astype(np.float32),W=W,a=a,Ln=Ln,rel=rel)
def closer(A,sl,ph):                          # the same fields for a quarter of the tile at 0.5 m, edges re-cut on the finer photo
    H=ph.shape[0]; R=lambda v:cv2.resize(v[sl],(H,H),interpolation=cv2.INTER_LINEAR); a=ph.astype(np.float32)/255; old=R(A["old"]); Ln=level(a,old,2.0)
    return dict(old=old,op=np.clip(guided(np.sqrt(np.clip(Ln,0,1)),R(A["op"]),5,.004),0,1),W=R(A["W"]),a=a,Ln=Ln,rel=R(A["rel"]))

# ---- the look
def render(A,k=1.0):
    Ln,W,a,rel=A["Ln"],A["W"],A["a"],A["rel"]; lum=W.mean(-1); blue=np.maximum(W[...,2]-W[...,0],0)
    lit=ss(.12,.46,blur(Ln,.7*k)); soft=ss(.42,.97,lum+.30*blue)         # cast shadows from the photo, broad shading from the winter image
    fine=np.clip((Ln-blur(Ln,4*k))*GRAIN,-.16,.06); mid=np.clip((blur(Ln,3*k)-blur(Ln,22*k))*.16,-.07,.05)
    t=np.clip(lit*(1-.50*(1-soft))*(1+1.15*np.minimum(rel+.02,0)),0,1)+.10*(1-lit)*np.clip(rel,-.4,.4)
    snow=mix(SHADE,SNOW,np.clip(t,-.15,1))*(1+fine+mid)[...,None]
    m=blur(Ln,9*k); cr=np.clip(.5+.55*(Ln-m)/(m+.10),0,1.15); ev=1-ss(.22,.55,lum+.5*blue)     # crown tops against gaps; evergreen or bare
    big=.55*ss(.08,.52,blur(Ln,7*k))+.45*ss(.15,.70,lum+blue)            # forest brightness, anchored to the winter image so both surveys agree
    t=np.clip(cr*.80+big*.42-.18,0,1); tree=np.where((t<.5)[...,None],mix(GAP,CROWN,t*2),mix(CROWN,TOP,t*2-1))
    tree=(tree+(a-(a@K)[...,None])*(1-A["old"])[...,None]*TINT)*(1-EVERGREEN*ev)[...,None]
    tree=mix(tree,mix(SHADE,SNOW,.25+.75*big),np.clip(FROST*ss(.40,.90,cr)*(1-.45*ev)*(.30+.70*big),0,1))
    return np.clip(mix(tree,snow,A["op"]),0,1)
def basis(W): l=W.mean(-1,keepdims=True); b=np.maximum(W[...,2:3]-W[...,0:1],0); return np.concatenate([np.ones_like(l),W,l*l,l**3,b,b*l,b*b],-1)
def rim(tx,ty):                               # 1 inside, falling to 0 along sides and corners that have no resort tile next to them
    w=np.ones((N,N),np.float32); r=np.arange(N,dtype=np.float32)+.5; y,x=r[:,None],r[None,:]; D={-1:(x,y),1:(N-x,N-y)}
    for dy in (-1,0,1):
        for dx in (-1,0,1):
            if (dx,dy)==(0,0) or (tx+dx,ty+dy) in Z14: continue
            if dx and dy:
                if (tx+dx,ty) in Z14 and (tx,ty+dy) in Z14: w=np.minimum(w,ss(0,FEATHER,np.hypot(D[dx][0],D[dy][1])))
            else: w=np.minimum(w,ss(0,FEATHER,D[dx][0] if dx else D[dy][1]))
    return w
def fit(t):                                   # how the look answers the satellite image, 16 m at a time
    A=analyse(photo(*t),satellite(*t),relief(*t)); lo=lambda v:cv2.resize(v[PAD:-PAD,PAD:-PAD],(128,128),interpolation=cv2.INTER_AREA).reshape(-1,3)[::5]
    return lo(A["W"]),lo(render(A))
def tile(job):
    (tx,ty),co=job; ph=photo(tx,ty); A=analyse(ph,satellite(tx,ty),relief(tx,ty)); w=rim(tx,ty); c=slice(PAD,-PAD)
    under=np.clip(basis(A["W"][c,c])@co,0,1) if w.min()<1 else None
    o=render(A)[c,c]; o=o if under is None else mix(under,o,w); save(f"a14_{tx}_{ty}",u8(o),76); save(f"14_{tx}_{ty}",cv2.resize(u8(o),(512,512),interpolation=cv2.INTER_AREA),78)
    q=40
    for qy in (0,1):
        for qx in (0,1):
            X,Y=tx*2+qx,ty*2+qy; have=[(i,j) for j in range(4) for i in range(4) if (X*4+i,Y*4+j) in FINE]
            if not have: continue
            y0,x0=PAD+qy*1024-q//2,PAD+qx*1024-q//2; sl=(slice(y0,y0+1024+q),slice(x0,x0+1024+q)); hi=cv2.resize(ph[sl],None,fx=2,fy=2,interpolation=cv2.INTER_CUBIC)
            src=rd(f"{SITE}/raw/a15_{X}_{Y}.webp"); keep=np.zeros((4,4),np.uint8)
            for i,j in have: hi[q+j*512:q+(j+1)*512,q+i*512:q+(i+1)*512]=src[j*512:(j+1)*512,i*512:(i+1)*512]; keep[j,i]=1
            o=render(closer(A,sl,hi),2.0)[q:-q,q:-q]
            if under is not None: h=(slice(qy*1024,(qy+1)*1024),slice(qx*1024,(qx+1)*1024)); o=mix(cv2.resize(under[h],(N,N),interpolation=cv2.INTER_LINEAR),o,cv2.resize(w[h],(N,N),interpolation=cv2.INTER_LINEAR))
            save(f"a15_{X}_{Y}",u8(o)*np.kron(keep,np.ones((512,512),np.uint8))[...,None],76)          # blank where a tile is not in the fine set
def around(job): f,co=job; save(f,u8(basis(rd(f"{SRC}/{f}.webp").astype(np.float32)/255)@co),84)
if __name__=="__main__":
    t0=time.time(); say=lambda s:print(f"{time.time()-t0:4.0f} s  {s}",flush=True); files=lambda d:[p for s in SATS for p in glob.glob(f"{d}/{s}*.webp")]
    if "refresh" in sys.argv[1:]:
        os.makedirs(SRC,exist_ok=True); [shutil.copy2(p,SRC) for p in files(SITE+"/img")]
        if os.path.exists(MODELS): os.remove(MODELS)
    assert files(SRC),"data/winter_src is empty: run the full rebuild first, then this with 'refresh'"
    if not os.path.exists(MODELS): train(); say("classifiers trained")
    T=sorted(Z14)
    with ProcessPoolExecutor(WORKERS) as ex:
        R=list(ex.map(fit,T[::2])); X=basis(np.vstack([r[0] for r in R]+[np.full((3000,3),v,np.float32) for v in (.97,1.0)])); y=np.vstack([r[1] for r in R]+[np.tile(SNOW,(6000,1))])      # the brightest snow is SNOW exactly
        co=np.linalg.solve(X.T@X+np.eye(X.shape[1])*3,X.T@y).astype(np.float32); say("valley colours fitted")
        list(ex.map(tile,[(t,co) for t in T])); say("resort tiles")
        list(ex.map(around,[(os.path.basename(p)[:-5],co) for p in files(SRC)])); say("valley tiles")
    n=sum(len(f) for _,_,f in os.walk(SITE)); print("site files:",n,"(limit 512)")
