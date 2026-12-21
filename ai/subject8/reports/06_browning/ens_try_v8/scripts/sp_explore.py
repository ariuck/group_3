from score import *
import itertools, os
have=sorted({p.name.split("__")[0] for p in CACHE.glob("*__tile_none.pkl")})
fam={}
for m in have:
    k=m.rsplit("_seed",1)[0]; fam.setdefault(k,[]).append(m)
print({k:len(v) for k,v in fam.items()})
for k,v in fam.items():
    if len(v)==3:
        t,p=score(fuse({5:(expand(v,("tile",),("none",)),0.7)})); print(f"{k:28s} browning {p[5]:.4f}")
# single models
for m in have:
    t,p=score(fuse({5:([f"{m}__tile_none"],0.7)})); print(f"  single {m:36s} {p[5]:.4f}")
