"""Bước 1: đổi chữ có dấu câu thành nhãn. Cần data/sub.gz và data/wiki.gz, xem README.md."""
import gzip,re,collections,multiprocessing as mp,numpy as np,pickle,sys,unicodedata
D="không một hai ba bốn năm sáu bảy tám chín".split()
def three(n,full):
    h,t,u=n//100,n//10%10,n%10;o=[]
    if h or full:o+=[D[h],"trăm"]
    if t>1:o+=[D[t],"mươi"]
    elif t==1:o+=["mười"]
    elif u and o:o+=["lẻ"]
    if u:o+=["mốt" if u==1 and t>1 else "lăm" if u==5 and t else D[u]]
    return o
def num(s):
    n=int(s)
    if len(s)>9 or (len(s)>1 and s[0]=="0"):return [D[int(c)] for c in s]
    if n==0:return ["không"]
    o=[];g=[(n//10**6,"triệu"),(n//1000%1000,"nghìn"),(n%1000,"")]
    for v,w in g:
        if v:o+=three(v,bool(o))+([w] if w else [])
    return o
T={}
for a,b in(("oa","òóỏõọ|àáảãạ"),("oe","òóỏõọ|èéẻẽẹ"),("uy","ùúủũụ|ỳýỷỹỵ")):
    x,y=b.split("|")
    for p,q in zip(x,y):T[a[0]+q]=p+a[1]
def key(w):
    w=w.lower();return w[:-2]+T.get(w[-2:],w[-2:])
VI=re.compile("[ăâđêôơưàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]",re.I)
TOK=re.compile(r"[0-9]+|[^\W\d_]+|[.,!?;:…]+")
def line(l):
    l=unicodedata.normalize("NFC",l.strip());k=len(l.split())
    if k<1 or k>80 or len(VI.findall(l))<.35*k or re.search(r"[{}<>|=↑\[\]]|http|www",l):return None
    l=re.sub(r"(\d)[.](\d{3})(?!\d)",r"\1\2",l);l=re.sub(r"(\d),(\d)",r"\1 phẩy \2",l);l=re.sub(r"\([^)]*\)"," ",l).replace("%"," phần trăm ")
    o=[]
    for t in TOK.findall(l):
        if t[0] in "0123456789":o+=[[w,0,0] for w in num(t)]
        elif t[0].isalpha():o.append([key(t),0,2 if len(t)>1 and t.isupper() else int(t[0].isupper())])
        elif o and not o[-1][1]:o[-1][1]=3 if "?" in t else 2 if t[0] in ".!…" else 1
    if len(o)>3 and sum(c==2 for _,_,c in o)>.5*len(o):return None
    return o or None
def work(ls):
    return [r for r in map(line,ls) if r]
def chunks(f):
    b=[]
    for l in gzip.open(f,"rt",encoding="utf8",errors="ignore"):
        b.append(l)
        if len(b)==20000:yield b;b=[]
    yield b
if __name__=="__main__":
    W=[];C=collections.Counter()
    with mp.Pool(8) as p:
        for name in("sub","wiki"):
            ws=[];P=[];K=[];S=[]
            for r in p.imap(work,chunks(f"data/{name}.gz")):
                for s in r:
                    S.append(len(ws))
                    for w,a,c in s:ws.append(sys.intern(w));P.append(a);K.append(c)
            C.update(ws);W.append((name,ws,P,K,S));print(name,len(S),len(ws),np.bincount(P),np.bincount(K),flush=True)
    V=[w for w,c in C.most_common(16000)];ix={w:i+1 for i,w in enumerate(V)}
    def fnv(w):
        h=2166136261
        for b in w.encode():h=(h^b)*16777619&0xffffffff
        return 16001+h%512
    print("phủ từ vựng",sum(C[w] for w in V)/sum(C.values()),V[-5:])
    for name,ws,P,K,S in W:
        m={w:ix.get(w) or fnv(w) for w in set(ws)}
        np.savez(f"{name}.npz",x=np.array([m[w] for w in ws],np.uint16),p=np.array(P,np.uint8),c=np.array(K,np.uint8),s=np.array(S,np.int32))
    open("vocab.txt","w").write("\n".join(V))
