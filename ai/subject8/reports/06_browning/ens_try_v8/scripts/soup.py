import sys, torch
from pathlib import Path
WT=Path("/tmp/claude-1000/s/429191555669/scratchpad/sb/ai/subject8"); sys.path.insert(0,str(WT))
from src import registry
from src.fusion import average_weights, start_weight
def manual(names,out):
    ck=[torch.load(registry.find_weight(n),map_location="cpu",weights_only=False) for n in names]
    st=[(c.get("ema") or c["model"]).float().state_dict() for c in ck]
    mean={k:(torch.stack([s[k] for s in st]).mean(0) if v.is_floating_point() else v) for k,v in st[0].items()}
    b=ck[0]; m=b.get("ema") or b["model"]; m.load_state_dict(mean)
    for k in ("best_fitness","train_metrics","train_results"): b[k]=None
    b.update(model=m.half(),ema=None,averaged_from=list(names)); torch.save(b,out); print("ok",out.name)
jobs={
 "spsoup_v8_seed42":["exp246_v8_megasynth_seed42","exp260_v8_cp2_mega20_seed42","exp272_v8_cp2_megamix_seed42"],
 "spsoup_v8_seed123":["exp247_v8_megasynth_seed123","exp261_v8_cp2_mega20_seed123","exp273_v8_cp2_megamix_seed123"],
 "spsoup_v8_seed7":["exp248_v8_megasynth_seed7","exp262_v8_cp2_mega20_seed7","exp274_v8_cp2_megamix_seed7"],
 "bsoup_v8ep80_seed42":["exp263_v8_cp2_ep80_seed42","exp266_v8_cp2_ep80_ftsyn50_seed42"],
 "bsoup_v8ep80_seed123":["exp264_v8_cp2_ep80_seed123","exp267_v8_cp2_ep80_ftsyn50_seed123"],
 "bsoup_v8ep80_seed7":["exp265_v8_cp2_ep80_seed7","exp268_v8_cp2_ep80_ftsyn50_seed7"],
 "bsoup_v8cp2_seed42":["exp240_v8_cp2_seed42","exp243_v8_cp2_ftsyn50_seed42"],
 "bsoup_v8cp2_seed123":["exp241_v8_cp2_seed123","exp244_v8_cp2_ftsyn50_seed123"],
 "bsoup_v8cp2_seed7":["exp242_v8_cp2_seed7","exp245_v8_cp2_ftsyn50_seed7"],
}
for n,ing in jobs.items():
    out=Path("soups")/f"{n}.pt"
    if out.exists(): continue
    starts=[start_weight(torch.load(registry.find_weight(i),map_location="cpu",weights_only=False)) for i in ing]
    print(n,starts)
    if len(set(starts))==1 and not starts[0].startswith("yolo"): average_weights([registry.find_weight(i) for i in ing],out); print("ok",n)
    else: manual(ing,out)
