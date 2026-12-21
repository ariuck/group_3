# `tests/test_ensemble.py`

> 검출기의 갈변 전담 모델 교체가 박스를 원래 자리에 돌려놓고 갈변만 바꾸는지 검사합니다.

[코드 보기](../../tests/test_ensemble.py) · [문서 목차](../README.md)

`subject8/`에서 실행합니다. 실제 사진·Weight 는 열지 않고 가짜 모델을 씁니다 (`torch` 필요).

```bash
python -m unittest discover -s tests -p 'test_ensemble.py' -v
```

- 조각 자리: 4848×2704 는 4×2, 모든 픽셀을 덮음, 조각보다 작은 사진
- 여러 조각에 걸친 물체는 박스 하나로 합쳐 원본 좌표로, 전담 Class 가 아닌 박스는 버림
- 아무것도 못 찾았을 때, 전담 Class 만 교체
