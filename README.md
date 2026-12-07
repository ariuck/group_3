# 조각김치 이물검출

AI Campus · Group 3

조각김치 이미지에서 이물을 찾는 객체검출 모델(`ai/`)과, 그 모델을 서비스로 연결하는 웹 API(`drf/`)를 함께 관리하는 저장소입니다.

| 폴더 | 내용 | 상태 |
|---|---|---|
| [`ai/`](ai/README.md) | 라벨링 도구·900장 전수 검수(교과 7) · YOLO11 학습·평가·웹 시연(교과 8) · 발표자료 | 교과 7·8 종료 (2026-10-21) · 발표 완료 (2026-10-22) |
| [`drf/`](drf/) | Django REST Framework 웹 API — 운영 DB(`accounts` · `inspections`, DB 설계 v1.1) · Data Mart · 관리자 대시보드 · `kimchi` · `ai_gateway` 앱 | STEP 08 · 09 완료 · 진행 중 ([설계 산출물](docs/README.md)) |

- 교과 7·8 종료 시점의 저장소 전체는 태그 [`subject7-8-final`](https://github.com/ariuck/group_3/tree/subject7-8-final)에 보존되어 있습니다.
- 폴더마다 자기 가상환경(`.venv`)과 `requirements.txt`를 둡니다. 실행 방법은 각 폴더의 README를 따릅니다.
- 원본 사진·영상은 Git에 올리지 않습니다 (맨 위 `.gitignore`가 저장소 전체에 적용).

```text
group_3/
├── ai/
│   ├── subject7/   라벨링 도구 · 검수 · 최종 라벨
│   └── subject8/   객체검출 학습·평가 · 웹 시연 · 발표자료(presentation/)
└── drf/            Django REST Framework 웹 API
```
