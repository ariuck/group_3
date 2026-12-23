#!/usr/bin/env bash
# Kubernetes(Minikube) 로 7개 서비스를 켜고 PC 포트에 연결한다.
#   ./scripts/start_k8s.sh          클러스터 시작 → 배포 → 포트 연결 (처음 · 매일 같은 명령)
#   ./scripts/start_k8s.sh stop     포트 연결 해제 → 클러스터 정지 (데이터 유지)
#   ./scripts/start_k8s.sh gpu      AI 서버를 GPU 로 실행 (NVIDIA GPU 필요). 정지는 gpu stop
#     Minikube 는 클러스터를 만들 때만 GPU 를 붙일 수 있어 kimchi-k8s-gpu 라는 별도 클러스터를 쓴다 (DB 도 따로)
# 준비물: minikube, 저장소 루트의 .env (비밀번호 · 키), 이미지 kimchi-backend:1.0 · kimchi-ai:1.0 (docker compose build)
set -euo pipefail
cd "$(dirname "$0")/.."

PROFILE=kimchi-k8s
CLUSTER_ARGS=(--container-runtime=containerd)
GPU=
if [ "${1:-}" = gpu ]; then
  GPU=1
  PROFILE=kimchi-k8s-gpu
  CLUSTER_ARGS=(--container-runtime=docker --gpus=all)   # --gpus 는 docker 런타임에서만 된다
  shift
fi
NS=kimchi
DIR=k8s-monitoring
RUN_DIR=/tmp/kimchi-k8s                      # 포트 연결 로그 · PID
FORWARDS=(django:18000:8000 ai-server:18001:8001 prometheus:19090:9090 grafana:13000:3000)

# 다른 클러스터에 잘못 적용하지 않도록 항상 이 프로필을 지정한다
k() { minikube -p "$PROFILE" kubectl -- --context="$PROFILE" -n "$NS" "$@"; }

stop_forwards() {
  local pid_file
  for pid_file in "$RUN_DIR"/*.pid; do
    [ -e "$pid_file" ] || continue
    # PID 가 다른 프로그램에 재사용됐을 수 있어 port-forward 인지 확인하고 끈다
    if grep -qa port-forward "/proc/$(cat "$pid_file")/cmdline" 2>/dev/null; then
      kill "$(cat "$pid_file")"
    fi
    rm -f "$pid_file"
  done
}

if [ "${1:-}" = stop ]; then
  stop_forwards
  minikube stop -p "$PROFILE"
  exit 0
fi

env_value() { sed -n "s/^$1=//p" .env | tail -1; }
for key in POSTGRES_ADMIN_PASSWORD POSTGRES_PASSWORD DJANGO_SECRET_KEY JWT_SIGNING_KEY GRAFANA_ADMIN_PASSWORD; do
  [ -n "$(env_value "$key")" ] || { echo ".env 에 $key 가 비어 있습니다."; exit 1; }
done

echo "== 1. 클러스터"
# --keep-context 를 줘도 다시 켤 때 기본 클러스터가 바뀌어, 쓰던 값을 기억했다가 되돌린다
context=$(kubectl config current-context 2>/dev/null || true)
minikube start -p "$PROFILE" --driver=docker "${CLUSTER_ARGS[@]}" --cpus=14 --memory=8192 --keep-context
[ -z "$context" ] || kubectl config use-context "$context" >/dev/null
minikube -p "$PROFILE" addons enable metrics-server >/dev/null

echo "== 2. 이미지 (없거나 새로 빌드한 것만 전달)"
# 바뀐 것이 없으면 캐시로 바로 끝난다. provenance(빌드 기록)를 끄지 않으면 내용이 같아도 ID 가 매번 달라져 다시 전달하게 된다
docker build -q --provenance=false -t kimchi-ai:k8s -f "$DIR/Dockerfile.ai" ai/subject8/models/final >/dev/null
import_image() {
  if [ -n "$GPU" ]; then docker exec -i "$PROFILE" docker load; else docker exec -i "$PROFILE" ctr -n k8s.io images import -; fi
}
updated=()
for image in kimchi-backend:1.0 kimchi-ai:k8s postgres:17-alpine redis:7-alpine prom/prometheus:v3.5.0 grafana/grafana:12.1.1-ubuntu; do
  # 공개 이미지는 PC 에 있으면 넣어 주고, 없으면 클러스터가 직접 받는다
  id=$(docker image inspect -f '{{.Id}}' "$image" 2>/dev/null) || { [[ $image == kimchi-* ]] && { echo "이미지 $image 가 없습니다 (docker compose build)"; exit 1; }; continue; }
  mark=/var/lib/kimchi-image-$(tr '/:' '--' <<<"$image")      # 클러스터에 마지막으로 넣은 이미지 ID
  if [ "$(docker exec "$PROFILE" cat "$mark" 2>/dev/null)" != "$id" ]; then
    docker save "$image" | import_image >/dev/null
    docker exec "$PROFILE" sh -c "echo '$id' > '$mark'"
    updated+=("$image")
  fi
done

echo "== 3. 설정 · 비밀값 · 저장공간"
k apply -f "$DIR/00-namespace.yaml" -f "$DIR/01-config.yaml" -f "$DIR/02-storage.yaml"
# 비밀값은 명령 인자로 넘기지 않고(프로세스 목록에 보인다) 표준 입력으로만 넘긴다
put_secret() { k create secret generic "$1" --from-env-file=/dev/stdin --dry-run=client -o yaml | k apply -f -; }
printf 'POSTGRES_PASSWORD=%s\nDJANGO_SECRET_KEY=%s\nJWT_SIGNING_KEY=%s\n' \
  "$(env_value POSTGRES_PASSWORD)" "$(env_value DJANGO_SECRET_KEY)" "$(env_value JWT_SIGNING_KEY)" | put_secret kimchi-secret
printf 'POSTGRES_PASSWORD=%s\nAPP_DB_PASSWORD=%s\n' \
  "$(env_value POSTGRES_ADMIN_PASSWORD)" "$(env_value POSTGRES_PASSWORD)" | put_secret postgres-secret
printf 'GRAFANA_ADMIN_PASSWORD=%s\n' "$(env_value GRAFANA_ADMIN_PASSWORD)" | put_secret grafana-secret
# Compose 가 쓰는 파일을 그대로 넣는다 (내용을 YAML 에 복사하지 않기 위해)
put_files() { k create configmap "$1" --from-file="$2" --dry-run=client -o yaml | k apply -f -; }
put_files postgres-init drf/scripts/docker_init_postgres.sh
put_files grafana-datasources monitoring/grafana/provisioning/datasources
put_files grafana-dashboard-provider monitoring/grafana/provisioning/dashboards
put_files grafana-alerting monitoring/grafana/provisioning/alerting
put_files grafana-dashboards monitoring/grafana/dashboards

echo "== 4. 순서대로 배포"
running=$(k get deployments -o name)      # 처음 배포면 비어 있다
k apply -f "$DIR/03-postgres.yaml" -f "$DIR/04-redis.yaml"
if [ -n "$GPU" ]; then
  k kustomize --load-restrictor=LoadRestrictionsNone "$DIR/gpu" | k apply -f -
else
  k apply -f "$DIR/05-ai.yaml"
fi
k rollout status deployment/postgres --timeout=300s
k rollout status deployment/redis --timeout=300s
k delete job migrate --ignore-not-found      # Job 은 수정할 수 없어 매번 새로 만든다 (끝난 migrate 는 다시 해도 안전)
k apply -f "$DIR/06-migrate.yaml"
k wait --for=condition=complete job/migrate --timeout=300s
k apply -f "$DIR/07-django.yaml" -f "$DIR/08-worker.yaml" -f "$DIR/09-prometheus.yaml" -f "$DIR/10-grafana.yaml"
# 태그가 같으면 이미지를 바꿔도 Pod 가 새로 뜨지 않으므로 직접 다시 시작한다
[ -n "$running" ] || updated=()
for image in "${updated[@]}"; do
  case $image in
    kimchi-backend:*) k rollout restart deployment/django deployment/worker ;;
    kimchi-ai:*) k rollout restart deployment/ai-server ;;
  esac
done
for name in ai-server django worker prometheus grafana; do
  k rollout status "deployment/$name" --timeout=600s
done
# 다시 켠 직후에는 rollout 이 예전 상태로 성공이라 답한다. Pod 가 실제로 준비됐는지 한 번 더 기다린다 (Django 약 2분)
k wait --for=condition=Ready pod -l 'app in (postgres,redis,ai-server,django,worker,prometheus,grafana)' --timeout=300s

echo "== 5. 포트 연결"
stop_forwards
mkdir -p "$RUN_DIR"
for item in "${FORWARDS[@]}"; do
  IFS=: read -r name local remote <<<"$item"
  if [ -n "$(ss -Hltn "sport = :$local")" ]; then
    echo "포트 $local 을 다른 프로그램이 쓰고 있습니다."; exit 1
  fi
  # minikube 를 거치지 않고 kubectl 을 직접 실행해야 PID 로 끌 수 있다
  nohup kubectl --context="$PROFILE" -n "$NS" port-forward "svc/$name" "$local:$remote" >"$RUN_DIR/$name.log" 2>&1 </dev/null &
  echo $! >"$RUN_DIR/$name.pid"
done
for url in 18000/login/ 18001/health 19090/-/ready 13000/api/health; do
  curl -fsS -o /dev/null --retry 15 --retry-connrefused --retry-delay 1 "http://127.0.0.1:$url" && echo "정상 http://127.0.0.1:$url"
done
k get pods
