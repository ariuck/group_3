from score import *
BASE=[0,1,2,3,6]
def base(ms,views=("full",),flips=FLIPS,iou=0.7): return {c:(expand(ms,views,flips),iou) for c in BASE}
H=["exp236_v7_megasynth_seed42","exp237_v7_megasynth_seed123","exp238_v7_megasynth_seed7"]
sp={5:(expand(H,("tile",),("none",)),0.7)}
F={
 "Scp3":["soup3_v6_cp3_seed123","soup3_v6_cp3_seed7","soup3_v6_cp3_seed42"],
 "S6":["soup3_v6_seed123","soup3_v6_seed7","soup3_v6_seed42","soup3_v6_seed1","soup3_v6_seed2"],
 "Bep80":["bsoup_v8ep80_seed42","bsoup_v8ep80_seed123","bsoup_v8ep80_seed7"],
 "Bcp2":["bsoup_v8cp2_seed42","bsoup_v8cp2_seed123","bsoup_v8cp2_seed7"],
 "E80":["exp263_v8_cp2_ep80_seed42","exp264_v8_cp2_ep80_seed123","exp265_v8_cp2_ep80_seed7","exp266_v8_cp2_ep80_ftsyn50_seed42","exp267_v8_cp2_ep80_ftsyn50_seed123","exp268_v8_cp2_ep80_ftsyn50_seed7"],
 "cp3ft":["exp253_v8_cp3_ftsyn50_seed42","exp254_v8_cp3_ftsyn50_seed123","exp255_v8_cp3_ftsyn50_seed7"],
}
have={p.name.split("__")[0] for p in CACHE.glob("*__full_hv.pkl")}
F={k:v for k,v in F.items() if all(m in have for m in v)}
print("families",list(F))
combos=[["Scp3"],["Scp3","S6"],["Scp3","Bep80"],["Scp3","S6","Bep80"],["Scp3","Bep80","Bcp2"],["Scp3","S6","Bep80","Bcp2"],["Bep80"],["Bep80","Bcp2"]]
for c in combos:
    if all(k in F for k in c):
        run({**base(sum((F[k] for k in c),[])),**sp},"+".join(c))
