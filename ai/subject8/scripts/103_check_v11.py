"""ens_v11 을 실제 검출기로 Test 81장에 돌려 6종 점수와 속도를 확인한다 (참고 점수).

    .venv/bin/python scripts/103_check_v11.py   → reports/test_v11.txt
"""
import importlib.util
import pickle
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
s = importlib.util.spec_from_file_location("m69", ROOT / "scripts/69_check_v10_3.py")
c = importlib.util.module_from_spec(s)
s.loader.exec_module(c)
from src.ensemble import EnsembleDetector  # noqa: E402

real = EnsembleDetector.from_config.__func__
EnsembleDetector.from_config = classmethod(lambda cls, path, *a: real(cls, "configs/best_model_v11.yaml", *a))
raw = pickle.load(open(c.CACHE / "final_test_v10.pkl", "rb"))
O = c.predict([ROOT / f"data/yolo_v10/images/test/{r[0]}.jpg" for r in raw])
lines = ["ens_v11 · 원래 Test 라벨 81장 (Test 를 여러 번 본 뒤 만든 모델의 참고 점수) · mAP50-95 / mAP50"] + c.classes(O, [(r[4], r[5]) for r in raw])
(ROOT / "reports/test_v11.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
