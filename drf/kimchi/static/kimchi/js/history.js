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
        li.textContent = `${d.class_label_ko} (확신도 ${(d.confidence * 100).toFixed(1)}%, bbox: ${(d.bbox || []).map((v) => v.toFixed(2)).join(", ")})`;
        ul.appendChild(li);
      });
    }
    panel.appendChild(ul);
  } catch (err) {
    panel.textContent = "검사 기록을 찾을 수 없습니다.";
    setMsg(msg, err.message);
  }
}

const HISTORY_PAGE_SIZE = 20;
// 지금 표에 보이는 목록의 조건 · 쪽. 이전/다음은 (조회를 안 누른) 화면 입력값이 아니라 이 조건으로 넘긴다
let historyState = { filters: {}, page: 1, pages: 1, count: 0 };

function readHistoryFilters() {
  return {
    date: document.getElementById("filter-date").value,
    shift: document.getElementById("filter-shift").value,
    line: document.getElementById("filter-line").value.trim(),
    decision: document.getElementById("filter-decision").value,
  };
}

function renderHistoryPager(loading) {
  const { page, pages, count } = historyState;
  document.getElementById("history-page-info").textContent = count ? `${page} / ${pages} 쪽 · ${count}건` : "";
  document.getElementById("history-prev-btn").disabled = loading || page <= 1;
  document.getElementById("history-next-btn").disabled = loading || page >= pages;
}

// 촬영시각 → 교대 (KST 기준, 서버 shifts.py 와 같은 경계: 주간 08~16 · 야간 16~24 · 교대 외 00~08)
function shiftLabel(iso) {
  const hour = Number(new Date(iso).toLocaleString("en-US", { timeZone: "Asia/Seoul", hour: "2-digit", hourCycle: "h23" }));
  if (hour >= 8 && hour < 16) return "주간";
  return hour >= 16 ? "야간" : "교대 외";
}

async function loadHistory(filters, page) {
  const btn = document.getElementById("history-search-btn");
  const tbody = document.getElementById("history-table-body");
  const msg = document.getElementById("history-message");
  btn.disabled = true;
  renderHistoryPager(true);
  setMsg(msg, "");
  try {
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); });
    params.set("page", page);
    params.set("page_size", HISTORY_PAGE_SIZE);

    const res = await apiFetch(`/api/v1/events/?${params.toString()}`);
    const items = res.results || [];
    historyState = { filters, page, count: res.count, pages: Math.max(Math.ceil(res.count / HISTORY_PAGE_SIZE), 1) };
    tbody.textContent = "";

    if (!items.length) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 7;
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
      const tdShift = document.createElement("td");
      tdShift.textContent = shiftLabel(ev.captured_at);
      const tdDev = document.createElement("td");
      tdDev.textContent = `${ev.line_name} / ${ev.device_id}`;
      const tdDec = document.createElement("td");
      const sp = document.createElement("span");
      sp.className = `badge ${effective}`;
      sp.textContent = effective;
      tdDec.appendChild(sp);
      const tdCount = document.createElement("td");
      tdCount.textContent = String((ev.detections || []).length);   // 상세 패널의 검출 목록과 같은 개수
      const tdConf = document.createElement("td");
      tdConf.textContent = ev.confidence != null ? ev.confidence.toFixed(2) : "-";
      const tdBtn = document.createElement("td");
      const viewBtn = document.createElement("button");
      viewBtn.type = "button";
      viewBtn.textContent = "보기";
      viewBtn.style.whiteSpace = "nowrap";
      viewBtn.addEventListener("click", () => loadEventDetail(ev.event_id));
      tdBtn.appendChild(viewBtn);

      tr.append(tdTime, tdShift, tdDev, tdDec, tdCount, tdConf, tdBtn);
      tbody.appendChild(tr);
    });
  } catch (err) {
    setMsg(msg, err.message);
  } finally {
    btn.disabled = false;
    renderHistoryPager(false);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  const search = () => loadHistory(readHistoryFilters(), 1);
  document.getElementById("history-search-btn").addEventListener("click", search);
  document.getElementById("history-prev-btn").addEventListener("click", () => loadHistory(historyState.filters, historyState.page - 1));
  document.getElementById("history-next-btn").addEventListener("click", () => loadHistory(historyState.filters, historyState.page + 1));
  search();
  const initialId = document.getElementById("event-detail-panel").dataset.initialEventId;
  if (initialId) loadEventDetail(initialId);
});
