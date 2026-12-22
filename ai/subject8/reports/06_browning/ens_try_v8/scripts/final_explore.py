from score import *
BASE=[0,1,2,3,6]
S=["soup3_v6_cp3_seed123","soup3_v6_cp3_seed7","soup3_v6_cp3_seed42"]
H=["exp236_v7_megasynth_seed42","exp237_v7_megasynth_seed123","exp238_v7_megasynth_seed7"]
full=lambda c: expand(S,("full",))
sp={5:(expand(H,("tile",),("none",)),0.7)}
A={**{c:(full(c),0.7) for c in BASE},**sp}
run(A,"A")
# tiles for base classes: full+tile none, full+tile 4flip
for lab,tv in [("full4+tile_none",expand(S,("tile",),("none",))),("full4+tile4",expand(S,("tile",)))]:
    r={**{c:(full(c)+tv,0.7) for c in BASE},**sp}; t,p=run(r,lab)
    best={c:(full(c)+tv,0.7) if p[c]>score(fuse({c:A[c]}))[1][c] else A[c] for c in BASE}
# wbf iou sweep for base
for iou in (0.55,0.6,0.65,0.75,0.8):
    run({**{c:(full(c),iou) for c in BASE},**sp},f"base wbf iou {iou}")
# browning: add base browning boxes into specialist fusion
run({**{c:(full(c),0.7) for c in BASE},5:(expand(H,("tile",),("none",))+expand(S,("full",),("none",)),0.7)},"browning spec+base")
