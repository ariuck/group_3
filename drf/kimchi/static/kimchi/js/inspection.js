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
    btn.disabled = true;
    setMsg(msg, "검사 실행 중...", true);
    try {
      const fileInput = document.getElementById("inspection-file");
      const file = fileInput && fileInput.files && fileInput.files[0] ? fileInput.files[0] : null;
      let fetchOpts;
      if (file) {
        const fd = new FormData();
        fd.append("device_id", dev.device_id);
        fd.append("input_ref", `media/inspect/${file.name}`);
        fd.append("file", file);
        fetchOpts = { method: "POST", body: fd };
      } else {
        fetchOpts = {
          method: "POST",
          body: JSON.stringify({
            device_id: dev.device_id,
            input_ref: `media/inspect/${dev.device_id}_${Date.now()}.jpg`,
          }),
        };
      }
      const res = await apiFetch("/api/v1/inspections/", fetchOpts);
      if (res.status === "FAILED") {
        setMsg(msg, `작업 실패: ${res.error_message || "AI 추론 오류"}`);
      } else if (res.event) {
        renderEventDetail(res.event);
        setMsg(msg, `검사 완료: ${res.event.decision}`, true);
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
      setMsg(msg, `NG 조치(${actionType})가 기록되었습니다.`, true);
    } catch (err) {
      setMsg(msg, err.message);
    } finally {
      btn.disabled = false;
    }
  }

  document.getElementById("action-remove-btn").addEventListener("click", (e) => submitNgAction("REMOVE", e.currentTarget));
  document.getElementById("action-reinput-btn").addEventListener("click", (e) => submitNgAction("REINPUT", e.currentTarget));

  loadInitial();
});
