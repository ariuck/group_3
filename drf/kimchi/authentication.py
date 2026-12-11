"""JWT 인증 — 승인(APPROVED) · 활성 계정만 토큰을 쓸 수 있게 한다.

Simple JWT 기본값은 is_active 만 본다. 우리는 가입 승인(approval_status)도 로그인 조건이라
로그인 뒤에 관리자가 반려(REJECTED)하면 이미 받은 토큰도 바로 막는다.
- Access: ApprovedJWTAuthentication (settings.REST_FRAMEWORK 기본 인증)
- Refresh 재발급(A-03): settings.SIMPLE_JWT['USER_AUTHENTICATION_RULE'] = can_use_token
- 반려 · 비활성화할 때 revoke_refresh_tokens() 로 Refresh 를 블랙리스트에 넣어, 나중에 다시 승인해도
  반려 전에 받은 Refresh 는 못 쓴다 (다시 로그인해야 함).
"""
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken


def can_use_token(user):
    """활성 · 승인(APPROVED) 계정만 True (LoginView 의 로그인 조건과 같다)."""
    return bool(user and user.is_active and user.approval_status == "APPROVED")


class ApprovedJWTAuthentication(JWTAuthentication):
    def get_user(self, validated_token):
        user = super().get_user(validated_token)   # 없는 사용자 · 비활성 계정은 여기서 401
        if not can_use_token(user):
            raise AuthenticationFailed("승인되지 않은 계정입니다.", code="user_not_approved")
        return user


def revoke_refresh_tokens(users):
    """사용자(들) 또는 사용자 id 목록이 받은 Refresh 를 모두 블랙리스트에 넣는다. 반려 · 비활성화할 때 부른다."""
    outstanding = OutstandingToken.objects.filter(user__in=users, blacklistedtoken__isnull=True)
    BlacklistedToken.objects.bulk_create(
        [BlacklistedToken(token=token) for token in outstanding], ignore_conflicts=True
    )

