# `tests/test_fusion.py`

> 가중치 평균이 잘못된 조합을 막는지, WBF 가 박스와 신뢰도를 맞게 합치는지 검사합니다.

[코드 보기](../../tests/test_fusion.py) · [문서 목차](../README.md)

`subject8/`에서 실행합니다. 실제 사진·Weight 는 열지 않고 작은 가짜 모델을 씁니다 (`torch` 필요).

```bash
python -m unittest discover -s tests -p 'test_fusion.py' -v
```

- 평균값 · 반정밀도 저장 · 재료 기록, 시작 Weight 가 다를 때 · COCO 시작 · 구조가 다를 때 · 덮어쓰기 거부
- 겹친 박스의 가중 평균, 일부 모델만 찾은 박스의 신뢰도, 다른 Class 유지, 빈 예측, 최대 박스 수
- 뒤집은 사진의 박스를 되돌리면 원래 자리 (numpy · torch), 입력을 바꾸지 않음
