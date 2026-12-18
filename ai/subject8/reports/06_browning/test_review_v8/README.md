# Test 갈변 검수 기록 (kimchi_v8)

Test 81장의 갈변 라벨을 사람이 다시 본 기록이다. 모델 예측은 쓰지 않았다. 사진은 회사 자료라 Git에 없다.

| 파일 | 내용 |
|---|---|
| `team_memo.txt` | 팀원들이 사진을 보고 갈변이 있는 칸(A1~L7)을 적은 메모 원본 |
| `review_guide.txt` | 메모를 보고 상자를 그린 확인용 사진(바탕화면 `Test_검수/확인용_갈변박스`)의 안내문. 위치를 못 찾은 칸과 메모가 없는 사진 목록이 있다 |
| `own_memo.txt` | 바탕화면 검수 폴더의 메모장 (지혜성 메모 T26~T35 등) |
| `first_review_guide.txt` · `review_sheet_template.csv` | 처음 검수 때 쓴 안내문과 빈 검수표 |
| `test_boxes_decision.csv` | 그린 상자 313곳 전체와 판정. 빨강 223곳 `넣음`, 파랑(애매) 90곳 `뺌 (애매)` |

## 흐름

1. 팀원 메모(`team_memo.txt`) → 칸 안에서 갈변 위치를 찾아 상자 초안 313곳 (`manifests/label_changes_v7_test_draft.csv`)
2. 사람 판정 (2026-12-18): 빨강은 모두 넣고, 파랑은 "이상한 게 많아서" 모두 뺌
3. 확정 목록 `manifests/label_changes_v8_test.csv` (223곳) → `scripts/42_build_kimchi_v8_test.py` → `data/yolo_v8` Test
4. 결과: Test 갈변 6 → 229개, 바뀐 사진 66장. 바뀐 라벨 파일 `data/label_fixes/kimchi_v8/test/`

## 남은 확인

- 메모가 없던 T01~03 · T11 · T12 · T15: 누군가 보고 "갈변 없음"이라고 한 것인지 확인 필요
- 위치를 못 찾은 칸(`review_guide.txt` 아래쪽 목록)은 갈변 없이 두었다
- T14-1: 플라스틱 상자 가장자리와 살짝 겹침 (빨강이라 넣음)
