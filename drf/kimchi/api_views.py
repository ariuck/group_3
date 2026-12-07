"""REST API v1 뷰 (Figma 12_API명세서_전체판 v1.1 — 26개 엔드포인트, 세션+CSRF 인증)."""

from collections import defaultdict
from datetime import date
from pathlib import Path

from django.conf import settings
from django.contrib.auth import login, logout
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .marts import build_marts, shift_of, write_marts
from .models import (
    Device,
    HandoverNote,
    InferenceEvent,
    InspectionJob,
    MartSnapshot,
    User,
)
from .pagination import StandardPagination
from .permissions import IsAdminStaff, accessible_device_ids, error_response, has_device_access
from .serializers import (
    DeviceSerializer,
    EventReviewSerializer,
    HandoverNoteSerializer,
    HandoverNoteWriteSerializer,
    InferenceEventSerializer,
    InspectionCreateSerializer,
    InspectionJobSerializer,
    LoginSerializer,
    MartSnapshotSerializer,
    NGActionSerializer,
    SignupSerializer,
    UserMeSerializer,
)
from .services import build_handover_report, execute_inspection


def _parse_iso_date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _filter_date_range(rows, from_date, to_date, shift=None):
    out = []
    for row in rows:
        d = row["date"]
        if from_date and d < from_date:
            continue
        if to_date and d > to_date:
            continue
        if shift and row.get("shift") != shift:
            continue
        out.append(row)
    return out


def _serialize_dates(rows):
    return [
        {**r, "date": r["date"].isoformat() if hasattr(r["date"], "isoformat") else r["date"]}
        for r in rows
    ]


# ── 03. 인증 (A-01 · A-02 · A-05 · A-06) ──────────────────────
class SignupView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = SignupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(
            {
                "id": user.id,
                "username": user.username,
                "approval_status": user.approval_status,
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        username = serializer.validated_data["username"]
        password = serializer.validated_data["password"]

        user = User.objects.filter(username=username).first()
        if user is None or not user.check_password(password):
            return error_response(
                "INVALID_CREDENTIALS",
                "아이디 또는 비밀번호가 올바르지 않습니다.",
                status.HTTP_401_UNAUTHORIZED,
            )
        if user.approval_status == User.ApprovalStatus.PENDING:
            return error_response(
                "PENDING",
                "관리자 승인 후 로그인할 수 있습니다.",
                status.HTTP_403_FORBIDDEN,
            )
        if user.approval_status == User.ApprovalStatus.REJECTED:
            return error_response(
                "REJECTED",
                "가입 신청이 반려되었습니다.",
                status.HTTP_403_FORBIDDEN,
            )
        if not user.is_active:
            return error_response(
                "INACTIVE",
                "비활성화된 계정입니다.",
                status.HTTP_403_FORBIDDEN,
            )

        login(request, user)
        return Response(UserMeSerializer(user).data, status=status.HTTP_200_OK)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserMeSerializer(request.user).data)


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ── 04. 라인 · 검사 (L-01~03 · I-01~03 · I-05 · I-06) ──────────
class LineListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        allowed_ids = accessible_device_ids(request.user)
        qs = Device.objects.filter(id__in=allowed_ids).order_by("id")
        return Response(DeviceSerializer(qs, many=True).data)


class LineStartView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        device = get_object_or_404(Device, pk=pk)
        if not has_device_access(request.user, device.id):
            return error_response(
                "NOT_ASSIGNED_LINE",
                "담당 라인이 아닙니다.",
                status.HTTP_403_FORBIDDEN,
            )
        if not device.is_active:
            return error_response(
                "LINE_DISABLED",
                "사용 중지된 라인입니다.",
                status.HTTP_400_BAD_REQUEST,
            )
        if device.is_running:
            return error_response(
                "LINE_ALREADY_RUNNING",
                "이미 운전 중인 라인입니다.",
                status.HTTP_409_CONFLICT,
            )
        device.is_running = True
        device.save(update_fields=["is_running"])
        return Response(DeviceSerializer(device).data, status=status.HTTP_200_OK)


class LineStopView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        device = get_object_or_404(Device, pk=pk)
        if not has_device_access(request.user, device.id):
            return error_response(
                "NOT_ASSIGNED_LINE",
                "담당 라인이 아닙니다.",
                status.HTTP_403_FORBIDDEN,
            )
        device.is_running = False
        device.save(update_fields=["is_running"])
        return Response(DeviceSerializer(device).data, status=status.HTTP_200_OK)


class InspectionCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = InspectionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        v = serializer.validated_data

        device = Device.objects.filter(device_id=v["device_id"]).first()
        if device is None:
            return error_response(
                "DEVICE_NOT_FOUND",
                "존재하지 않는 장치입니다.",
                status.HTTP_404_NOT_FOUND,
            )
        if not has_device_access(request.user, device.id):
            return error_response(
                "NOT_ASSIGNED_LINE",
                "담당 라인이 아닙니다.",
                status.HTTP_403_FORBIDDEN,
            )
        if not device.is_active:
            return error_response(
                "LINE_DISABLED",
                "사용 중지된 라인입니다.",
                status.HTTP_400_BAD_REQUEST,
            )

        job, event = execute_inspection(
            device=device,
            input_ref=v["input_ref"],
            user=request.user,
            raw_detections=v.get("detections"),
            details=v.get("details"),
            ai_http_ms=v.get("ai_http_ms"),
            simulate_error=v.get("simulate_error") or None,
        )
        return Response(
            {
                "job_id": str(job.id),
                "status": job.status,
                "error_message": job.error_message,
                "event": InferenceEventSerializer(event).data if event else None,
            },
            status=status.HTTP_201_CREATED,
        )


class EventListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        allowed_ids = accessible_device_ids(request.user)
        qs = (
            InferenceEvent.objects.select_related(
                "job__device", "ai_model", "decision_rule", "reviewed_by", "action_by"
            )
            .prefetch_related("detections__detection_class")
            .filter(job__device_id__in=allowed_ids)
            .annotate(eff_decision=Coalesce("final_decision", "decision"))
            .order_by("-captured_at", "-id")
        )

        line = request.query_params.get("line")
        if line:
            qs = qs.filter(job__device__line_name=line)

        decision = request.query_params.get("decision")
        if decision:
            qs = qs.filter(eff_decision=decision)

        target_date = _parse_iso_date(request.query_params.get("date"))
        target_shift = request.query_params.get("shift")
        if target_date or target_shift:
            filtered = []
            for ev in qs:
                d, s = shift_of(ev.captured_at)
                if target_date and d != target_date:
                    continue
                if target_shift and s != target_shift:
                    continue
                filtered.append(ev)
            qs = filtered

        paginator = StandardPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        return paginator.get_paginated_response(InferenceEventSerializer(page, many=True).data)


class EventDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, event_id):
        ev = get_object_or_404(
            InferenceEvent.objects.select_related(
                "job__device", "ai_model", "decision_rule", "reviewed_by", "action_by"
            ).prefetch_related("detections__detection_class"),
            event_id=event_id,
        )
        if not has_device_access(request.user, ev.job.device_id):
            return error_response(
                "NOT_ASSIGNED_LINE",
                "담당 라인이 아닙니다.",
                status.HTTP_403_FORBIDDEN,
            )
        return Response(InferenceEventSerializer(ev).data)


class JobDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, job_id):
        job = get_object_or_404(
            InspectionJob.objects.select_related("device", "user", "event"),
            id=job_id,
        )
        if not has_device_access(request.user, job.device_id):
            return error_response(
                "NOT_ASSIGNED_LINE",
                "담당 라인이 아닙니다.",
                status.HTTP_403_FORBIDDEN,
            )
        return Response(InspectionJobSerializer(job).data)


class EventActionView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        ev = get_object_or_404(
            InferenceEvent.objects.select_related("job__device", "ai_model", "decision_rule"),
            pk=pk,
        )
        if not has_device_access(request.user, ev.job.device_id):
            return error_response(
                "NOT_ASSIGNED_LINE",
                "담당 라인이 아닙니다.",
                status.HTTP_403_FORBIDDEN,
            )
        effective = ev.final_decision or ev.decision
        if effective != InferenceEvent.Decision.NG:
            return error_response(
                "NOT_NG_EVENT",
                "NG 판정 결과에만 조치를 기록할 수 있습니다.",
                status.HTTP_400_BAD_REQUEST,
            )
        serializer = NGActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ev.action_type = serializer.validated_data["action_type"]
        ev.action_by = request.user
        ev.action_at = timezone.now()
        ev.save(update_fields=["action_type", "action_by", "action_at"])
        return Response(InferenceEventSerializer(ev).data, status=status.HTTP_200_OK)


# ── 04-2. 판정 검토 (R-01 · R-02 · R-03, 관리자 전용) ─────────
class ReviewListView(APIView):
    permission_classes = [IsAdminStaff]

    def get(self, request):
        review_type = request.query_params.get("type", "unknown")
        paginator = StandardPagination()
        if review_type == "failed":
            qs = (
                InspectionJob.objects.select_related("device", "user")
                .filter(status=InspectionJob.Status.FAILED, retries__isnull=True)
                .order_by("created_at", "id")
            )
            page = paginator.paginate_queryset(qs, request, view=self)
            return paginator.get_paginated_response(InspectionJobSerializer(page, many=True).data)

        qs = (
            InferenceEvent.objects.select_related(
                "job__device", "ai_model", "decision_rule", "reviewed_by", "action_by"
            )
            .prefetch_related("detections__detection_class")
            .filter(decision=InferenceEvent.Decision.UNKNOWN, final_decision__isnull=True)
            .order_by("captured_at", "id")
        )
        page = paginator.paginate_queryset(qs, request, view=self)
        return paginator.get_paginated_response(InferenceEventSerializer(page, many=True).data)


class EventReviewView(APIView):
    permission_classes = [IsAdminStaff]

    def post(self, request, pk):
        ev = get_object_or_404(
            InferenceEvent.objects.select_related("job__device", "ai_model", "decision_rule"),
            pk=pk,
        )
        serializer = EventReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ev.final_decision = serializer.validated_data["final_decision"]
        ev.review_reason = serializer.validated_data["review_reason"]
        ev.reviewed_by = request.user
        ev.reviewed_at = timezone.now()
        ev.save(update_fields=["final_decision", "review_reason", "reviewed_by", "reviewed_at"])
        return Response(InferenceEventSerializer(ev).data, status=status.HTTP_200_OK)


class JobRetryView(APIView):
    permission_classes = [IsAdminStaff]

    def post(self, request, job_id):
        job = get_object_or_404(InspectionJob.objects.select_related("device"), id=job_id)
        if job.status != InspectionJob.Status.FAILED:
            return error_response(
                "NOT_RETRYABLE",
                "실패(FAILED) 상태의 작업만 재시도할 수 있습니다.",
                status.HTTP_400_BAD_REQUEST,
            )
        new_job = InspectionJob.objects.create(
            device=job.device,
            user=request.user,
            task=job.task,
            status=InspectionJob.Status.PENDING,
            input_ref=job.input_ref,
            retry_of=job,
        )
        return Response(InspectionJobSerializer(new_job).data, status=status.HTTP_202_ACCEPTED)


# ── 05. 교대 인수인계 (H-01 · H-02 · H-03) ───────────────────
class HandoverView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        today_kst, cur_shift = shift_of(timezone.now())
        target_date = _parse_iso_date(request.query_params.get("date")) or today_kst
        shift = request.query_params.get("shift") or cur_shift
        if shift not in {c[0] for c in HandoverNote.Shift.choices}:
            return error_response("INVALID_SHIFT", "올바른 교대 구분이 아닙니다.", status.HTTP_400_BAD_REQUEST)

        line_name = request.query_params.get("line")
        if not line_name:
            allowed_ids = accessible_device_ids(request.user)
            first_dev = Device.objects.filter(id__in=allowed_ids).order_by("id").first()
            if first_dev is None:
                return error_response("NOT_ASSIGNED_LINE", "담당 라인이 없습니다.", status.HTTP_403_FORBIDDEN)
            line_name = first_dev.line_name

        line_devices = list(Device.objects.filter(line_name=line_name))
        if not line_devices:
            return error_response("LINE_NOT_FOUND", "존재하지 않는 라인입니다.", status.HTTP_404_NOT_FOUND)
        if not any(has_device_access(request.user, d.id) for d in line_devices):
            return error_response("NOT_ASSIGNED_LINE", "담당 라인이 아닙니다.", status.HTTP_403_FORBIDDEN)

        return Response(build_handover_report(target_date, shift, line_name))

    def post(self, request):
        serializer = HandoverNoteWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        v = serializer.validated_data

        line_devices = list(Device.objects.filter(line_name=v["line"]).order_by("id"))
        if not line_devices:
            return error_response("LINE_NOT_FOUND", "존재하지 않는 라인입니다.", status.HTTP_404_NOT_FOUND)
        if not any(has_device_access(request.user, d.id) for d in line_devices):
            return error_response("NOT_ASSIGNED_LINE", "담당 라인이 아닙니다.", status.HTTP_403_FORBIDDEN)

        device = line_devices[0]
        existing = HandoverNote.objects.filter(date=v["date"], shift=v["shift"], device=device).first()
        if existing and existing.confirmed_at is not None:
            return error_response(
                "HANDOVER_LOCKED",
                "관리자가 확인 완료한 인수인계 메모는 수정할 수 없습니다.",
                status.HTTP_409_CONFLICT,
            )

        note_obj, _ = HandoverNote.objects.update_or_create(
            date=v["date"],
            shift=v["shift"],
            device=device,
            defaults={
                "note": v["note"],
                "written_by": request.user,
                "written_at": timezone.now(),
            },
        )
        return Response(HandoverNoteSerializer(note_obj).data, status=status.HTTP_201_CREATED)


class HandoverConfirmView(APIView):
    permission_classes = [IsAdminStaff]

    def post(self, request, pk):
        note_obj = get_object_or_404(HandoverNote.objects.select_related("device"), pk=pk)
        note_obj.confirmed_by = request.user
        note_obj.confirmed_at = timezone.now()
        note_obj.save(update_fields=["confirmed_by", "confirmed_at"])
        return Response(HandoverNoteSerializer(note_obj).data, status=status.HTTP_200_OK)


# ── 06. Data Mart · 관리자 대시보드 (D-01 ~ D-08, 관리자 전용) ─
class MartRefreshView(APIView):
    permission_classes = [IsAdminStaff]

    def post(self, request):
        marts_root = Path(getattr(settings, "MARTS_DIR", Path(settings.BASE_DIR) / "marts"))
        out_dir = marts_root / f"{timezone.localtime():%Y%m%d_%H%M%S_%f}"
        snapshot, _ = write_marts(out_dir)
        return Response(MartSnapshotSerializer(snapshot).data, status=status.HTTP_201_CREATED)


class MartLatestView(APIView):
    permission_classes = [IsAdminStaff]

    def get(self, request):
        snapshot = MartSnapshot.objects.order_by("-generated_at", "-id").first()
        if snapshot is None:
            return Response(
                {
                    "id": None,
                    "generated_at": None,
                    "source_count": 0,
                    "output_dir": None,
                    "summary": {},
                }
            )
        return Response(MartSnapshotSerializer(snapshot).data)


class DashboardSummaryView(APIView):
    permission_classes = [IsAdminStaff]

    def get(self, request):
        from_d = _parse_iso_date(request.query_params.get("from"))
        to_d = _parse_iso_date(request.query_params.get("to"))
        shift = request.query_params.get("shift") or None

        marts, _ = build_marts()
        shift_rows = _filter_date_range(marts["mart_shift"], from_d, to_d, shift=shift)
        defect_rows = _filter_date_range(marts["mart_defect_type"], from_d, to_d, shift=shift)
        model_rows = _filter_date_range(marts["mart_model"], from_d, to_d)

        tot = defaultdict(int)
        for row in shift_rows:
            for k in ("ok_count", "ng_count", "unknown_count", "event_count", "finished_job_count", "failed_job_count"):
                tot[k] += row[k]

        http_sum = sum(r["ai_http_ms_sum"] for r in model_rows)
        http_n = sum(r["ai_http_ms_n"] for r in model_rows)

        job_count = 0
        for job in InspectionJob.objects.all():
            jd, js = shift_of(job.created_at)
            if from_d and jd < from_d:
                continue
            if to_d and jd > to_d:
                continue
            if shift and js != shift:
                continue
            job_count += 1

        reviewed_cnt = 0
        corrected_cnt = 0
        ng_total = 0
        ng_actioned = 0
        for ev in InferenceEvent.objects.all():
            ed, es = shift_of(ev.captured_at)
            if from_d and ed < from_d:
                continue
            if to_d and ed > to_d:
                continue
            if shift and es != shift:
                continue
            if ev.final_decision is not None:
                reviewed_cnt += 1
                if ev.final_decision != ev.decision:
                    corrected_cnt += 1
            if ev.decision == InferenceEvent.Decision.NG:
                ng_total += 1
                if ev.action_type is not None:
                    ng_actioned += 1

        def pct(a, b):
            return round(a / b * 100, 2) if b else None

        return Response(
            {
                "job_count": job_count,
                "finished_job_count": tot["finished_job_count"],
                "failed_job_count": tot["failed_job_count"],
                "event_count": tot["event_count"],
                "ok_count": tot["ok_count"],
                "ng_count": tot["ng_count"],
                "unknown_count": tot["unknown_count"],
                "job_failure_rate": pct(tot["failed_job_count"], tot["finished_job_count"]),
                "ng_rate": pct(tot["ng_count"], tot["ok_count"] + tot["ng_count"]),
                "unknown_rate": pct(tot["unknown_count"], tot["event_count"]),
                "confirmed_defect_count": sum(r["detection_count"] for r in defect_rows),
                "avg_ai_http_ms": round(http_sum / http_n, 1) if http_n else None,
                "review_correction_rate": pct(corrected_cnt, reviewed_cnt),
                "ng_action_rate": pct(ng_actioned, ng_total),
            }
        )


class DashboardShiftsView(APIView):
    permission_classes = [IsAdminStaff]

    def get(self, request):
        from_d = _parse_iso_date(request.query_params.get("from"))
        to_d = _parse_iso_date(request.query_params.get("to"))
        marts, _ = build_marts()
        rows = _filter_date_range(marts["mart_shift"], from_d, to_d)
        return Response(_serialize_dates(rows))


class DashboardDefectTypesView(APIView):
    permission_classes = [IsAdminStaff]

    def get(self, request):
        from_d = _parse_iso_date(request.query_params.get("from"))
        to_d = _parse_iso_date(request.query_params.get("to"))
        marts, _ = build_marts()
        rows = _filter_date_range(marts["mart_defect_type"], from_d, to_d)
        return Response(_serialize_dates(rows))


class DashboardDevicesView(APIView):
    permission_classes = [IsAdminStaff]

    def get(self, request):
        from_d = _parse_iso_date(request.query_params.get("from"))
        to_d = _parse_iso_date(request.query_params.get("to"))
        marts, _ = build_marts()
        rows = _filter_date_range(marts["mart_device"], from_d, to_d)
        return Response(_serialize_dates(rows))


class DashboardModelsView(APIView):
    permission_classes = [IsAdminStaff]

    def get(self, request):
        from_d = _parse_iso_date(request.query_params.get("from"))
        to_d = _parse_iso_date(request.query_params.get("to"))
        marts, _ = build_marts()
        rows = _filter_date_range(marts["mart_model"], from_d, to_d)
        return Response(_serialize_dates(rows))


class DashboardFailuresView(APIView):
    permission_classes = [IsAdminStaff]

    def get(self, request):
        from_d = _parse_iso_date(request.query_params.get("from"))
        to_d = _parse_iso_date(request.query_params.get("to"))
        qs = InspectionJob.objects.select_related("device", "user").filter(
            status=InspectionJob.Status.FAILED
        ).order_by("-created_at", "-id")
        if from_d or to_d:
            filtered = []
            for job in qs:
                jd, _ = shift_of(job.created_at)
                if from_d and jd < from_d:
                    continue
                if to_d and jd > to_d:
                    continue
                filtered.append(job)
            qs = filtered
        return Response(InspectionJobSerializer(qs, many=True).data)
