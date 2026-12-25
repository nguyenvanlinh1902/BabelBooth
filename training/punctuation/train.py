"""Bước 2: python train.py 6000   (máy Mac chip Apple, cần mlx)"""
import numpy as np,mlx.core as mx,mlx.nn as nn,mlx.optimizers as op,time,sys
from functools import partial
D=[np.load(f) for f in("sub.npz","wiki.npz")];D=[{k:d[k] for k in "xpcs"} for d in D]
L=48;rng=np.random.default_rng(1)
class Block(nn.Module):
    def __init__(s,d,dil):
        super().__init__();s.n=nn.LayerNorm(d);s.d=nn.Conv1d(d,d,5,padding=2*dil,dilation=dil,groups=d);s.a=nn.Linear(d,2*d);s.b=nn.Linear(d,d);s.o=nn.Dropout(.1)
    def __call__(s,x,m):
        a,g=mx.split(s.a(s.d(s.n(x)*m)),2,-1);return x+s.o(s.b(a*mx.sigmoid(g)))
class Net(nn.Module):
    def __init__(s,e=128,d=192):
        super().__init__();s.e=nn.Embedding(16513,e);s.i=nn.Linear(e,d);s.b=[Block(d,k) for k in(1,2,4,1,2,4)];s.n=nn.LayerNorm(d);s.o=nn.Linear(d,7)
    def __call__(s,x):
        m=(x>0)[...,None];h=s.i(s.e(x))
        for b in s.b:h=b(h,m)
        return s.o(s.n(h))
def batch(n,val=False):
    X=np.zeros((n,L),np.int32);P=np.zeros((n,L),np.int32);C=np.zeros((n,L),np.int32)
    for i in range(n):
        d=D[rng.random()<.45];S=d["s"];cut=int(len(S)*.99)
        j=rng.integers(cut,len(S)-40) if val else rng.integers(0,cut-40)
        a=S[j];k=S[j+rng.integers(1,5)]
        if rng.random()<.3:a+=rng.integers(0,12)
        if rng.random()<.3:k-=rng.integers(0,12)
        k=min(k,a+L);k=max(k,a+1);m=k-a
        X[i,:m]=d["x"][a:k];P[i,:m]=d["p"][a:k];C[i,:m]=d["c"][a:k]
    return mx.array(X),mx.array(P),mx.array(C)
def loss(net,x,p,c):
    y=net(x);m=x>0
    return ((nn.losses.cross_entropy(y[...,:4],p)+nn.losses.cross_entropy(y[...,4:],c))*m).sum()/m.sum()
if __name__=="__main__":
    N=int(sys.argv[1]);net=Net();mx.eval(net.parameters())
    from mlx.utils import tree_flatten
    print("tham số",sum(v.size for _,v in tree_flatten(net.parameters()))/1e6,"triệu")
    o=op.AdamW(op.join_schedules([op.linear_schedule(0,3e-3,500),op.cosine_decay(3e-3,N-500,2e-5)],[500]),weight_decay=.01)
    st=[net.state,o.state,mx.random.state]
    @partial(mx.compile,inputs=st,outputs=st)
    def step(x,p,c):
        l,g=nn.value_and_grad(net,loss)(net,x,p,c);g,_=op.clip_grad_norm(g,1.);o.update(net,g);return l
    import queue,threading
    q=queue.Queue(16);threading.Thread(target=lambda:[q.put(batch(512)) for _ in range(N)],daemon=True).start()
    V=[batch(512,True) for _ in range(12)];t=time.time();A=[]
    def ev():
        net.eval();M=np.zeros((4,4),int);K=np.zeros((3,3),int)
        for x,p,c in V:
            y=net(x);m=np.array(x>0);np.add.at(M,(np.array(p)[m],np.array(y[...,:4].argmax(-1))[m]),1);np.add.at(K,(np.array(c)[m],np.array(y[...,4:].argmax(-1))[m]),1)
        net.train();f=lambda M:[round(200*M[i,i]/(M[i].sum()+M[:,i].sum()),1) for i in range(1,len(M))];return f(M),f(K)
    for i in range(1,N+1):
        A.append(step(*q.get()));mx.eval(st)
        if i%1000==0 or i==200:print(i,round(float(mx.mean(mx.stack(A))),4),"F1 , . ?",ev()[0],"hoa",ev()[1],int(time.time()-t),"s",flush=True);A=[];net.save_weights("net.safetensors")
