"""12-5 모니터링 실험용 연속 검사 부하 스크립트 (표준 라이브러리만 사용).

예시:
    python3 scripts/load_test_monitoring.py --username docker_admin --password dockerpass123! --count 5 --interval 0.5
"""
import argparse
import json
import struct
import time
import urllib.request
import uuid
import zlib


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


def login(base_url, username, password):
    req = urllib.request.Request(
        f"{base_url}/api/v1/auth/login/",
        data=json.dumps({"username": username, "password": password}).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))["access"]


def submit_inspection(base_url, token, device_id, img_bytes, idx):
    boundary = f"----KimchiLoad{uuid.uuid4().hex}"
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"device_id\"\r\n\r\n{device_id}\r\n"
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"input_ref\"\r\n\r\nload_{idx}.png\r\n"
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"load_{idx}.png\"\r\nContent-Type: image/png\r\n\r\n"
    ).encode("utf-8") + img_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")
    req = urllib.request.Request(
        f"{base_url}/api/v1/inspections/",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def main():
    p = argparse.ArgumentParser(description="김치워리어 12-5 모니터링 연속 검사 실험 스크립트")
    p.add_argument("--base-url", default="http://127.0.0.1:8000")
    p.add_argument("--username", required=True)
    p.add_argument("--password", required=True)
    p.add_argument("--device-id", default="LINE1-CAM01")
    p.add_argument("--count", type=int, default=5)
    p.add_argument("--interval", type=float, default=0.5)
    args = p.parse_args()

    token = login(args.base_url.rstrip("/"), args.username, args.password)
    img_bytes = make_test_png()
    t0 = time.perf_counter()
    accepted = 0
    for i in range(1, args.count + 1):
        st, body = submit_inspection(args.base_url.rstrip("/"), token, args.device_id, img_bytes, i)
        if st == 202:
            accepted += 1
        print(f"[{i}/{args.count}] HTTP {st} job_id={body.get('job_id')} status={body.get('status')}")
        if i < args.count and args.interval > 0:
            time.sleep(args.interval)
    print(f"Done: {accepted}/{args.count} accepted in {time.perf_counter() - t0:.2f}s")


if __name__ == "__main__":
    main()
