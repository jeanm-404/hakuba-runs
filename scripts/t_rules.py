# The real project's rules, tried by two throwaway accounts that clean up after themselves: SSL_CERT_FILE=/etc/ssl/cert.pem python3 scripts/t_rules.py
import io, json, os, random, string, urllib.error, urllib.request
from PIL import Image
S=json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),"data","share.json"))); bad=[]
def call(m,p,body=None,tok=None,ct="application/json",**h):
    d=body if isinstance(body,bytes) else None if body is None else json.dumps(body).encode()
    q=urllib.request.Request(S["url"]+p,data=d,method=m,headers={"apikey":S["key"],"User-Agent":"hakuba-runs-test","Content-Type":ct,**({"Authorization":"Bearer "+tok} if tok else {}),**{k.replace("_","-"):v for k,v in h.items()}})
    try: r=urllib.request.urlopen(q,timeout=20); c,b=r.status,r.read()
    except urllib.error.HTTPError as e: c,b=e.code,e.read()
    try: b=json.loads(b)
    except Exception: pass
    return c,b
def check(what,ok,got): print(("ok    " if ok else "WRONG ")+what,"" if ok else str(got)[:300]); ok or bad.append(what)
def jpg(kb=0): f=io.BytesIO(); Image.new("RGB",(300,200),(120,140,200)).save(f,"JPEG"); return f.getvalue()+b"\0"*kb*1024
new=lambda:"photo-"+"".join(random.choices(string.ascii_lowercase+string.digits,k=12)); rows="/rest/v1/photos"; rep={"Prefer":"return=representation"}
row=lambda i,**k:{"id":i,"name":"Test","lng":137.83,"lat":36.70,"ele":800,"taken":"2025-02-14T10:32","acc":5,"w":300,"h":200,**k}
c,b=call("GET",rows+"?select=id"); check("a visitor without an account sees the list",c==200 and isinstance(b,list),(c,b)); start=len(b) if isinstance(b,list) else -1
c,b=call("POST",rows,row(new())); check("cannot add without an account",c in (401,403),(c,b))
A,B=[(b["access_token"],b["user"]["id"]) for b in (call("POST","/auth/v1/signup",{})[1] for _ in range(2))]
i,j=new(),new(); fa,fs=f"{A[1]}/{i}.jpg",f"{A[1]}/{i}-s.jpg"; up=lambda k,t,b=None,ct="image/jpeg":call("POST","/storage/v1/object/photos/"+k,b or jpg(),t,ct)
try:
    for k in (fa,fs): c,b=up(k,A[0]); check("A uploads a picture",c==200,(c,b))
    c,b=call("POST",rows,row(i),A[0],**rep); check("A adds the photo",c==201 and b[0]["owner"]==A[1],(c,b))
    c,b=call("POST",rows,row(i),B[0]); check("the same photo is refused a second time",c==409,(c,b))
    c,b=call("GET",rows+"?select=*&id=eq."+i); check("everyone sees it",c==200 and len(b)==1,(c,b)); print("      public columns:",", ".join(b[0]) if b else b)
    c,b=call("GET","/storage/v1/object/public/photos/"+fa); check("everyone can open the picture",c==200,(c,str(b)[:80]))
    c,b=call("PATCH",rows+"?id=eq."+i,{"name":"Hacked"},B[0],**rep); check("B cannot rename it",b==[] or c in (401,403),(c,b))
    c,b=call("DELETE",rows+"?id=eq."+i,None,B[0],**rep); check("B cannot delete it",b==[] or c in (401,403),(c,b))
    c,b=call("DELETE","/storage/v1/object/photos",{"prefixes":[fa,fs]},B[0]); c2,_=call("GET","/storage/v1/object/public/photos/"+fa+"?x=1"); check("B cannot delete its picture",b==[] and c2==200,(c,b,c2))
    c,b=up(f"{A[1]}/{j}.jpg",B[0]); check("B cannot upload into A's folder",c>=400,(c,b))
    c,b=call("POST",rows,row(j,owner=A[1]),B[0]); check("B cannot add a photo in A's name",c in (400,401,403),(c,b))
    c,b=call("PATCH",rows+"?id=eq."+i,{"lng":137.9},A[0],**rep); check("nobody can move a photo afterwards",c in (400,401,403),(c,b))
    c,b=call("POST",rows,row(j,lng=2.35,lat=48.85),B[0]); check("a photo outside the map is refused",c==400,(c,b))
    c,b=up(f"{B[1]}/{j}.jpg",B[0],jpg(700)); check("a picture over 600 KB is refused",c>=400,(c,b))
    c,b=up(f"{B[1]}/{j}.png",B[0],b"\x89PNG....","image/png"); check("anything but a JPEG is refused",c>=400,(c,b))
    c,b=call("GET","/rest/v1/admins",None,A[0]); check("the admin list cannot be read",c>=400,(c,b)); c,b=call("GET","/rest/v1/admins",None,A[0],Accept_Profile="private"); check("nor through its own schema",c>=400,(c,b))
    c,b=call("POST","/rest/v1/rpc/is_boss",{},A[0]); check("a normal account is not an admin",c==200 and b is False,(c,b)); c,b=call("POST","/rest/v1/rpc/is_boss",{}); check("and a visitor cannot ask",c>=400,(c,b))
    c,b=call("PATCH",rows+"?id=eq."+i,{"name":"First chair"},A[0],**rep); check("A renames it",c==200 and b and b[0]["name"]=="First chair",(c,b))
finally:
    c,b=call("DELETE",rows+"?id=eq."+i,None,A[0],**rep); check("A deletes it",c==200 and len(b)==1,(c,b)); c,b=call("DELETE","/storage/v1/object/photos",{"prefixes":[fa,fs]},A[0]); check("and its pictures",c==200 and len(b)==2,(c,b))
c,b=call("GET",rows+"?select=id"); check("nothing left behind",len(b)==start,(c,b)); print("ALL PASSED" if not bad else "PROBLEMS: "+"; ".join(bad))
