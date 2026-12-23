"""k8s-monitoring/*.yaml 의 이름 연결 검사 (교본 13-1 5장 '파일 간 연결 설정 검토').

이름이 하나만 달라도 문법 검사는 통과하고 배포한 뒤에야 실패한다. 클러스터 없이 미리 찾는다.
필드 이름 · 값의 형식은 보지 않는다 — 그것은 클러스터에서 kubectl --dry-run 으로 확인한다.

실행: python3 -m unittest discover -s scripts -p "test_*.py"   (PyYAML 필요)
"""
import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
FILES = sorted((ROOT / "k8s-monitoring").glob("*.yaml"))
NAMESPACE = "kimchi"
START = (ROOT / "scripts" / "start_k8s.sh").read_text(encoding="utf-8")

DOCS = [doc for path in FILES for doc in yaml.safe_load_all(path.read_text(encoding="utf-8")) if doc]


def by_kind(kind):
    return {d["metadata"]["name"]: d for d in DOCS if d["kind"] == kind}


CONFIG = by_kind("ConfigMap")["kimchi-config"]["data"]
SERVICES = by_kind("Service")
DEPLOYMENTS = by_kind("Deployment")
WORKLOADS = {**DEPLOYMENTS, **by_kind("Job")}


def pod_spec(workload):
    return workload["spec"]["template"]["spec"]


def service_ports(name):
    return {p["port"] for p in SERVICES[name]["spec"]["ports"]}


class ManifestTest(unittest.TestCase):
    def test_twelve_files_in_one_namespace(self):
        self.assertEqual([p.name[:2] for p in FILES], [f"{i:02d}" for i in range(12)])
        for d in DOCS:
            if d["kind"] == "Namespace":
                self.assertEqual(d["metadata"]["name"], NAMESPACE)
            else:
                self.assertEqual(d["metadata"].get("namespace"), NAMESPACE, d["metadata"]["name"])

    def test_config_points_to_existing_services(self):
        self.assertIn(int(CONFIG["POSTGRES_PORT"]), service_ports(CONFIG["POSTGRES_HOST"]))
        for key in ("REDIS_URL", "AI_SERVER_URL"):
            host, port = re.match(r"\w+://([\w-]+):(\d+)", CONFIG[key]).groups()
            self.assertIn(int(port), service_ports(host), key)

    def test_service_selects_a_pod_that_opens_the_port(self):
        for name, service in SERVICES.items():
            app = service["spec"]["selector"]["app"]
            template = DEPLOYMENTS[app]["spec"]["template"]
            self.assertEqual(template["metadata"]["labels"]["app"], app, name)
            opened = {p["containerPort"] for c in template["spec"]["containers"] for p in c.get("ports", [])}
            self.assertLessEqual(service_ports(name), opened, name)

    def test_config_and_secret_references_exist(self):
        # Secret 과 파일 ConfigMap 은 YAML 이 아니라 start_k8s.sh 가 만든다
        secrets = set(re.findall(r"put_secret ([a-z-]+-secret)$", START, re.M))
        configs = set(by_kind("ConfigMap")) | set(re.findall(r"^put_files ([a-z-]+) ", START, re.M))
        self.assertEqual(len(secrets), 3)
        for name, workload in WORKLOADS.items():
            spec = pod_spec(workload)
            for c in spec["containers"]:
                refs = list(c.get("envFrom", [])) + [e["valueFrom"] for e in c.get("env", []) if "valueFrom" in e]
                for ref in refs:
                    for kind, target in ref.items():
                        self.assertIn(target["name"], secrets if kind.startswith("secret") else configs, name)
                        if kind == "configMapKeyRef":
                            self.assertIn(target["key"], CONFIG, name)
            for v in spec.get("volumes", []):
                if "configMap" in v:
                    self.assertIn(v["configMap"]["name"], configs, name)

    def test_volumes_are_claimed_and_mounted(self):
        used = set()
        for name, workload in WORKLOADS.items():
            spec = pod_spec(workload)
            volumes = {v["name"] for v in spec.get("volumes", [])}
            mounts = {m["name"] for c in spec["containers"] for m in c.get("volumeMounts", [])}
            self.assertEqual(volumes, mounts, name)
            used |= {v["persistentVolumeClaim"]["claimName"] for v in spec.get("volumes", []) if "persistentVolumeClaim" in v}
        self.assertEqual(used, set(by_kind("PersistentVolumeClaim")))

    def test_images_are_delivered_by_start_script(self):
        delivered = set(re.search(r"^for image in (.+); do$", START, re.M).group(1).split())
        images = {c["image"] for w in WORKLOADS.values() for c in pod_spec(w)["containers"]}
        self.assertEqual(images, delivered)

    def test_prometheus_targets(self):
        scrape = yaml.safe_load(by_kind("ConfigMap")["prometheus-config"]["data"]["prometheus.yml"])["scrape_configs"]
        compose = yaml.safe_load((ROOT / "monitoring" / "prometheus.yml").read_text(encoding="utf-8"))["scrape_configs"]
        # job 이름이 Compose 와 달라지면 대시보드 · 알림이 값을 찾지 못한다
        self.assertEqual({j["job_name"] for j in scrape}, {j["job_name"] for j in compose})
        for job in scrape:
            for target in (t for s in job.get("static_configs", []) for t in s["targets"]):
                host, port = target.split(":")
                if host != "localhost":
                    self.assertIn(int(port), service_ports(host), job["job_name"])
            for dns in job.get("dns_sd_configs", []):
                service, namespace = dns["names"][0].split(".")[:2]
                self.assertEqual(namespace, NAMESPACE)
                self.assertIn(dns["port"], service_ports(service), job["job_name"])
                self.assertEqual(SERVICES[service]["spec"]["clusterIP"], "None", service)   # Pod 를 하나씩 찾으려면 Headless

    def test_hpa_target_has_cpu_request(self):
        for hpa in by_kind("HorizontalPodAutoscaler").values():
            target = DEPLOYMENTS[hpa["spec"]["scaleTargetRef"]["name"]]
            for c in pod_spec(target)["containers"]:
                self.assertIn("cpu", c["resources"]["requests"])   # 사용률(%)은 요청값을 기준으로 계산한다


if __name__ == "__main__":
    unittest.main()
