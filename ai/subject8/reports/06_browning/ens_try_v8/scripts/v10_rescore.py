from score import *
BASE=[0,1,2,3,6]
S=["soup3_v6_cp3_seed123","soup3_v6_cp3_seed7","soup3_v6_cp3_seed42"]
H=["exp236_v7_megasynth_seed42","exp237_v7_megasynth_seed123","exp238_v7_megasynth_seed7"]
O=["exp269_v8_cp2ep80_megasynth_seed42","exp270_v8_cp2ep80_megasynth_seed123","exp271_v8_cp2ep80_megasynth_seed7"]
V8B=["exp263_v8_cp2_ep80_seed42","exp264_v8_cp2_ep80_seed123","exp265_v8_cp2_ep80_seed7","exp266_v8_cp2_ep80_ftsyn50_seed42","exp267_v8_cp2_ep80_ftsyn50_seed123","exp268_v8_cp2_ep80_ftsyn50_seed7"]
def C(bm,bf,sm,iou=0.7,insect_tile=False):
    r={c:(expand(bm,("full",),bf),iou) for c in BASE}
    if insect_tile: r[3]=(expand(bm,("tile",),("none",)),iou)
    r[5]=(expand(sm,("tile",),("none",)),0.7); return r
rows=[("A 석범 조합",C(S,FLIPS,H)),("B 전담=우리 269~271",C(S,FLIPS,O)),("C 기본=우리 v8 6개",C(V8B,FLIPS,O)),("D 전담 6개",C(S,FLIPS,H+O)),
      ("E A+WBF0.8",C(S,FLIPS,H,0.8)),("D+WBF0.8",C(S,FLIPS,H+O,0.8)),("D+벌레 조각",C(S,FLIPS,H+O,0.8,True)),
      ("중간(뒤집기X)+전담6",C(S,("none",),H+O)),("빠른 후보",C(S[:1],("none",),H[:1]))]
for lab,r in rows: run(r,lab)
