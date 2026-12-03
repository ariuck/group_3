# 05. KPI 정의서

> **프로젝트명:** 배추 이물검출 AI 서빙 및 품질 분석 시스템  
> **문서 버전:** DB 설계 기준선 v1.0 (v0.6 반영 확정)  
> **작성일:** 2026-12-03

---

## 1. 핵심 KPI 목록 및 계산식

| KPI ID | 지표명 | 계산 방법 (분자 / 분모) | 단위 | 필요한 원본 데이터 | 활용 Mart / 화면 |
| --- | --- | --- | :---: | --- | --- |
| KPI-01 | 전체 검사 결과 수 | `COUNT(InferenceEvent.event_id)` (날짜·교대별 집계 가능) | 건 | `InferenceEvent.event_id`, `captured_at` | `mart_shift` / 대시보드·인수인계 |
| KPI-02 | 정상 판정 수 (OK) | `COUNT(decision = 'OK')` | 건 | `InferenceEvent.decision`, `captured_at` | `mart_shift` / 교대별 차트 |
| KPI-03 | 불량 판정 수 (NG) | `COUNT(decision = 'NG')` | 건 | `InferenceEvent.decision`, `captured_at` | `mart_shift` / 교대별 차트 |
| KPI-04 | 판정불가 수 (UNKNOWN) | `COUNT(decision = 'UNKNOWN')` | 건 | `InferenceEvent.decision`, `captured_at` | `mart_shift` / 교대별 차트 |
| KPI-05 | 불량 판정률 | `NG ÷ (OK + NG) × 100` | % | `InferenceEvent.decision` | `mart_shift` / 대시보드·인수인계 |
| KPI-06 | 판정불가율 | `UNKNOWN ÷ 전체 Event × 100` | % | `InferenceEvent.decision` | `mart_shift` / 대시보드 카드 |
| KPI-07 | 작업 실패율 | `FAILED Job ÷ 종료된 Job(SUCCESS + FAILED) × 100` (**분자·분모 모두 `Job.created_at` KST 기준**) | % | `InspectionJob.status`, `device_id`, `created_at` | `MartSnapshot` / 장애·인수인계 |
| KPI-08 | 평균 AI 응답시간 (`ai_http`) | `AVG(durations_ms->>'ai_http')` (`SUCCESS` Job 기준, **Edge 직접 전송 건 제외**) | ms | `InspectionJob.durations_ms` | `mart_model` / 성능 카드 |
| KPI-09 | 총 확정 이물 검출 수 | `COUNT(DetectionResult.id)` (`is_defect = TRUE AND is_enabled = TRUE` **AND** `confidence >= 0.50`) | 개 | `DetectionResult`, `DetectionClass` | `mart_defect_type` / 인수인계 |
| KPI-10 | 이물 유형별 확정 검출 수 | `COUNT(DetectionResult.id)` (`GROUP BY date, shift, class_id`, `is_defect = TRUE AND is_enabled = TRUE` **AND** `confidence >= 0.50`) | 개 | `DetectionResult`, `DetectionClass`, `captured_at` | `mart_defect_type` / 이물 차트 |
| KPI-11 | 장치별 검사 · 판정불가 수 | 장치별 `Event` 수 및 `UNKNOWN` 수 집계 (`GROUP BY date, shift, device_id`) | 건 | `InferenceEvent.device_id`, `decision`, `captured_at` | `mart_device` / 장치 차트 |
| KPI-12 | 모델별 추론 수 · 응답시간 | 모델 버전별 전체 `Event` 수 + **Job 경유 건(`job_id IS NOT NULL`)의 `ai_http` 평균** | 건 / ms | `InferenceEvent.ai_model_id`, `InspectionJob.durations_ms` | `mart_model` / 모델 차트 |

---

## 2. KPI 해석 및 계산 시 반드시 지켜야 할 규칙

1. **교대·날짜 집계 기준 시각 (`captured_at` / `Job.created_at` KST):**
   - **검사 결과(`InferenceEvent`)**의 날짜(`date`) 및 교대(`shift`: `DAY` 08~16 / `NIGHT` 16~24 / `OFF_SHIFT` 00~08) 집계는 **실제 촬영시각(`captured_at`, NOT NULL)을 한국시간(KST, `Asia/Seoul`)으로 변환한 시각**을 기준으로 한다.
   - **작업 실패율(`KPI-07`, `InspectionJob`)**은 분자(`FAILED`)와 분모(`SUCCESS + FAILED`) **모두 `InspectionJob.created_at`(KST)**을 기준으로 교대·날짜를 분류하여 경계 시각 불일치를 방지한다.
   - 일별 통계가 필요할 때는 `mart_shift`를 `date` 기준으로 합산하여 산출한다.
2. **분모가 0인 비율 처리:**
   - `OK + NG = 0`, `전체 Event = 0`, `종료된 Job = 0`일 때 비율 지표는 `0%`가 아니라 **`N/A` (계산 불가)**로 표시한다.
3. **불량 판정률의 분모 기준:**
   - `UNKNOWN`은 정상/불량이 확정되지 않은 건이므로, **불량 판정률 분모는 `(OK + NG)`**로 계산하고 `UNKNOWN`은 별도 지표인 **판정불가율(`UNKNOWN ÷ 전체 Event`)**로 관리한다.
4. **확정 이물 집계 범위 (`KPI-09`, `KPI-10`):**
   - `DetectionResult`에는 `confidence >= 0.25` 검출이 모두 저장되지만, **`0.25 <= conf < 0.50`은 `UNKNOWN` 재검토용 경계 후보**이므로 확정 이물 수(`KPI-09`, `KPI-10`) 집계에서 제외한다.
   - 오직 `DetectionClass.is_defect = TRUE AND is_enabled = TRUE`이면서 `confidence >= 0.50`인 확정 이물(`Class 0~3, 5, 6`)만 집계한다. (미사용 `Class 4` 검출 시 `UNKNOWN` 처리되며 확정 이물 집계 제외)
5. **불량 판정 건수 vs 검출 이물 개수 구분:**
   - 이미지 1장(검사 1건)에서 확정 이물이 3개 검출되었을 때:
     - `KPI-03 (불량 판정 수)` = **1건**
     - `KPI-09 (총 확정 이물 검출 수)` = **3개**
   - 두 지표의 단위(`건` vs `개`)와 의미를 절대 혼용하지 않는다.
6. **Edge 직접 전송 건(`job_id IS NULL`)의 응답시간 통계 제외 (`KPI-08`, `KPI-12`):**
   - `ai_http`는 Django가 FastAPI를 호출할 때 `InspectionJob.durations_ms`에 기록된다.
   - Jetson 등 Edge 장치가 `InspectionJob` 없이 추론 결과를 직접 전송한 `InferenceEvent`(`job_id IS NULL`)는 `ai_http` 값이 없으므로 **응답시간 평균 집계에서 자동 제외**된다. (대시보드에 *"Job 경유 건 기준"* 표기 필수)
   - Edge를 포함한 전체 모델의 순수 추론 속도 비교가 필요할 경우 `InferenceEvent.details->>'inference_ms'`를 별도 지표로 집계한다.
7. **OK 비율 ≠ AI 모델 정확도(Accuracy):**
   - `OK` 비율이 높다는 것은 "이물이 적게 검출되었다"는 뜻이지 모델의 정확도가 높다는 뜻이 아니다. 모델 정확도(Precision / Recall / mAP)는 별도 정답 라벨(Ground Truth)과 비교하여 평가한다.
