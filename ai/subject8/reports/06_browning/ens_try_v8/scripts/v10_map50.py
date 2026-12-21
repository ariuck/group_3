from score import *
from v10_rescore import C, S, H, O
import score as SC
iouv = torch.linspace(0.5, 0.95, 10)
def score50(preds):
    matcher = type("M", (), {"iouv": iouv})()
    tp, conf, cls, gl_all = [], [], [], []
    for (box, cf, cl), (gb, gl) in zip(preds, gts()):
        hit = np.zeros((len(box), 10), bool)
        if len(box) and len(gl):
            hit = BaseValidator.match_predictions(matcher, torch.as_tensor(cl.astype(int)), torch.as_tensor(gl), box_iou(torch.as_tensor(gb), torch.as_tensor(box.astype(np.float32)))).numpy()
        tp.append(hit); conf.append(cf); cls.append(cl); gl_all.append(gl)
    ap, ids = ap_per_class(np.concatenate(tp), np.concatenate(conf), np.concatenate(cls).astype(int), np.concatenate(gl_all))[5:7]
    return ap[:,0].mean(), {NAMES[int(c)][:6]: round(float(ap[i,0]),3) for i,c in enumerate(ids)}
for lab, r in [("D+WBF0.8", C(S,FLIPS,H+O,0.8)), ("빠른 후보", C(S[:1],("none",),H[:1]))]:
    print(lab, "mAP50", score50(fuse(r)))
