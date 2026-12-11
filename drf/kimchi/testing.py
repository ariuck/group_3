"""테스트 공용 도우미 — API 는 JWT 만 받으므로 테스트 클라이언트에 Bearer 헤더를 붙인다."""

from rest_framework_simplejwt.tokens import AccessToken


def login_jwt(client, user):
    """이후 이 client 의 모든 요청에 Authorization: Bearer <access> 를 붙인다 (Client · APIClient 공통)."""
    client.defaults["HTTP_AUTHORIZATION"] = f"Bearer {AccessToken.for_user(user)}"
    return client


def logout_jwt(client):
    """Bearer 헤더를 뗀다 — 브라우저에서 토큰을 지운 것과 같은 상태."""
    client.defaults.pop("HTTP_AUTHORIZATION", None)
    return client
