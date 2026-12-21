# `tests/test_online_synth.py`

> 학습 중 즉석 합성이 반점 · 이물을 사진 안에 붙이고 박스를 맞게 더하는지 검사합니다.

[코드 보기](../../tests/test_online_synth.py) · [문서 목차](../README.md)

`subject8/`에서 실행합니다. 실제 사진은 열지 않고 가짜 배추 사진 · 가짜 반점 · 가짜 이물을 씁니다.

```bash
python -m unittest discover -s tests -p 'test_online_synth.py' -v
```

- 반점 3개 · 이물 2개가 붙고 박스가 사진 안에 있음
- 원본 사진 배열을 바꾸지 않음 (mosaic 버퍼 보호)
- 정상 김치 사진 · 배추 없는 G17 · 갈변이 있는 사진은 그대로
- 확률 0 이면 그대로
