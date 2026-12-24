"""Kubernetes 운영 시나리오 K1~K8 실행기 (표준 라이브러리만 사용).

    python3 scripts/k8s_scenario.py 1        하나만 (1~8)
    python3 scripts/k8s_scenario.py all      차례로 모두 (약 25분)
    python3 scripts/k8s_scenario.py 7 --gpu  GPU 클러스터(start_k8s.sh gpu)에서 실행 (1 · 5 · 7 만. 나머지는 CPU 가 모자란 상황을 전제로 한다)

    K1 AI 서버가 갑자기 종료됨    → 새 AI Pod 자동 생성      (Deployment)
    K2 Worker 처리 자원이 부족함  → Worker Pod 1 → 2         (Scale)
    K3 AI 서버 처리 자원이 부족함 → AI Pod 1 → 2             (Scale)
    K4 여러 AI 서버가 실행됨      → 준비된 Pod 로만 요청 전달 (Service)
    K5 서버 개수가 증가함         → 각 Pod 의 측정값 수집     (Prometheus)
    K6 CPU 사용량이 증가함        → AI Pod 개수 자동 조절     (HPA)
    K7 라인 3개가 동시에 돌아감   → 초당 3건을 밀리지 않고 처리 (CPU 는 밀리고 GPU 는 감당)
    K8 악조건이 한꺼번에 겹침     → 1 → 2개로 늘고, 하나가 사라져도 다시 2개 (HPA + Deployment)

준비: ./scripts/start_k8s.sh 로 배포를 끝내고 관리자 계정을 만든다. 계정은 KIMCHI_USER · KIMCHI_PASSWORD 환경변수로
주거나 실행할 때 입력한다. 끝나면(중간에 멈춰도) Worker 1 · AI 1 · HPA 없음으로 되돌린다.
K8 은 Django · AI 서버를 다시 띄우므로 PC 포트 연결이 끊긴다. 화면을 다시 보려면 start_k8s.sh 를 한 번 더 실행한다.
결과는 PASS / FAIL 로 표시한다. K2 · K3 은 1회 비교라 참고용이며, 3회 평균은 docs/12 6-5 에 있다.
"""
import argparse
import contextlib
import getpass
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse
from datetime import datetime
from pathlib import Path

from load_test_monitoring import pick_errors

ROOT = Path(__file__).resolve().parents[1]
NS = "kimchi"
GPU = "--gpu" in sys.argv
KUBECTL = ["kubectl", f"--context=kimchi-k8s{'-gpu' if GPU else ''}", "-n", NS]     # 다른 클러스터에 잘못 실행하지 않도록 항상 지정
HPA_FILE = ROOT / "k8s-monitoring/11-hpa.yaml"
IMAGE_DIR = ROOT / "ai/subject8/data/yolo_v10/images/val"
IMAGE_COUNT = 20
GOAL = 20                                                   # K2 · K3 성공 기준: 평균 완료시간 20% 이상 감소
# K8 의 악조건. 모니터링 실험 C(지연) · D(오류)와 같은 값을 한 번에 넣는다. seed 2 는 30건 중 8건이 오류
BAD = {"count": 30, "concurrency": 4, "delay_ms": 2000, "error_rate": 0.3, "seed": 2}
METRICS_PORT = {"ai-server": 8001, "worker": 9101}
LOADGEN = """
apiVersion: v1
kind: Pod
metadata: {name: loadgen, namespace: kimchi, labels: {app: loadgen}}
spec:
  enableServiceLinks: false
  terminationGracePeriodSeconds: 1
  containers:
    - {name: loadgen, image: "kimchi-backend:1.0", imagePullPolicy: Never, command: [sleep, infinity]}
"""
account = ("", "")
base_result = None      # K2 · K3 이 함께 쓰는 기준값 (Worker 1 · AI 1)


def say(text):
    print(f"[{datetime.now():%H:%M:%S}] {text}", flush=True)


def kubectl(*args, stdin=None, check=True):
    out = subprocess.run([*KUBECTL, *args], input=stdin, capture_output=True, text=True)
    if check and out.returncode:
        raise RuntimeError(f"kubectl {args[0]} 실패: {out.stderr.strip()[-300:]}")
    return out.stdout


def wait_until(check, timeout, what, every=0.3):
    """check() 가 참인 값을 줄 때까지 기다린다. (값, 걸린 초) 반환."""
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        value = check()
        if value:
            return value, time.monotonic() - t0
        time.sleep(every)
    raise RuntimeError(f"{timeout}초 안에 끝나지 않음: {what}")


def pods(app):
    """삭제 중이 아닌 Pod {이름: 준비 여부}"""
    items = json.loads(kubectl("get", "pods", "-l", f"app={app}", "-o", "json"))["items"]
    return {p["metadata"]["name"]: any(c["type"] == "Ready" and c["status"] == "True"
                                       for c in p["status"].get("conditions", []))
            for p in items if "deletionTimestamp" not in p["metadata"]}


def scale(app, count):
    """Pod 수를 바꾸고, 모두 준비되고 남는 Pod 가 완전히 사라질 때까지 기다린다."""
    kubectl("scale", f"deployment/{app}", f"--replicas={count}")

    def settled():
        lines = kubectl("get", "pods", "-l", f"app={app}", "--no-headers").splitlines()
        return len(lines) == count and all(pods(app).values())
    return wait_until(settled, 180, f"{app} {count}개")[1]


def stage(app, name):
    """Pod 별 (걸린 시간 합, 건수). Pod 의 /metrics 를 직접 읽어 수집 주기를 기다리지 않는다."""
    result = {}
    for pod in pods(app):
        text = kubectl("get", "--raw", f"/api/v1/namespaces/{NS}/pods/{pod}:{METRICS_PORT[app]}/proxy/metrics")
        value = {k: sum(float(v) for v in re.findall(
            rf'^lab_stage_duration_seconds_{k}{{[^}}]*stage="{name}"[^}}]*}} (\S+)', text, re.M)) for k in ("sum", "count")}
        result[pod] = (value["sum"], value["count"])
    return result


def mean(before, after):
    total = sum(v[0] - before.get(k, (0, 0))[0] for k, v in after.items())
    count = sum(v[1] - before.get(k, (0, 0))[1] for k, v in after.items())
    return total / count if count else 0.0


def prometheus(query):
    path = f"/api/v1/namespaces/{NS}/services/prometheus:9090/proxy/api/v1/query?" + urllib.parse.urlencode({"query": query})
    return json.loads(kubectl("get", "--raw", path))["data"]["result"]


def restarts(app):
    items = json.loads(kubectl("get", "pods", "-l", f"app={app}", "-o", "json"))["items"]
    return sum(c["restartCount"] for p in items for c in p["status"].get("containerStatuses", []))


def queue_max(t0):
    """t0 부터 지금까지 Redis 큐에 가장 많이 쌓인 건수 (M03)"""
    time.sleep(11)                                          # 큐 길이 수집 주기(10초)를 한 번 지나게
    depth = prometheus(f"max_over_time(lab_redis_queue_depth[{int(time.monotonic() - t0)}s])")
    return max(int(float(x["value"][1])) for x in depth)


def send(count, concurrency=8, interval=0.0, delay_ms=0, error_rate=0.0, seed=0):
    """클러스터 안에서 검사 요청을 보내고 끝까지 기다린다. {ok, failed, left, seconds}"""
    script = ('read -r u; read -r p; img=; [ -d /load/images ] && img="--image /load/images"; '
              'exec python /load/load.py --base-url http://django:8000 --username "$u" --password "$p" $img "$@"')
    out = kubectl("exec", "-i", "loadgen", "--", "sh", "-c", script, "sh", "--count", str(count), "--concurrency",
                  str(concurrency), "--interval", str(interval), "--delay-ms", str(delay_ms), "--error-rate", str(error_rate),
                  "--seed", str(seed), "--wait-seconds", "600",
                  stdin="\n".join(account) + "\n", check=False)
    m = re.search(r"성공 (\d+) · 작업 실패 (\d+) · 미완료 (\d+) · 전체 ([\d.]+)초", out)
    if not m:
        raise RuntimeError("검사 요청을 보내지 못했습니다. 계정과 Django 상태를 확인하세요.")
    ok, failed, left = (int(m[i]) for i in (1, 2, 3))
    return {"ok": ok, "failed": failed, "left": left, "seconds": float(m[4])}


def send_in_background(*args, **kwargs):
    box = {}

    def run():
        try:
            box["result"] = send(*args, **kwargs)
        except Exception as exc:
            box["error"] = exc
    thread = threading.Thread(target=run, daemon=True)
    thread.start()

    def finish():
        thread.join()
        if "error" in box:
            raise box["error"]
        return box["result"]
    return finish


def measure(label):
    """60건을 동시 8로 보내 평균 완료시간(M06)과 처리량을 잰다."""
    send(8, 4)      # 새로 뜬 Pod 의 첫 요청이 느린 것이 섞이지 않게 예열
    e2e, infer = stage("worker", "end_to_end"), stage("ai-server", "ai_pipeline")
    r = send(60)
    r["m06"] = mean(e2e, stage("worker", "end_to_end"))
    r["infer"] = mean(infer, stage("ai-server", "ai_pipeline"))
    say(f"{label}: 성공 {r['ok']}/60 · 평균 완료시간 {r['m06']:.1f}초 · 처리량 {r['ok'] / r['seconds']:.2f}건/초 · 추론 {r['infer']:.2f}초")
    return r


def base():
    global base_result
    if base_result is None:
        base_result = measure("기준 Worker 1 · AI 1")
    return base_result


def k1():
    """검사를 처리하는 도중에 AI Pod 를 강제로 없앤다."""
    old = next(iter(pods("ai-server")))
    finish = send_in_background(30, 4)
    time.sleep(6)
    say(f"검사 30건을 처리하는 중에 {old} 강제 종료")
    kubectl("delete", "pod", old, "--grace-period=0", "--force")
    new, seconds = wait_until(lambda: [p for p, ready in pods("ai-server").items() if ready and p != old],
                              120, "새 AI Pod 준비")
    say(f"새 Pod {new[0]} 준비 완료: {seconds:.1f}초")
    r = finish()
    say(f"종료 순간에 걸친 30건: 성공 {r['ok']} · 실패 {r['failed']} · 미완료 {r['left']}")
    later = send(5, 1)
    say(f"복구 뒤 새 검사 5건: 성공 {later['ok']}")
    return later["ok"] == 5 and r["left"] == 0, f"복구 {seconds:.1f}초, 처리 중이던 30건 중 {r['failed']}건 실패, 복구 뒤 {later['ok']}/5 성공"


def compare(app, name):
    before = base()
    scale(app, 2)
    after = measure(f"{name} 2개")
    change = (after["m06"] / before["m06"] - 1) * 100
    ok = before["ok"] == after["ok"] == 60 and change <= -GOAL
    return ok, f"평균 완료시간 {before['m06']:.1f} → {after['m06']:.1f}초 ({change:+.0f}%, 기준 -{GOAL}% 이상)"


def k2():
    return compare("worker", "Worker")


def k3():
    return compare("ai-server", "AI")


def k4():
    """AI Pod 를 늘리는 순간부터 요청을 보내, 준비되기 전의 Pod 에 요청이 가는지 본다."""
    first = next(iter(pods("ai-server")))
    finish = send_in_background(40)
    time.sleep(1)
    scale("ai-server", 2)
    r = finish()
    second = next(p for p in pods("ai-server") if p != first)
    status = json.loads(kubectl("get", "pod", second, "-o", "json"))["status"]
    iso = lambda s: datetime.fromisoformat(re.sub(r"(\.\d{6})\d*", r"\1", s).replace("Z", "+00:00"))
    ready = iso(next(c["lastTransitionTime"] for c in status["conditions"] if c["type"] == "Ready"))
    started = iso(status["containerStatuses"][0]["state"]["running"]["startedAt"])
    hits = [line.split()[0] for line in kubectl("logs", second, "--timestamps").splitlines() if "event=predict.received" in line]
    if not hits:
        return False, "새 Pod 가 요청을 받지 못함"
    gap = (iso(hits[0]) - ready).total_seconds()
    say(f"새 Pod {second}: 시작 → 준비 {(ready - started).total_seconds():.0f}초, 준비 → 첫 요청 {gap:.1f}초 (준비 시각은 1초 단위)")
    before = stage("ai-server", "ai_pipeline")
    r2 = send(40)
    share = [int(v[1] - before[p][1]) for p, v in stage("ai-server", "ai_pipeline").items()]
    say(f"두 Pod 가 준비된 뒤 40건: Pod 별 {share[0]} · {share[1]}건")
    ok = gap >= 0 and r["ok"] == r2["ok"] == 40 and min(share) > 0
    return ok, f"준비 전 요청 {'없음' if gap >= 0 else '있음'}, 늘리는 동안 {r['ok']}/40 성공, 이후 {share[0]} · {share[1]}건으로 나뉨"


def k5():
    """AI Pod 를 늘리고 줄일 때 Prometheus 수집 대상이 따라오는지 본다."""
    count_up = lambda: sum(x["value"][1] == "1" for x in prometheus('up{job="ai-server"}'))
    # 앞 시나리오에서 줄인 Pod 가 수집 대상에 잠시 남아 있을 수 있다
    wait_until(lambda: len(prometheus('up{job="ai-server"}')) == 1 and count_up() == 1, 90, "수집 대상 1개", 1)
    scale("ai-server", 2)
    _, found = wait_until(lambda: count_up() == 2, 90, "Prometheus 가 AI Pod 2개를 찾음", 1)
    send(20)
    time.sleep(12)                                          # 수집 주기를 한 번 이상 지나게
    values = {x["metric"]["instance"]: int(float(x["value"][1]))
              for x in prometheus('lab_stage_duration_seconds_count{job="ai-server",stage="ai_pipeline"}')}
    for name, value in values.items():
        say(f"  {name} 추론 누적 {value}건")
    scale("ai-server", 1)
    _, gone = wait_until(lambda: len(prometheus('up{job="ai-server"}')) == 1, 90, "사라진 Pod 가 대상에서 빠짐", 1)
    return len(values) == 2, f"수집 대상 1 → 2 → 1개, 준비 뒤 {found:.0f}초 만에 발견, 줄인 뒤 {gone:.0f}초 만에 제외"


def hpa():
    """(AI Pod 평균 CPU 사용률 %, HPA 가 정한 Pod 수)"""
    h = json.loads(kubectl("get", "hpa", "ai-server", "-o", "json"))
    cpu = [m["resource"]["current"].get("averageUtilization") for m in h["status"].get("currentMetrics") or [] if "resource" in m]
    return (cpu[0] if cpu else None), h["status"].get("desiredReplicas", 0)


def start_hpa():
    """HPA 를 켜고, 앞선 부하의 CPU 사용량이 남지 않은 AI 1개 상태까지 기다린다."""
    kubectl("apply", "-f", str(HPA_FILE))

    def calm():
        cpu, want = hpa()
        return cpu is not None and cpu < 35 and want == 1 and len(pods("ai-server")) == 1
    say("앞선 부하의 CPU 사용량이 가라앉기를 기다림")
    wait_until(calm, 300, "AI 1개 · CPU 35% 미만", 3)


def wait_scale_up():
    (cpu, _), _ = wait_until(lambda: (lambda s: s if s[1] == 2 else None)(hpa()), 150, "HPA 가 2개로 늘림", 2)
    _, ready = wait_until(lambda: sum(pods("ai-server").values()) == 2, 60, "두 번째 AI Pod 준비", 1)
    say(f"CPU {cpu}% → 2개로 늘림, 준비까지 {ready:.0f}초")


def k6():
    """HPA 를 켜고 초당 3건을 넣어 Pod 수가 스스로 바뀌는지 본다."""
    start_hpa()
    say("초당 3건 · 400건 시작 (AI 1개)")
    finish = send_in_background(400, 8, 0.33)
    wait_scale_up()
    t0 = time.monotonic()
    r = finish()
    say(f"400건 처리 끝: 성공 {r['ok']} · 실패 {r['failed']} (늘어난 뒤 {time.monotonic() - t0:.0f}초)")
    _, down = wait_until(lambda: len(pods("ai-server")) == 1, 420, "1개로 돌아옴", 2)
    return r["ok"] == 400, f"1 → 2 → 1개, 부하가 끝난 뒤 {down:.0f}초 만에 줄어듦, {r['ok']}/400 성공"


def k7():
    """라인 3개(초당 3건)를 500건 넣는다. 기준은 docs/10 2-4 의 '감당 가능'과 같다: 큐 0 근처, 평균 3초 이하, 실패 0건."""
    send(8, 4)
    e2e, infer = stage("worker", "end_to_end"), stage("ai-server", "ai_pipeline")
    t0 = time.monotonic()
    r = send(500, 8, 0.33)
    m06, m05 = mean(e2e, stage("worker", "end_to_end")), mean(infer, stage("ai-server", "ai_pipeline"))
    queue = queue_max(t0)
    ok = r["ok"] == 500 and queue <= 10 and m06 <= 3
    return ok, f"{r['ok']}/500 성공, 큐 최고 {queue}건, 평균 완료시간 {m06:.2f}초, 추론 {m05:.2f}초, 모두 끝난 시간 {r['seconds']:.0f}초"


@contextlib.contextmanager
def experiment_options():
    """지연 · 강제 오류 요청을 받도록 잠시 켠다. 중간에 멈춰도 원래 설정(01-config.yaml 의 0)으로 되돌린다."""
    apps = ("deployment/django", "deployment/ai-server")

    def switch(value):
        kubectl("set", "env", *apps, value)
        for app in apps:
            kubectl("rollout", "status", app, "--timeout=300s")
        for app in ("django", "ai-server"):                 # 예전 Pod 가 남아 있으면 요청이 그쪽으로 갈 수 있다
            scale(app, 1)
    try:
        switch("AI_ALLOW_EXPERIMENT_OPTIONS=1")
        yield
    finally:
        switch("AI_ALLOW_EXPERIMENT_OPTIONS-")


def k8():
    """지연 · 500 오류를 견디는지 보고, 요청을 늘려 2개가 되게 한 뒤 그중 하나를 강제로 없앤다.

    지연과 요청 증가를 나눈 이유: 지연은 CPU 를 쓰지 않고 기다리기만 해서, 함께 넣으면 HPA 가 늘릴 이유가 줄어든다.
    Pod 를 직접 지우는 이유: 500 은 오류 응답일 뿐 서버는 살아 있어 Kubernetes 가 새로 만들지 않는다.
    """
    forced = sum(pick_errors(BAD["count"], BAD["error_rate"], BAD["seed"]))
    with experiment_options():
        before, count = set(pods("ai-server")), restarts("ai-server")
        say(f"1) 악조건 {BAD['count']}건: 지연 {BAD['delay_ms'] / 1000:.0f}초 · 강제 500 오류 {forced}건")
        bad = send(**BAD)
        alive = set(pods("ai-server")) == before and restarts("ai-server") == count
    bad_ok = alive and (bad["ok"], bad["failed"], bad["left"]) == (BAD["count"] - forced, forced, 0)
    say(f"   성공 {bad['ok']} · 실패 {bad['failed']} · 미완료 {bad['left']}, AI Pod {'그대로' if alive else '바뀜'}")

    start_hpa()
    first = next(iter(pods("ai-server")))                   # 옵션을 끄면서 새로 뜬 Pod
    say("2) 요청 증가: 초당 3건 · 500건 시작 (AI 1개)")
    t0 = time.monotonic()
    finish = send_in_background(500, 8, 0.33)
    wait_scale_up()
    up = time.monotonic() - t0

    say(f"3) 처리 중에 처음부터 일하던 {first} 강제 종료")
    kubectl("delete", "pod", first, "--grace-period=0", "--force")

    def recovered():
        now = pods("ai-server")
        return first not in now and sum(now.values()) == 2
    _, back = wait_until(recovered, 120, "다시 AI 2개", 0.3)
    say(f"   다시 2개 준비: {back:.1f}초")

    r = finish()
    queue = queue_max(t0)
    say(f"   500건 처리 끝: 성공 {r['ok']} · 실패 {r['failed']} · 미완료 {r['left']}, 처리량 {r['ok'] / r['seconds']:.2f}건/초, 큐 최고 {queue}건")
    say("4) 부하가 끝난 뒤 1개로 돌아오는지 확인")
    wait_until(lambda: len(pods("ai-server")) == 1, 420, "1개로 돌아옴", 2)
    return bad_ok and r["ok"] == 500, (
        f"악조건 {bad['ok']}/{BAD['count'] - forced} 성공(강제 오류 {bad['failed']}/{forced}건만 실패), "
        f"부하 {up:.0f}초 뒤 1 → 2개, 삭제 {back:.1f}초 뒤 다시 2개, {r['ok']}/500 성공, 끝난 뒤 1개로 복귀")


SCENARIOS = {
    "1": ("AI 서버가 갑자기 종료됨", "Deployment", k1), "2": ("Worker 의 처리 자원이 부족함", "Scale", k2),
    "3": ("AI 서버의 처리 자원이 부족함", "Scale", k3), "4": ("여러 AI 서버가 실행됨", "Service", k4),
    "5": ("서버 개수가 증가함", "Prometheus", k5), "6": ("CPU 사용량이 증가함", "HPA", k6),
    "7": ("라인 3개가 동시에 돌아감", "GPU" if GPU else "CPU", k7),
    "8": ("지연 · 500 오류 · 요청 증가 · 서버 종료가 겹침", "HPA + Deployment", k8),
}
if GPU:
    SCENARIOS = {key: SCENARIOS[key] for key in "157"}


def reset():
    kubectl("delete", "hpa", "ai-server", "--ignore-not-found")
    for app in ("worker", "ai-server"):
        scale(app, 1)


def setup():
    # 클러스터를 다시 켠 직후에는 Django 가 뜨는 데 2분 가까이 걸린다
    apps = ("postgres", "redis", "ai-server", "django", "worker", "prometheus")
    wait_until(lambda: all(pods(a) and all(pods(a).values()) for a in apps), 300, "모든 서비스 준비", 2)
    kubectl("delete", "pod", "loadgen", "--ignore-not-found")     # 바로 앞 실행의 Pod 가 지워지는 중일 수 있다 (끝날 때까지 기다림)
    kubectl("apply", "-f", "-", stdin=LOADGEN)
    kubectl("wait", "--for=condition=Ready", "pod/loadgen", "--timeout=60s")
    kubectl("exec", "loadgen", "--", "mkdir", "-p", "/load/images")
    kubectl("cp", str(ROOT / "scripts/load_test_monitoring.py"), "loadgen:/load/load.py")
    images = sorted(IMAGE_DIR.glob("*.jpg"))[:IMAGE_COUNT] if IMAGE_DIR.is_dir() else []
    if not images:
        kubectl("exec", "loadgen", "--", "rmdir", "/load/images")
        say(f"사진 폴더가 없어 무늬 이미지를 보냅니다: {IMAGE_DIR}")
        return
    # -h: 사진이 링크일 때 실제 파일을 보낸다
    tar = subprocess.Popen(["tar", "-C", str(IMAGE_DIR), "-chf", "-", *[p.name for p in images]], stdout=subprocess.PIPE)
    subprocess.run([*KUBECTL, "exec", "-i", "loadgen", "--", "tar", "-C", "/load/images", "-xf", "-"], stdin=tar.stdout, check=True)


def main():
    global account
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("scenario", choices=[*SCENARIOS, "all"])
    p.add_argument("--gpu", action="store_true", help="GPU 클러스터(kimchi-k8s-gpu)에서 실행. 1 · 5 · 7 만 가능")
    chosen = p.parse_args().scenario
    account = (os.environ.get("KIMCHI_USER") or input("관리자 아이디: "),
               os.environ.get("KIMCHI_PASSWORD") or getpass.getpass("비밀번호: "))
    results = []
    try:
        reset()
        setup()
        for key in SCENARIOS if chosen == "all" else [chosen]:
            title, tech, run = SCENARIOS[key]
            print(f"\n== K{key} {title} ({tech})", flush=True)
            try:
                ok, summary = run()
            except RuntimeError as exc:
                ok, summary = False, str(exc)
            results.append((key, title, ok, summary))
            say(f"{'PASS' if ok else 'FAIL'} — {summary}")
            reset()
    finally:
        kubectl("delete", "pod", "loadgen", "--ignore-not-found", "--wait=false", check=False)
        reset()
    print("\n== 결과")
    for key, title, ok, summary in results:
        print(f"K{key} {'PASS' if ok else 'FAIL'} | {title} | {summary}")
    return 0 if all(r[2] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
