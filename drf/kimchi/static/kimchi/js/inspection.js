/* SCR-03 메인 검사 (L-01~03, I-01, I-03, I-06) */
let devices = [];
let currentEvent = null;

function renderCanvas(ev) {
  const canvas = document.getElementById("inspection-canvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.fillStyle = "#1e293b";
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  ctx.fillStyle = "#94a3b8";
  ctx.font = "13px sans-serif";
  if (!ev) {
    ctx.fillText("검사 결과가 표시됩니다.", 20, 32);
    return;
  }
  ctx.fillText(`이미지: ${ev.input_ref || "-"} (${ev.device_id || "-"})`, 16, 26);

  const dets = ev.detections || [];
  dets.forEach((d) => {
    const [x1, y1, x2, y2] = d.bbox || [0.1, 0.2, 0.4, 0.5];
    const rx = x1 * canvas.width;
    const ry = y1 * canvas.height;
    const rw = Math.max((x2 - x1) * canvas.width, 10);
    const rh = Math.max((y2 - y1) * canvas.height, 10);
    const isNg = d.confidence >= 0.5 && d.class_id !== 4;
    ctx.save();
    ctx.strokeStyle = isNg ? "#ef4444" : "#f59e0b";
    ctx.lineWidth = 2;
    if (!isNg) ctx.setLineDash([6, 4]);
    ctx.strokeRect(rx, ry, rw, rh);
    ctx.fillStyle = isNg ? "#ef4444" : "#f59e0b";
    ctx.fillText(`${d.class_label_ko} ${(d.confidence * 100).toFixed(0)}%`, rx + 4, Math.max(ry - 6, 44));
    ctx.restore();
  });
}

function renderEventDetail(ev) {
  currentEvent = ev;
  const card = document.getElementById("result-card");
  const list = document.getElementById("detection-list");
  const ngBar = document.getElementById("ng-action-bar");
  card.textContent = "";
  list.textContent = "";

  if (!ev) {
    card.textContent = "검사 대기 중";
    ngBar.style.display = "none";
    renderCanvas(null);
    return;
  }

  const dec = ev.effective_decision || ev.decision || "UNKNOWN";
  const badge = document.createElement("span");
  badge.className = `badge ${dec}`;
  badge.textContent = dec === "OK" ? "정상 (OK)" : dec === "NG" ? "불량 (NG)" : "판정보류 (UNKNOWN)";
  card.appendChild(badge);

  const meta = document.createElement("div");
  meta.className = "muted";
  meta.style.marginTop = "8px";
  meta.textContent = `결과 ID: ${ev.event_id} | 시간: ${formatKst(ev.captured_at)} | 조치: ${ev.action_type || "-"}`;
  card.appendChild(meta);

  ngBar.style.display = dec === "NG" ? "flex" : "none";

  const dets = ev.detections || [];
  if (!dets.length) {
    const li = document.createElement("li");
    li.textContent = "검출된 이물 없음";
    list.appendChild(li);
  } else {
    dets.forEach((d) => {
      const li = document.createElement("li");
      li.textContent = `${d.class_label_ko} (${(d.confidence * 100).toFixed(1)}%)`;
      list.appendChild(li);
    });
  }
  renderCanvas(ev);
}

function renderRecent(events) {
  const tbody = document.getElementById("recent-events-body");
  tbody.textContent = "";

  let ok = 0, ng = 0, unk = 0;
  events.forEach((ev) => {
    const d = ev.effective_decision || ev.decision;
    if (d === "OK") ok++;
    else if (d === "NG") ng++;
    else unk++;
  });
  document.getElementById("sum-total").textContent = String(events.length);
  document.getElementById("sum-ok").textContent = String(ok);
  document.getElementById("sum-ng").textContent = String(ng);
  document.getElementById("sum-unk").textContent = String(unk);
  document.getElementById("sum-rate").textContent = ok + ng > 0 ? `${((ng / (ok + ng)) * 100).toFixed(1)}%` : "-";

  if (!events.length) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 6;
    td.className = "muted";
    td.textContent = "최근 검사 기록이 없습니다.";
    tr.appendChild(td);
    tbody.appendChild(tr);
    return;
  }

  events.slice(0, 8).forEach((ev) => {
    const tr = document.createElement("tr");
    tr.className = "clickable";
    const dec = ev.effective_decision || ev.decision;
    const cols = [
      formatKst(ev.captured_at),
      ev.event_id,
      ev.device_id,
      dec,
      ev.confidence != null ? ev.confidence.toFixed(2) : "-",
      (ev.reasons || []).join(", ") || "-",
    ];
    cols.forEach((val, idx) => {
      const td = document.createElement("td");
      if (idx === 3) {
        const sp = document.createElement("span");
        sp.className = `badge ${dec}`;
        sp.textContent = dec;
        td.appendChild(sp);
      } else {
        td.textContent = val;
      }
      tr.appendChild(td);
    });
    tr.addEventListener("click", () => renderEventDetail(ev));
    tbody.appendChild(tr);
  });
}

/* 10회차: 202 접수 후 GET /api/v1/jobs/{id}/ (I-05)를 반복 조회해 상태를 표시한다. */
const JOB_POLL_INTERVAL_MS = 1000;
const JOB_POLL_TIMEOUT_MS = 60000;   // 이 시간 동안 끝나지 않으면 조회만 멈춘다 (작업은 서버에 남아 있음)
const JOB_STATUS_LABEL = { PENDING: "대기 중", RUNNING: "처리 중", SUCCESS: "완료", FAILED: "실패" };

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function pollJob(jobId, msg) {
  const started = Date.now();
  let lastStatus = "";
  while (Date.now() - started < JOB_POLL_TIMEOUT_MS) {
    const job = await apiFetch(`/api/v1/jobs/${jobId}/`);
    if (job.status !== lastStatus) {
      lastStatus = job.status;
      if (job.status === "PENDING" || job.status === "RUNNING") {
        setMsg(msg, `검사 ${JOB_STATUS_LABEL[job.status]}... (작업 ${String(jobId).slice(0, 8)})`, true);
      }
    }
    if (job.status === "SUCCESS" || job.status === "FAILED") return job;
    await sleep(JOB_POLL_INTERVAL_MS);
  }
  return null;
}

function updateDeviceStatusBar() {
  const sel = document.getElementById("device-select");
  const bar = document.getElementById("line-status-bar");
  const dev = devices.find((d) => String(d.id) === sel.value);
  if (!dev) {
    bar.textContent = "담당 장치가 없습니다.";
    return;
  }
  bar.textContent = `${dev.device_id} (${dev.line_name}) · ${dev.is_running ? "● 운전 중" : "정지"} · ${dev.is_active ? "사용 중" : "사용 중지"}`;
}

async function loadInitial() {
  const msg = document.getElementById("inspection-message");
  try {
    devices = await apiFetch("/api/v1/lines/");
    const sel = document.getElementById("device-select");
    sel.textContent = "";
    devices.forEach((d) => {
      const opt = document.createElement("option");
      opt.value = String(d.id);
      opt.textContent = `${d.device_id} (${d.line_name})`;
      sel.appendChild(opt);
    });
    updateDeviceStatusBar();

    const evRes = await apiFetch("/api/v1/events/");
    const items = evRes.results || [];
    renderRecent(items);
    if (items.length) renderEventDetail(items[0]);
  } catch (err) {
    setMsg(msg, err.message);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  const msg = document.getElementById("inspection-message");
  const sel = document.getElementById("device-select");
  sel.addEventListener("change", updateDeviceStatusBar);

  document.getElementById("line-start-btn").addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    if (!sel.value) return;
    btn.disabled = true;
    setMsg(msg, "");
    try {
      const updated = await apiFetch(`/api/v1/lines/${sel.value}/start/`, { method: "POST" });
      devices = devices.map((d) => (d.id === updated.id ? updated : d));
      updateDeviceStatusBar();
      setMsg(msg, "라인 검사를 시작했습니다.", true);
    } catch (err) {
      setMsg(msg, err.message);
    } finally {
      btn.disabled = false;
    }
  });

  document.getElementById("line-stop-btn").addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    if (!sel.value) return;
    btn.disabled = true;
    setMsg(msg, "");
    try {
      const updated = await apiFetch(`/api/v1/lines/${sel.value}/stop/`, { method: "POST" });
      devices = devices.map((d) => (d.id === updated.id ? updated : d));
      updateDeviceStatusBar();
      setMsg(msg, "라인 검사를 정지했습니다.", true);
    } catch (err) {
      setMsg(msg, err.message);
    } finally {
      btn.disabled = false;
    }
  });

  document.getElementById("run-once-btn").addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    const dev = devices.find((d) => String(d.id) === sel.value);
    if (!dev) {
      setMsg(msg, "검사할 장치를 선택하세요.");
      return;
    }
    // 7회차: 실제 이미지가 있어야 검사한다 (이미지 없이 OK 로 저장하는 Mock 경로 제거)
    const fileInput = document.getElementById("inspection-file");
    const file = fileInput && fileInput.files && fileInput.files[0] ? fileInput.files[0] : null;
    if (!file) {
      setMsg(msg, "검사할 배추 이미지를 먼저 선택하세요.");
      return;
    }
    btn.disabled = true;   // 결과가 나올 때까지 같은 요청을 다시 보내지 않게 한다
    setMsg(msg, "검사 요청 접수 중...", true);
    try {
      const fd = new FormData();
      fd.append("device_id", dev.device_id);
      fd.append("input_ref", file.name); // 서버가 media/inspect/ 저장 경로로 바꿔 기록
      fd.append("file", file);
      const res = await apiFetch("/api/v1/inspections/", { method: "POST", body: fd });
      if (res.event) {
        // 동기 모드(INSPECTION_ASYNC=0) 응답: 결과가 바로 들어 있다
        renderEventDetail(res.event);
        setMsg(msg, `검사 완료: ${res.event.decision}`, true);
      } else if (res.status === "FAILED") {
        setMsg(msg, `작업 실패: ${res.error_message || "AI 추론 오류"}`);
      } else if (res.job_id) {
        // 10회차 비동기: 202 접수 → 작업 상태 반복 조회 → 완료되면 결과 조회
        const job = await pollJob(res.job_id, msg);
        if (!job) {
          setMsg(msg, `처리가 늦어지고 있습니다. 판정 이력에서 나중에 확인하세요. (작업 ${String(res.job_id).slice(0, 8)})`);
        } else if (job.status === "FAILED") {
          setMsg(msg, `작업 실패: ${job.error_message || "AI 추론 오류"}`);
        } else if (job.event_id) {
          const ev = await apiFetch(`/api/v1/events/${job.event_id}/`);
          renderEventDetail(ev);
          setMsg(msg, `검사 완료: ${ev.decision}`, true);
        }
      }
      const evRes = await apiFetch("/api/v1/events/");
      renderRecent(evRes.results || []);
    } catch (err) {
      setMsg(msg, err.message);
    } finally {
      btn.disabled = false;
    }
  });

  async function submitNgAction(actionType, btn) {
    if (!currentEvent) return;
    btn.disabled = true;
    setMsg(msg, "");
    try {
      const updated = await apiFetch(`/api/v1/events/${currentEvent.id}/action/`, {
        method: "POST",
        body: JSON.stringify({ action_type: actionType }),
      });
      renderEventDetail(updated);
      const actionLabel = actionType === "REMOVED" ? "제거" : "재투입";
      setMsg(msg, `NG 조치(${actionLabel})가 기록되었습니다.`, true);
    } catch (err) {
      setMsg(msg, err.message);
    } finally {
      btn.disabled = false;
    }
  }

  document.getElementById("action-remove-btn").addEventListener("click", (e) => submitNgAction("REMOVED", e.currentTarget));
  document.getElementById("action-reinput-btn").addEventListener("click", (e) => submitNgAction("REINSERTED", e.currentTarget));

  loadInitial();
});
