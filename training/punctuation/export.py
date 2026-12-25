"""Bước 3: python export.py net.safetensors ../../core/vi_punctuation.bin   (nén int8)"""
import json,sys,numpy as np,mlx.core as mx
w=mx.load(sys.argv[1]);H={};b=b""
for k,v in w.items():
    v=np.array(v,np.float32);q=v.ndim==2;H[k]=[list(v.shape),len(b),q]
    if q:
        s=np.maximum(np.abs(v).max(1),1e-9)/127;b+=s.astype("<f4").tobytes()+np.round(v/s[:,None]).astype(np.int8).tobytes();b+=b"\0"*(-len(b)%4)
    else:b+=v.astype("<f4").tobytes()
h=json.dumps({"words":open("vocab.txt").read().split("\n"),"weights":H},ensure_ascii=False,separators=(",",":")).encode()
h+=b" "*(-(len(h)+1)%4)
open(sys.argv[2],"wb").write(h+b"\n"+b);print(len(h+b)/1e6,"MB",list(w)[:14])
