"""accounts 앱 — 사용자 (DB 설계 v1.1 · STEP 06-1 accounts_user).

AbstractUser를 그대로 쓰므로 명세서의 7개 컬럼 외에 Django 기본 컬럼
(first_name, last_name, email, is_superuser, last_login)도 함께 생성된다.
관리자 화면·로그인 기능을 그대로 쓰기 위한 것이며, 명세서에 없는 컬럼은 화면에서 쓰지 않는다.
"""
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q
from django.db.models.functions import Now
from django.utils import timezone


class User(AbstractUser):
    """사용자 1명당 1줄. is_staff=TRUE 이면 관리자(작업자 기능 전부 가능)."""

    class ApprovalStatus(models.TextChoices):
        PENDING = "PENDING", "승인 대기"
        APPROVED = "APPROVED", "승인"
        REJECTED = "REJECTED", "거절"

    # username(VARCHAR 150, UNIQUE) · password(VARCHAR 128) 는 AbstractUser 그대로 쓴다.
    # /signup/ 은 is_active=False, approval_status=PENDING 으로 만든다 (기본값은 관리자가 만든 계정 기준).
    approval_status = models.CharField(
        max_length=16,
        choices=ApprovalStatus.choices,
        default=ApprovalStatus.APPROVED,
        db_default=ApprovalStatus.APPROVED,
        help_text="PENDING / APPROVED / REJECTED",
    )

    # AbstractUser 필드를 다시 선언해 DB DEFAULT 를 명세서(TRUE · FALSE · now())와 맞춘다
    is_active = models.BooleanField(
        "active", default=True, db_default=True, help_text="/signup/ 은 FALSE, 승인 시 TRUE"
    )
    is_staff = models.BooleanField("staff status", default=False, db_default=False, help_text="TRUE = 관리자")
    date_joined = models.DateTimeField("date joined", default=timezone.now, db_default=Now())

    class Meta:
        db_table = "accounts_user"
        constraints = [
            models.CheckConstraint(
                condition=Q(approval_status__in=["PENDING", "APPROVED", "REJECTED"]),
                name="ck_user_approval_status",
            ),
        ]

    def __str__(self):
        return self.username
