"""v10 새 모델(exp293~301) 채점 — v10 Val, 예측 캐시. 사진 단위는 갈변 0.35 · 나머지 0.25."""
from score import *
from v10_rescore import C, S, H, O
from v10_photo import photo
N = ["exp293_v10_cp2ep80_megasynth_seed42", "exp294_v10_cp2ep80_megasynth_seed123", "exp295_v10_cp2ep80_megasynth_seed7"]
HN = ["exp299_v10_cp2ep80_megasynth_hn_seed42", "exp300_v10_cp2ep80_megasynth_hn_seed123", "exp301_v10_cp2ep80_megasynth_hn_seed7"]
S10 = ["exp296_v10_soup3cp3_ftsyn50_seed123", "exp297_v10_soup3cp3_ftsyn50_seed7", "exp298_v10_soup3cp3_ftsyn50_seed42"]
F0 = ("none",)
rows = [("중간 (지금 후보) 기본S+전담 H+O", C(S, F0, H+O)),
        ("기본S + 전담 v10(N)", C(S, F0, N)),
        ("기본S + 전담 하드네거티브(HN)", C(S, F0, HN)),
        ("기본S + 전담 H+HN", C(S, F0, H+HN)),
        ("기본S + 전담 H+O+N", C(S, F0, H+O+N)),
        ("기본S + 전담 H+O+HN", C(S, F0, H+O+HN)),
        ("기본S + 전담 H+O+N+HN", C(S, F0, H+O+N+HN)),
        ("기본S10(v10) + 전담 H+O", C(S10, F0, H+O)),
        ("기본S+S10 + 전담 H+O", C(S+S10, F0, H+O)),
        ("기본S+S10 + 전담 H+O+HN", C(S+S10, F0, H+O+HN))]
for lab, r in rows:
    P = fuse(r); t, per = score(P); pr, exact, ng, nw, fa = photo(P)
    avg = np.mean([v[0] for v in pr.values()])
    print(f"{lab:30s} mAP50-95 {t:.4f} 갈변 {per[5]:.3f} | Class평균 {avg:.1%} 완전일치 {exact:.1%} 갈변찾음 {pr[5][1]}/{pr[5][2]} 오검출 {pr[5][3]}/{pr[5][4]} 정상조각 {fa}/{nw}", flush=True)
