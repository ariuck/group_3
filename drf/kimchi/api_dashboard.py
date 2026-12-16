"""관리자 대시보드 API (API 명세서 v1.1 · 06 관리자 대시보드 D-01 ~ D-08, FR-13 ~ FR-16).

- 권한: 관리자(is_staff) 전용 · JWT 인증 (Authorization: Bearer <access>, 화면은 api.js apiFetch)
- D-02 는 스냅샷이 없으면 200 + id null (화면: "마지막 생성: 없음")
- D-03 ~ D-07 은 마지막 MartSnapshot 의 Mart 파일을 읽는다. 스냅샷이 없으면 404 NO_SNAPSHOT
- 시험용 장치(TEST-CAM*)는 Mart · D-08 에서 빠진다
- D-08 은 운영 DB(InspectionJob)를 직접 조회한다
- 기간 ?from=YYYY-MM-DD&to=YYYY-MM-DD 는 KST 날짜, 생략하면 전체
- 교대 ?shift=OFF_SHIFT|DAY|NIGHT 는 D-03 ~ D-06 에 같은 뜻으로 적용된다
  (mart_model 은 교대 열이 없어 기간만 적용 · 응답의 shift_applied 로 알린다)
- 분모 0 비율은 null (화면에서 N/A)
"""
import re
from datetime import datetime, time, timedelta

import pandas as pd
from django.core.paginator import Paginator
from django.db.models import Exists, OuterRef
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .lakehouse import MartValidationError, parse_date, read_mart, refresh_marts
from .models import InspectionJob, MartSnapshot
from .permissions import IsAdminStaff
from .shifts import KST, SHIFT_ORDER, TEST_DEVICE_PREFIX, kst_date_shift


def _rate(num, den):
    return None if not den else round(num / den * 100, 1)


def _error_code(msg):
    m = re.match(r"\s*([A-Z][A-Z0-9_]*)", msg or "")
    return m.group(1) if m else None


def _error(code, message, http=status.HTTP_400_BAD_REQUEST):
    return Response({"code": code, "message": message}, status=http)


def _snapshot_info(s: MartSnapshot):
    return {
        "id": s.id,
        "generated_at": s.generated_at,
        "source_count": s.source_count,
        "output_dir": s.output_dir,
        "range": s.summary.get("range"),
        "rows": s.summary.get("rows"),
    }


class DashboardAPIView(APIView):
    permission_classes = [IsAdminStaff]

    def date_range(self, request):
        try:
            d_from = parse_date(request.query_params.get("from"))
            d_to = parse_date(request.query_params.get("to"))
        except ValueError:
            return None, None, _error("INVALID_DATE", "날짜는 YYYY-MM-DD 형식이어야 합니다.")
        if d_from and d_to and d_from > d_to:
            return None, None, _error("INVALID_RANGE", "시작일이 종료일보다 늦습니다.")
        return d_from, d_to, None

    @staticmethod
    def shift_param(request):
        shift = request.query_params.get("shift") or None
        if shift and shift not in SHIFT_ORDER:
            return None, _error("INVALID_SHIFT", "shift 는 OFF_SHIFT · DAY · NIGHT 중 하나여야 합니다.")
        return shift, None

    @staticmethod
    def filter_dates(df, d_from, d_to):
        if len(df) == 0:
            return df
        if d_from:
            df = df[df["date"] >= d_from]
        if d_to:
            df = df[df["date"] <= d_to]
        return df


class MartViewMixin(DashboardAPIView):
    """D-03 ~ D-07 공통: 스냅샷 확인 → 기간 · 교대 필터 → self.build(df, request)."""

    mart_name = ""
    has_shift = True   # Mart 에 shift 열이 있으면 ?shift= 로 거른다 (mart_model 만 없음)

    def get(self, request):
        snapshot = MartSnapshot.objects.order_by("-generated_at", "-id").first()
        if snapshot is None:
            return _error("NO_SNAPSHOT", "아직 Data Mart 가 없습니다. 먼저 [데이터 갱신]을 실행하세요.",
                          status.HTTP_404_NOT_FOUND)
        d_from, d_to, err = self.date_range(request)
        if err:
            return err
        shift, err = self.shift_param(request)
        if err:
            return err
        df = self.filter_dates(read_mart(snapshot, self.mart_name), d_from, d_to)
        shift_applied = bool(shift) and self.has_shift
        if shift_applied and len(df):
            df = df[df["shift"] == shift]
        self.snapshot, self.d_from, self.d_to, self.shift = snapshot, d_from, d_to, shift
        body = self.build(df, request)
        body["snapshot"] = {"id": snapshot.id, "generated_at": snapshot.generated_at}
        body["from"], body["to"] = d_from, d_to
        body["shift"], body["shift_applied"] = shift, shift_applied
        return Response(body)

    def build(self, df, request):  # pragma: no cover - 하위 클래스가 구현
        raise NotImplementedError


class MartRefreshView(DashboardAPIView):
    """D-01 POST /api/v1/marts/refresh/ — Bronze → Silver → Gold, MartSnapshot 1줄."""

    def post(self, request):
        try:
            snapshot = refresh_marts()
        except MartValidationError as e:
            return _error("MART_VALIDATION_FAILED", str(e), status.HTTP_500_INTERNAL_SERVER_ERROR)
        body = _snapshot_info(snapshot)
        body["totals"] = snapshot.summary.get("totals")
        body["elapsed_ms"] = snapshot.summary.get("elapsed_ms")
        return Response(body, status=status.HTTP_201_CREATED)


class MartLatestView(DashboardAPIView):
    """D-02 GET /api/v1/marts/latest/ — 마지막 생성 정보."""

    def get(self, request):
        snapshot = MartSnapshot.objects.order_by("-generated_at", "-id").first()
        if snapshot is None:
            return Response({"id": None, "generated_at": None, "source_count": 0, "output_dir": None,
                             "range": None, "rows": None})
        return Response(_snapshot_info(snapshot))


class SummaryView(MartViewMixin):
    """D-03 GET /api/v1/dashboard/summary/?from=&to=&shift= — 품질 요약: 불량률 · 판정보류율 · 실패율 · AI 응답 · 검토 정정률 · NG 조치율."""

    mart_name = "mart_shift"

    def build(self, df, request):
        shift = self.shift   # df 는 MartViewMixin 이 이미 교대로 걸렀다. 아래 part() 의 다른 Mart 에도 같은 교대를 건다
        s = {c: int(df[c].sum()) if len(df) else 0 for c in
             ["ok_count", "ng_count", "unknown_count", "total_count", "finished_job_count", "failed_job_count"]}

        def part(name, columns, by_shift=True):
            # 기간 · 교대 필터에 쓰는 date · shift 와 계산에 쓰는 열만 읽는다 (silver_events 는 19열 중 5열)
            cols = ["date", "shift", *columns] if by_shift else ["date", *columns]
            d = self.filter_dates(read_mart(self.snapshot, name, columns=cols), self.d_from, self.d_to)
            return d[d["shift"] == shift] if (shift and by_shift and len(d)) else d

        defects = part("mart_defect_type", ["detection_count"])
        models = part("mart_model", ["ai_http_count", "sum_ai_http_ms"], by_shift=False)   # mart_model 은 교대 없음 → 기간만
        ev = part("silver_events", ["decision", "final_decision", "action_type"])
        http_n = int(models["ai_http_count"].sum()) if len(models) else 0
        reviewed = ev[ev["final_decision"].notna()] if len(ev) else ev
        ng_ev = ev[ev["decision"] == "NG"] if len(ev) else ev
        return {
            "total": s["total_count"],                                        # KPI-01
            "ok": s["ok_count"],                                              # KPI-02
            "ng": s["ng_count"],                                              # KPI-03
            "unknown": s["unknown_count"],                                    # KPI-04 판정보류 수
            "ng_rate_pct": _rate(s["ng_count"], s["ok_count"] + s["ng_count"]),  # KPI-05
            "unknown_rate_pct": _rate(s["unknown_count"], s["total_count"]),     # KPI-06
            "finished_job_count": s["finished_job_count"],
            "failed_job_count": s["failed_job_count"],
            "job_fail_rate_pct": _rate(s["failed_job_count"], s["finished_job_count"]),  # KPI-07
            "avg_ai_http_ms": round(float(models["sum_ai_http_ms"].sum()) / http_n, 1) if http_n else None,  # KPI-08
            "confirmed_defect_count": int(defects["detection_count"].sum()) if len(defects) else 0,
            "reviewed_count": len(reviewed),
            "review_correction_rate_pct": _rate(                                       # KPI-11
                int((reviewed["final_decision"] != reviewed["decision"]).sum()) if len(reviewed) else 0,
                len(reviewed)),
            "ng_action_rate_pct": _rate(                                               # KPI-12
                int(ng_ev["action_type"].notna().sum()) if len(ng_ev) else 0, len(ng_ev)),
        }


class ShiftsView(MartViewMixin):
    """D-04 GET /api/v1/dashboard/shifts/?from=&to=&shift= — 날짜 × 교대별 OK / NG / UNKNOWN."""

    mart_name = "mart_shift"

    def build(self, df, request):
        rows = [
            {"date": r.date, "shift": r.shift, "ok": int(r.ok_count), "ng": int(r.ng_count),
             "unknown": int(r.unknown_count), "total": int(r.total_count),
             "ng_rate_pct": None if pd.isna(r.ng_rate_pct) else float(r.ng_rate_pct),
             "failed_job_count": int(r.failed_job_count)}
            for r in df.itertuples()
        ]
        by_shift = []
        for sh in SHIFT_ORDER:
            part = df[df["shift"] == sh] if len(df) else df
            ok, ng, unk = (int(part[c].sum()) if len(part) else 0 for c in ("ok_count", "ng_count", "unknown_count"))
            by_shift.append({"shift": sh, "ok": ok, "ng": ng, "unknown": unk, "total": ok + ng + unk,
                             "ng_rate_pct": _rate(ng, ok + ng)})
        return {"rows": rows, "by_shift": by_shift}


class DefectTypesView(MartViewMixin):
    """D-05 GET /api/v1/dashboard/defect-types/?from=&to=&shift= — 클래스별 확정 이물 수 (많은 순)."""

    mart_name = "mart_defect_type"

    def build(self, df, request):
        if len(df) == 0:
            return {"items": [], "total": 0}
        g = (df.groupby(["class_id", "class_name", "class_label_ko"], as_index=False)["detection_count"].sum()
             .sort_values(["detection_count", "class_id"], ascending=[False, True]))
        items = [{"class_id": int(r.class_id), "class_name": r.class_name, "class_label_ko": r.class_label_ko,
                  "count": int(r.detection_count)} for r in g.itertuples()]
        return {"items": items, "total": int(g["detection_count"].sum())}


class DevicesView(MartViewMixin):
    """D-06 GET /api/v1/dashboard/devices/?from=&to=&shift= — 장치별 검사 · 판정보류 수 (장치는 Job 기준)."""

    mart_name = "mart_device"

    def build(self, df, request):
        if len(df) == 0:
            return {"items": []}
        g = df.groupby(["device_id", "line_name"], as_index=False)[["total_count", "ng_count", "unknown_count"]].sum()
        items = [{"device_id": r.device_id, "line_name": r.line_name, "total": int(r.total_count),
                  "ng": int(r.ng_count), "unknown": int(r.unknown_count),
                  "unknown_rate_pct": _rate(r.unknown_count, r.total_count)} for r in g.itertuples()]
        return {"items": items}


class ModelsView(MartViewMixin):
    """D-07 GET /api/v1/dashboard/models/?from=&to= (교대 없음 · shift_applied=false) — 모델 버전별 추론 수 · 평균 ai_http (가중 평균)."""

    mart_name = "mart_model"
    has_shift = False

    def build(self, df, request):
        if len(df) == 0:
            return {"items": []}
        g = df.groupby(["model_key", "model_version"], as_index=False)[
            ["event_count", "sum_ai_http_ms", "ai_http_count", "sum_inference_ms", "inference_count"]].sum()
        items = [{
            "model_key": r.model_key, "model_version": r.model_version, "event_count": int(r.event_count),
            "avg_ai_http_ms": None if not r.ai_http_count else round(r.sum_ai_http_ms / r.ai_http_count, 1),
            "avg_inference_ms": None if not r.inference_count else round(r.sum_inference_ms / r.inference_count, 1),
        } for r in g.itertuples()]
        return {"items": items}


class FailuresView(DashboardAPIView):
    """D-08 GET /api/v1/dashboard/failures/?from=&to=&page=&page_size= — FAILED Job 목록 (최근 순)."""

    def get(self, request):
        d_from, d_to, err = self.date_range(request)
        if err:
            return err
        qs = (
            InspectionJob.objects.filter(status=InspectionJob.Status.FAILED)
            .exclude(device__device_id__startswith=TEST_DEVICE_PREFIX)
            .select_related("device")
            .annotate(retried=Exists(InspectionJob.objects.filter(retry_of=OuterRef("pk"))))
        )
        if d_from:
            qs = qs.filter(created_at__gte=datetime.combine(d_from, time.min, tzinfo=KST))
        if d_to:
            qs = qs.filter(created_at__lt=datetime.combine(d_to + timedelta(days=1), time.min, tzinfo=KST))
        qs = qs.order_by("-created_at", "-id")
        try:
            page_size = min(max(int(request.query_params.get("page_size", 20)), 1), 100)
            page_no = max(int(request.query_params.get("page", 1)), 1)
        except ValueError:
            return _error("INVALID_PAGE", "page · page_size 는 숫자여야 합니다.")
        page = Paginator(qs, page_size).get_page(page_no)
        items = []
        for j in page.object_list:
            msg = j.error_message or ""
            d, sh = kst_date_shift(j.created_at)
            items.append({
                "job_id": j.id, "created_at": j.created_at, "date": d, "shift": sh,
                "device_id": j.device.device_id, "line_name": j.device.line_name,
                "error_code": _error_code(msg),  # 규칙: error_message 앞의 대문자 코드 (AI_TIMEOUT ...)
                "error_message": msg, "request_id": j.request_id,
                "retried": j.retried,
            })
        return Response({"count": page.paginator.count,
                         "open_count": qs.filter(retried=False).count(),   # 아직 재시도하지 않은 실패 = 확인할 일
                         "page": page.number, "page_size": page_size, "num_pages": page.paginator.num_pages,
                         "items": items})
