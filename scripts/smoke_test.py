"""배포 직후 기능 확인 — 정상 · 지연 · 강제 오류 검사를 1건씩 보내 결과와 저장 여부를 확인한다 (교본 13-1 7장).

성능이 아니라 "기능이 살아 있나" 를 본다. 부하는 load_test_monitoring.py 를 쓴다.

    python3 scripts/smoke_test.py --username <관리자> --password <비밀번호>                       # Compose
    python3 scripts/smoke_test.py ... --base-url http://127.0.0.1:18000 --ai-url http://127.0.0.1:18001   # Kubernetes

지연 · 강제 오류는 Django 와 ai-server 가 AI_ALLOW_EXPERIMENT_OPTIONS=1 일 때만 받는다.
셋 모두 PASS 면 0, 하나라도 아니면 1 로 끝난다.
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.request

import load_test_monitoring as lt

DELAY_MS = 2000
# 이름, 추가 지연(ms), 강제 오류, 기대하는 작업 상태
CASES = (
    ("정상 추론", 0, False, "SUCCESS"),
    ("느린 추론", DELAY_MS, False, "SUCCESS"),
    ("강제 오류", 0, True, "FAILED"),
)


def get_json(url, token=None):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def wait_job(base_url, token, job_id, wait_seconds):
    deadline = time.monotonic() + wait_seconds
    while True:
        job = lt.get_job(base_url, token, job_id)
        if job["status"] in ("SUCCESS", "FAILED") or time.monotonic() >= deadline:
            return job
        time.sleep(0.5)


def find_problem(base_url, token, job, delay_ms, expected):
    """기대와 다르면 이유를, 같으면 None 을 돌려준다."""
    if job["status"] != expected:
        return f"상태가 {job['status']} (기대 {expected}) {job.get('error_message') or ''}".strip()
    if expected == "FAILED":
        # 다른 이유(AI 서버 꺼짐 등)로 실패한 것을 강제 오류 성공으로 읽지 않는다
        if not (job.get("error_message") or "").startswith("AI_SERVER_ERROR"):
            return f"실패 원인이 강제 오류가 아님: {job.get('error_message')}"
        return "실패한 검사에 판정 결과가 저장됨" if job.get("event_id") else None
    if not job.get("event_id"):
        return "판정 결과가 저장되지 않음"
    event = get_json(f"{base_url}/api/v1/events/{job['event_id']}/", token)
    if event["job_id"] != job["id"] or not event["decision"]:
        return "저장된 판정 결과가 이 검사와 맞지 않음"
    if (job.get("durations_ms") or {}).get("ai_http", 0) < delay_ms:
        return f"지연 {delay_ms}ms 가 적용되지 않음 (ai_http={job['durations_ms'].get('ai_http')})"
    return None


def run_case(base_url, token, args, image, case):
    name, delay_ms, force_error, expected = case
    code, body = lt.submit_inspection(base_url, token, args.device_id, image, 1, delay_ms, force_error)
    if code != 202:
        hint = " → AI_ALLOW_EXPERIMENT_OPTIONS=1 로 다시 시작하세요" if body.get("code") == "EXPERIMENT_DISABLED" else ""
        print(f"FAIL {name}: 접수 실패 HTTP {code} {body.get('code', '')}{hint}")
        return False
    job = wait_job(base_url, token, body["job_id"], args.wait_seconds)
    problem = find_problem(base_url, token, job, delay_ms, expected)
    times = " · ".join(f"{k} {v}ms" for k, v in (job.get("durations_ms") or {}).items())
    print(f"{'FAIL' if problem else 'PASS'} {name}: {job['status']} · {problem or '기대와 같음'}{' · ' + times if times else ''}")
    return problem is None


def main(argv=None):
    p = argparse.ArgumentParser(description="정상 · 지연 · 강제 오류 기능 확인")
    p.add_argument("--base-url", default="http://127.0.0.1:8000")
    p.add_argument("--ai-url", default=None, help="주면 AI 서버의 모델 준비 상태(/health)도 먼저 확인한다")
    p.add_argument("--username", required=True)
    p.add_argument("--password", required=True)
    p.add_argument("--device-id", default="LINE1-CAM01")
    p.add_argument("--image", default=None, help="보낼 사진 (jpg · png). 없으면 무늬 이미지")
    p.add_argument("--wait-seconds", type=int, default=60, help="검사 1건을 기다리는 최대 시간")
    args = p.parse_args(argv)
    base_url = args.base_url.rstrip("/")
    images = lt.find_images(args.image) if args.image else [None]
    if not images:
        p.error(f"사진을 찾을 수 없습니다: {args.image} (jpg · png)")

    try:
        if args.ai_url:
            health = get_json(f"{args.ai_url.rstrip('/')}/health")
            print(f"AI 서버: model_ready={health.get('model_ready')}")
            if not health.get("model_ready"):
                return 1
        token = lt.login(base_url, args.username, args.password)
        passed = [run_case(base_url, token, args, images[0], case) for case in CASES]
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"FAIL 서버에 연결하지 못했거나 요청이 거절됨: {exc}")
        return 1
    print(f"결과: {sum(passed)}/{len(passed)} PASS")
    return 0 if all(passed) else 1


if __name__ == "__main__":
    sys.exit(main())
