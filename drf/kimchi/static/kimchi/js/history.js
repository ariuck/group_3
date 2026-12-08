/* SCR-04 검사 이력 · 상세 (I-02, I-03) */
async function loadEventDetail(eventId) {
  const panel = document.getElementById("event-detail-panel");
  const msg = document.getElementById("history-message");
  panel.textContent = "상세 불러오는 중...";
  try {
    const ev = await apiFetch(`/api/v1/events/${encodeURIComponent(eventId)}/`);
    panel.textContent = "";
    const dec = ev.effective_decision || ev.decision;

    const badge = document.createElement("span");
    badge.className = `badge ${dec}`;
    badge.textContent = dec;
    panel.appendChild(badge);

    const lines = [
      `결과 ID: ${ev.event_id}`,
      `장치 / 라인: ${ev.device_id} (${ev.line_name})`,
      `촬영시각: ${formatKst(ev.captured_at)}`,
      `이미지: ${ev.input_ref || "-"}`,
      `모델 / 기준: ${ev.ai_model || "-"} / ${ev.decision_rule_version || "-"}`,
      `판정 사유: ${(ev.reasons || []).join(", ") || "-"}`,
      `최종 확정: ${ev.final_decision || "-"} (${ev.review_reason || "-"})`,
      `NG 조치: ${ev.action_type || "-"}`,
    ];
    lines.forEach((t) => {
      const p = document.createElement("p");
      p.style.margin = "6px 0";
      p.textContent = t;
      panel.appendChild(p);
    });

    const ul = document.createElement("ul");
    const dets = ev.detections || [];
    if (!dets.length) {
      const li = document.createElement("li");
      li.textContent = "검출된 이물 객체 없음";
      ul.appendChild(li);
    } else {
      dets.forEach((d) => {
        const li = document.createElement("li");
        li.textContent = `${d.class_label_ko} (신뢰도 ${(d.confidence * 100).toFixed(1)}%, bbox: ${(d.bbox || []).map((v) => v.toFixed(2)).join(", ")})`;
        ul.appendChild(li);
      });
    }
    panel.appendChild(ul);
  } catch (err) {
    panel.textContent = "검사 기록을 찾을 수 없습니다.";
    setMsg(msg, err.message);
  }
}

async function loadHistory() {
  const btn = document.getElementById("history-search-btn");
  const tbody = document.getElementById("history-table-body");
  const msg = document.getElementById("history-message");
  btn.disabled = true;
  setMsg(msg, "");
  try {
    const params = new URLSearchParams();
    const d = document.getElementById("filter-date").value;
    const s = document.getElementById("filter-shift").value;
    const l = document.getElementById("filter-line").value.trim();
    const dec = document.getElementById("filter-decision").value;
    if (d) params.set("date", d);
    if (s) params.set("shift", s);
    if (l) params.set("line", l);
    if (dec) params.set("decision", dec);

    const qs = params.toString() ? `?${params.toString()}` : "";
    const res = await apiFetch(`/api/v1/events/${qs}`);
    const items = res.results || [];
    tbody.textContent = "";

    if (!items.length) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 5;
      td.className = "muted";
      td.textContent = "조회된 검사 이력이 없습니다.";
      tr.appendChild(td);
      tbody.appendChild(tr);
      return;
    }

    items.forEach((ev) => {
      const tr = document.createElement("tr");
      const effective = ev.effective_decision || ev.decision;
      const tdTime = document.createElement("td");
      tdTime.textContent = formatKst(ev.captured_at);
      const tdDev = document.createElement("td");
      tdDev.textContent = `${ev.line_name} / ${ev.device_id}`;
      const tdDec = document.createElement("td");
      const sp = document.createElement("span");
      sp.className = `badge ${effective}`;
      sp.textContent = effective;
      tdDec.appendChild(sp);
      const tdConf = document.createElement("td");
      tdConf.textContent = ev.confidence != null ? ev.confidence.toFixed(2) : "-";
      const tdBtn = document.createElement("td");
      const viewBtn = document.createElement("button");
      viewBtn.type = "button";
      viewBtn.textContent = "보기";
      viewBtn.addEventListener("click", () => loadEventDetail(ev.event_id));
      tdBtn.appendChild(viewBtn);

      tr.append(tdTime, tdDev, tdDec, tdConf, tdBtn);
      tbody.appendChild(tr);
    });
  } catch (err) {
    setMsg(msg, err.message);
  } finally {
    btn.disabled = false;
  }
}

document.addEventListener("DOMContentLoaded", () => {
  document.getElementById("history-search-btn").addEventListener("click", loadHistory);
  loadHistory();
  const initialId = document.getElementById("event-detail-panel").dataset.initialEventId;
  if (initialId) loadEventDetail(initialId);
});
