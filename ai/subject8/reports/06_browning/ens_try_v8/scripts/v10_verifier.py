"""2단계 갈변 확인기 효과 (v10 Val, 중간 후보 + 뒤집기 포함 조합). 확인기는 Train 으로만 학습 (scripts/54)."""
import importlib.util, sys, pickle
from score import *
from v10_rescore import C, S, H, O
from v10_photo import photo
R = Path("/home/user1/group_3/ai/subject8")
sp = importlib.util.spec_from_file_location("ver", R / "scripts" / "54_browning_verifier.py"); ver = importlib.util.module_from_spec(sp); sp.loader.exec_module(ver)
lin = ver.load()
def verified(preds):
    cr, idx = [], []
    for i, (b, q, c) in enumerate(preds):
        img = None
        for j, (bb, qq, cc) in enumerate(zip(b, q, c)):
            if cc == 5 and qq >= 0.02:
                img = img if img is not None else cv2.imread(str(IMAGES[i]))
                cr.append(ver.crop(img, *bb)); idx.append((i, j))
    p = ver.predict(lin, ver.features(cr))
    return idx, p
def apply(preds, idx, p, mode):
    out = [(b.copy(), q.copy(), c.copy()) for b, q, c in preds]
    for (i, j), pp in zip(idx, p):
        q = out[i][1]
        if mode == "곱": q[j] *= pp
        elif mode == "루트곱": q[j] *= pp ** 0.5
        elif mode == "0.2 미만 제거": q[j] *= (pp >= 0.2)
    return out
import cv2
for lab, r in (("중간 (뒤집기 없음 + 전담6)", C(S, ("none",), H+O)), ("D + WBF0.8", C(S, FLIPS, H+O, 0.8))):
    P = fuse(r); idx, p = verified(P)
    for mode in ("확인기 없음", "곱", "루트곱", "0.2 미만 제거"):
        Q = P if mode == "확인기 없음" else apply(P, idx, p, mode)
        t, per = score(Q); pr, exact, ng, nw, fa = photo(Q)
        avg = np.mean([v[0] for v in pr.values()])
        print(f"{lab:22s} {mode:10s} mAP50-95 {t:.4f} 갈변 {per[5]:.3f} | 사진 Class평균 {avg:.1%} 완전일치 {exact:.1%} 갈변 찾음 {pr[5][1]}/{pr[5][2]} 오검출 {pr[5][3]}/{pr[5][4]} 정상조각 {fa}/{nw}", flush=True)
