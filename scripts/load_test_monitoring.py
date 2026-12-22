"""모니터링 실험용 검사 요청 발생기 (표준 라이브러리만 사용).

로그인 → POST /api/v1/inspections/ (202 접수) → GET /api/v1/jobs/<job_id>/ 로 처리 결과 확인.
접수(202)와 처리 성공(SUCCESS)은 다르므로 나눠서 센다.

예시 (A 정상 · B 연속 · C 지연 · D 오류):
    python3 scripts/load_test_monitoring.py --username <관리자> --password <비밀번호> --count 1 --wait-seconds 180
    python3 scripts/load_test_monitoring.py ... --count 30 --concurrency 4 --wait-seconds 180
    python3 scripts/load_test_monitoring.py ... --count 30 --concurrency 4 --wait-seconds 180 --delay-ms 2000
    python3 scripts/load_test_monitoring.py ... --count 30 --concurrency 4 --wait-seconds 180 --error-rate 0.3

--delay-ms · --error-rate 는 서버의 AI_ALLOW_EXPERIMENT_OPTIONS=1 일 때만 받는다. 꺼져 있으면 접수가 400 으로 거절된다.
"""
import argparse
import concurrent.futures
import functools
import json
import mimetypes
import random
import struct
import sys
import time
import urllib.error
import urllib.request
import uuid
import zlib
from collections import Counter
from pathlib import Path

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}
POLL_INTERVAL = 1.0


@functools.lru_cache
def make_test_png(w=320, h=240):
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        for x in range(w):
            v = 110 + ((x * 7 + y * 13) % 60)
            raw.extend((v, min(255, v + 15), v))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw))) + chunk(b"IEND", b"")


def find_images(path):
    """사진 파일 하나 또는 폴더 → 사진 경로 목록 (이름 순)."""
    path = Path(path)
    if path.is_dir():
        return sorted(p for p in path.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES)
    return [path] if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES else []


def pick_errors(count, rate, seed):
    """요청마다 rate 확률로 강제 오류 여부를 정한다. seed 가 같으면 같은 요청이 실패한다."""
    rng = random.Random(seed)
    return [rng.random() < rate for _ in range(count)]


def login(base_url, username, password):
    req = urllib.request.Request(
        f"{base_url}/api/v1/auth/login/",
        data=json.dumps({"username": username, "password": password}).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))["access"]


def submit_inspection(base_url, token, device_id, image, idx, delay_ms=0, force_error=False):
    """검사 1건 접수. image 는 사진 경로, None 이면 만들어 둔 무늬 이미지. (HTTP 상태, 응답 JSON) 반환."""
    if image is None:
        name, content_type, img_bytes = f"load_{idx}.png", "image/png", make_test_png()
    else:
        name = f"load_{idx}{image.suffix.lower()}"
        content_type, img_bytes = mimetypes.guess_type(name)[0] or "image/jpeg", image.read_bytes()
    boundary = f"----KimchiLoad{uuid.uuid4().hex}"
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"device_id\"\r\n\r\n{device_id}\r\n"
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"input_ref\"\r\n\r\n{name}\r\n"
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\nContent-Type: {content_type}\r\n\r\n"
    ).encode("utf-8") + img_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "Accept": "application/json",
    }
    if delay_ms:
        headers["X-Experiment-Delay-Ms"] = str(delay_ms)
    if force_error:
        headers["X-Experiment-Force-Error"] = "1"
    req = urllib.request.Request(f"{base_url}/api/v1/inspections/", data=body, method="POST", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        with exc:
            try:
                return exc.code, json.loads(exc.read().decode("utf-8"))
            except ValueError:
                return exc.code, {}


def get_job(base_url, token, job_id):
    req = urllib.request.Request(
        f"{base_url}/api/v1/jobs/{job_id}/",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def wait_for_jobs(base_url, token, job_ids, wait_seconds):
    """끝날 때까지 상태를 조회한다. (상태별 건수, 실패 코드별 건수, 끝나지 않은 건수) 반환."""
    deadline = time.monotonic() + wait_seconds
    pending = list(job_ids)
    result, errors = Counter(), Counter()
    while pending:
        remaining = []
        for job_id in pending:
            try:
                job = get_job(base_url, token, job_id)
            except (urllib.error.URLError, TimeoutError) as exc:
                print(f"상태 조회 실패 job_id={job_id}: {exc}")
                remaining.append(job_id)
                continue
            if job["status"] in ("SUCCESS", "FAILED"):
                result[job["status"]] += 1
                if job["status"] == "FAILED":
                    errors[(job.get("error_message") or "UNKNOWN").split(":", 1)[0]] += 1
            else:
                remaining.append(job_id)
        pending = remaining
        if not pending or time.monotonic() >= deadline:
            break
        time.sleep(POLL_INTERVAL)
    return result, errors, len(pending)


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="모니터링 실험용 검사 요청 발생기")
    p.add_argument("--base-url", default="http://127.0.0.1:8000")
    p.add_argument("--username", required=True)
    p.add_argument("--password", required=True)
    p.add_argument("--device-id", default="LINE1-CAM01")
    p.add_argument("--count", type=int, default=5, help="검사 요청 건수 (1~500)")
    p.add_argument("--interval", type=float, default=0.0, help="요청을 내보내는 간격(초)")
    p.add_argument("--concurrency", type=int, default=1, help="동시에 보내는 요청 수 (1~20). Worker 동시 처리 수와 다르다")
    p.add_argument("--delay-ms", type=int, default=0, help="AI 서버 추가 지연 (0~5000)")
    p.add_argument("--error-rate", type=float, default=0.0, help="요청마다 강제 오류를 낼 확률 (0~1)")
    p.add_argument("--seed", type=int, default=None, help="강제 오류를 낼 요청을 고정할 때 쓰는 값")
    p.add_argument("--wait-seconds", type=int, default=0, help="처리 완료를 기다리는 최대 시간 (0~1200). 0 이면 접수까지만 확인")
    p.add_argument("--image", default=None, help="보낼 사진 파일 또는 폴더 (jpg · png, 폴더면 돌아가며 사용). 없으면 무늬 이미지")
    a = p.parse_args(argv)
    if not (1 <= a.count <= 500 and 1 <= a.concurrency <= 20 and a.interval >= 0
            and 0 <= a.delay_ms <= 5000 and 0 <= a.error_rate <= 1 and 0 <= a.wait_seconds <= 1200):
        p.error("범위: count 1~500 · concurrency 1~20 · interval 0 이상 · delay-ms 0~5000 · error-rate 0~1 · wait-seconds 0~1200")
    a.images = [None]
    if a.image:
        a.images = find_images(a.image)
        if not a.images:
            p.error(f"사진을 찾을 수 없습니다: {a.image} (jpg · png)")
    return a


def main(argv=None):
    args = parse_args(argv)
    base_url = args.base_url.rstrip("/")
    token = login(base_url, args.username, args.password)
    force_errors = pick_errors(args.count, args.error_rate, args.seed)
    print(f"조건: count={args.count} concurrency={args.concurrency} interval={args.interval}s delay_ms={args.delay_ms} "
          f"error_rate={args.error_rate} (강제 오류 {sum(force_errors)}건) "
          f"image={'무늬' if args.images == [None] else f'사진 {len(args.images)}장'}")

    def submit(i):
        try:
            return submit_inspection(base_url, token, args.device_id, args.images[i % len(args.images)], i + 1,
                                     args.delay_ms, force_errors[i])
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            return None, {"code": type(exc).__name__, "message": str(exc)}

    t0 = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futures = []
        for i in range(args.count):
            futures.append(pool.submit(submit, i))
            if i < args.count - 1 and args.interval > 0:
                time.sleep(args.interval)
        responses = [f.result() for f in futures]
    submit_s = time.perf_counter() - t0

    job_ids = [body["job_id"] for code, body in responses if code == 202]
    rejected = Counter((code, body.get("code", "")) for code, body in responses if code != 202)
    print(f"접수(202): {len(job_ids)}/{args.count} · {submit_s:.2f}초")
    for (code, reason), n in rejected.items():
        print(f"접수 실패: HTTP {code} {reason} {n}건")

    unfinished = 0
    if args.wait_seconds and job_ids:
        result, errors, unfinished = wait_for_jobs(base_url, token, job_ids, args.wait_seconds)
        print(f"처리 결과: 성공 {result['SUCCESS']} · 작업 실패 {result['FAILED']} · 미완료 {unfinished} "
              f"· 전체 {time.perf_counter() - t0:.2f}초")
        for code, n in errors.items():
            print(f"작업 실패 원인: {code} {n}건")
    return 1 if len(job_ids) < args.count or unfinished else 0


if __name__ == "__main__":
    sys.exit(main())
