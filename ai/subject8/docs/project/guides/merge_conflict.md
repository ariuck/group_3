# 충돌(conflict) 해결 방법

## 왜 자주 나나

여러 명이 같은 파일의 **맨 끝에 줄을 추가**하기 때문이다. Git 은 같은 자리에 다른 줄이 들어오면 어느 쪽이 맞는지 정하지 못한다.
결과가 사라진 것은 아니다. 거의 항상 **양쪽 줄을 모두 남기면** 된다. 빈 줄을 미리 넣어 두어도 해결되지 않는다.

| 파일 | 왜 | 푸는 법 |
|---|---|---|
| `reports/06_browning/*_metrics.csv` | 모두가 결과 행을 추가 | 아래 스크립트 |
| `scripts/22_train_v6.py` | 모두가 실험 등록을 추가 | 손으로, 양쪽 모두 남기기 |
| `reports/06_browning/v6_results_summary.md` | 자동 생성 파일 | 한쪽을 고른 뒤 `scripts/28_summarize_v6.py` 로 다시 만들기 |

## 푸는 순서

학습이 돌고 있을 때는 하지 않는다 (코드가 바뀐다). 저장소 맨 위 폴더에서:

```bash
git status                  # 내 변경을 먼저 commit 해 둔다
git fetch origin
git merge origin/main       # CONFLICT 가 나오면 아래로
python3 ai/subject8/scripts/32_merge_results_csv.py   # 결과 CSV 는 이걸로 끝 (git add 까지 한다)
```

스크립트가 "직접 풀 파일" 에 `22_train_v6.py` 를 보여 주면 편집기로 연다.

1. `<<<<<<< HEAD` 와 `=======` 사이는 내 것, `=======` 와 `>>>>>>>` 사이는 main 것이다.
2. 실험 등록(`RUNS[...]`) · `import` 는 **둘 다 남기고** 표시 줄 3개만 지운다.
3. 같은 함수를 양쪽이 고쳤으면 두 변경이 모두 들어가게 합친다. 모르겠으면 고친 사람에게 묻는다.
4. 확인한 뒤 올린다.

```bash
ai/subject8/.venv/bin/python ai/subject8/scripts/22_train_v6.py --help   # 오류 없이 실험 번호가 모두 보이는지
git add ai/subject8/scripts/22_train_v6.py
git commit
git push
```

잘못했으면 commit 전에 `git merge --abort` 로 처음 상태로 돌아간다.

## 하지 말 것

- 결과 CSV 에서 **한쪽만 고르기** (Accept Current / Accept Incoming). 다른 사람 결과가 사라진다.
- 스크립트가 "같은 실험에 다른 값이 있습니다" 로 멈췄을 때 아무 값이나 고르기. 담당자끼리 확인한다.
- `git push --force`.

## 덜 나게 하려면

- 하루 한 번, 그리고 **PR 을 올리기 직전에** main 을 내 브랜치로 합친다.
- PR 은 작게 올리고 한 명씩 차례로 merge 한다. 하나가 들어가면 다음 사람이 main 을 다시 받는다.
- (제안, 팀 합의 필요) 결과를 **실험마다 파일 하나**로 저장하고 합친 표는 스크립트로 만든다. 서로 다른 파일이라 충돌이 나지 않는다.
  구글 시트는 보기용으로 쓴다. 손으로 옮긴 숫자는 원본으로 삼지 않는다.
