/* SCR-08 판정 검토 (R-01, R-02, R-03 — 관리자 전용) */
let activeTab = "unknown";
let queueItems = [];
let selectedItem = null;

function renderDetail(item) {
  selectedItem = item;
  const panel = document.getElementById("review-detail-panel");
  const unkBox = document.getElementById("review-unknown-actions");
  const failBox = document.getElementById("review-failed-actions");
  panel.textContent = "";

  if (!item) {
    panel.textContent = "왼쪽 목록에서 항목을 선택하세요.";
    unkBox.style.display = "none";
    failBox.style.display = "none";
    return;
  }

  if (activeTab === "unknown") {
    unkBox.style.display = "block";
    failBox.style.display = "none";
    [
      `결과 ID: ${item.event_id}`,
      `장치 / 라인: ${item.device_id} (${item.line_name})`,
      `촬영시각: ${formatKst(item.captured_at)}`,
      `AI 판정: ${item.decision} (확신도: ${item.confidence != null ? item.confidence.toFixed(2) : "-"})`,
      `사유: ${(item.reasons || []).join(", ") || "-"}`,
      `이미지: ${item.input_ref || "-"}`,
    ].forEach((t) => {
      const p = document.createElement("p");
      p.style.margin = "6px 0";
      p.textContent = t;
      panel.appendChild(p);
    });
  } else {
    unkBox.style.display = "none";
    failBox.style.display = "block";
    [
      `작업 ID: ${item.id}`,
      `장치 / 라인: ${item.device_id} (${item.line_name})`,
      `발생시각: ${formatKst(item.created_at)}`,
      `오류 메시지: ${item.error_message || "-"}`,
      `이미지: ${item.input_ref || "-"}`,
    ].forEach((t) => {
      const p = document.createElement("p");
      p.style.margin = "6px 0";
      p.textContent = t;
      panel.appendChild(p);
    });
  }
}

async function loadQueue(type, preserveMsg = false) {
  activeTab = type;
  const msg = document.getElementById("review-message");
  const list = document.getElementById("review-queue-list");
  document.getElementById("tab-unknown").classList.toggle("primary", type === "unknown");
  document.getElementById("tab-failed").classList.toggle("primary", type === "failed");
  if (!preserveMsg) setMsg(msg, "");
  renderDetail(null);

  try {
    const res = await apiFetch(`/api/v1/review/?type=${type}`);
    queueItems = res.results || [];
    list.textContent = "";

    if (!queueItems.length) {
      const li = document.createElement("li");
      li.className = "muted";
      li.textContent = "검토 대기 항목이 없습니다.";
      list.appendChild(li);
      return;
    }

    queueItems.forEach((item) => {
      const li = document.createElement("li");
      if (type === "unknown") {
        li.textContent = `[판정보류] ${item.event_id} · ${item.device_id} · ${(item.reasons || []).join(", ") || "-"}`;
      } else {
        li.textContent = `[실패] ${item.id.slice(0, 8)}… · ${item.device_id} · ${item.error_message || "FAILED"}`;
      }
      li.addEventListener("click", () => {
        list.querySelectorAll("li").forEach((el) => el.classList.remove("selected"));
        li.classList.add("selected");
        renderDetail(item);
      });
      list.appendChild(li);
    });
  } catch (err) {
    setMsg(msg, err.message);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  const msg = document.getElementById("review-message");
  document.getElementById("tab-unknown").addEventListener("click", () => loadQueue("unknown"));
  document.getElementById("tab-failed").addEventListener("click", () => loadQueue("failed"));

  async function confirmDecision(finalDecision, btn) {
    if (!selectedItem) return;
    const reason = document.getElementById("review-reason-input").value.trim();
    if (!reason) {
      setMsg(msg, "정정 사유를 입력하세요.");
      return;
    }
    btn.disabled = true;
    setMsg(msg, "");
    try {
      await apiFetch(`/api/v1/events/${selectedItem.id}/review/`, {
        method: "POST",
        body: JSON.stringify({ final_decision: finalDecision, review_reason: reason }),
      });
      document.getElementById("review-reason-input").value = "";
      setMsg(msg, `${finalDecision}로 최종 확정되었습니다.`, true);
      await loadQueue("unknown", true);
    } catch (err) {
      setMsg(msg, err.message);
      // 다른 관리자가 먼저 검토한 건(409) — 목록을 새로 불러와 이미 끝난 항목을 치운다 (메시지는 유지)
      if (err.code === "ALREADY_REVIEWED") await loadQueue("unknown", true);
    } finally {
      btn.disabled = false;
    }
  }

  document.getElementById("confirm-ok-btn").addEventListener("click", (e) => confirmDecision("OK", e.currentTarget));
  document.getElementById("confirm-ng-btn").addEventListener("click", (e) => confirmDecision("NG", e.currentTarget));

  document.getElementById("retry-job-btn").addEventListener("click", async (e) => {
    if (!selectedItem) return;
    const btn = e.currentTarget;
    btn.disabled = true;
    setMsg(msg, "");
    try {
      await apiFetch(`/api/v1/jobs/${selectedItem.id}/retry/`, { method: "POST" });
      setMsg(msg, "실패 작업 재시도 요청이 접수되었습니다.", true);
      await loadQueue("failed", true);
    } catch (err) {
      setMsg(msg, err.message);
    } finally {
      btn.disabled = false;
    }
  });

  const initialTab = new URLSearchParams(window.location.search).get("tab") === "failed" ? "failed" : "unknown";
  loadQueue(initialTab);
});
