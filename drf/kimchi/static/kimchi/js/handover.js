/* SCR-05 교대 인수인계 보고서 (H-01, H-02, H-03) */
let currentNoteId = null;
let loadedKey = null;   // 마지막으로 조회에 성공한 날짜 · 교대 · 라인

// 지금 화면에서 고른 조건을 한 줄로 만든다 (예: 2026-12-14|DAY|LINE1)
function handoverKey() {
  return ["handover-date", "handover-shift", "handover-line"]
    .map((id) => document.getElementById(id).value)
    .join("|");
}

async function loadLines() {
  const lines = await apiFetch("/api/v1/lines/");
  const sel = document.getElementById("handover-line");
  sel.textContent = "";
  const seen = new Set();
  lines.forEach((d) => {
    if (seen.has(d.line_name)) return;
    seen.add(d.line_name);
    const opt = document.createElement("option");
    opt.value = d.line_name;
    opt.textContent = d.line_name;
    sel.appendChild(opt);
  });
}

// 카드 아래 "미처리 N건": 판정보류 · 실패 건수는 교대 기록이라 그대로 두고, 아직 처리할 것만 따로 보여 준다.
function renderOpenLeft(id, total, open) {
  const el = document.getElementById(id);
  if (!el) return;
  if (!total) { el.textContent = ""; el.classList.remove("has-open"); return; }
  el.textContent = open ? `미처리 ${open}건` : "모두 처리됨";
  el.classList.toggle("has-open", Boolean(open));
}

// 특이사항 "처리" 칸: OPEN → 미처리, REVIEWED → 검토 완료 → OK/NG, RETRIED → 재시도 → 새 작업 상태
function issueStatusCell(it) {
  const td = document.createElement("td");
  if (!it.status || it.status === "OPEN") {
    const span = document.createElement("span");
    span.className = "open-left has-open";
    span.textContent = "미처리";
    td.appendChild(span);
    return td;
  }
  const label = document.createElement("span");
  label.textContent = it.status === "REVIEWED" ? "검토 완료 → " : "재시도 → ";
  const badge = document.createElement("span");
  badge.className = `badge ${it.result || ""}`;
  badge.textContent = it.result || "-";
  td.append(label, badge);
  if (it.handled_by) {
    const who = document.createElement("div");
    who.className = "muted";
    who.textContent = it.handled_by;
    td.appendChild(who);
  }
  return td;
}

async function loadHandover(preserveMsg = false) {
  const btn = document.getElementById("handover-search-btn");
  const msg = document.getElementById("handover-message");
  btn.disabled = true;
  if (!preserveMsg) setMsg(msg, "");
  try {
    const params = new URLSearchParams();
    const d = document.getElementById("handover-date").value;
    const s = document.getElementById("handover-shift").value;
    const l = document.getElementById("handover-line").value;
    if (d) params.set("date", d);
    if (s) params.set("shift", s);
    if (l) params.set("line", l);

    const data = await apiFetch(`/api/v1/handover/?${params.toString()}`);
    document.getElementById("handover-date").value = data.date;
    document.getElementById("handover-shift").value = data.shift;
    if (data.line) document.getElementById("handover-line").value = data.line;
    loadedKey = handoverKey();

    const c = data.cards || {};
    document.getElementById("ho-total").textContent = `${c.total ?? 0}건`;
    document.getElementById("ho-ok").textContent = `${c.ok ?? 0}건`;
    document.getElementById("ho-ng").textContent = `${c.ng ?? 0}건`;
    document.getElementById("ho-unk").textContent = `${c.unknown ?? 0}건`;
    document.getElementById("ho-rate").textContent = c.ng_rate_pct != null ? `${c.ng_rate_pct}%` : "-";
    document.getElementById("ho-fail").textContent = `${c.failed_job ?? 0}건`;
    renderOpenLeft("ho-unk-open", c.unknown, c.unknown_open);
    renderOpenLeft("ho-fail-open", c.failed_job, c.failed_open);

    const topBody = document.getElementById("handover-top-defects");
    topBody.textContent = "";
    const top = data.top_defects || [];
    if (!top.length) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 3;
      td.className = "muted";
      td.textContent = "검출된 확정 이물이 없습니다.";
      tr.appendChild(td);
      topBody.appendChild(tr);
    } else {
      top.forEach((item, idx) => {
        const tr = document.createElement("tr");
        [String(idx + 1), item.class_label_ko, `${item.count}개`].forEach((v) => {
          const td = document.createElement("td");
          td.textContent = v;
          tr.appendChild(td);
        });
        topBody.appendChild(tr);
      });
    }

    const issBody = document.getElementById("handover-issues");
    issBody.textContent = "";
    const issues = data.issues || [];
    if (!issues.length) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 5;
      td.className = "muted";
      td.textContent = "특이사항이 없습니다.";
      tr.appendChild(td);
      issBody.appendChild(tr);
    } else {
      issues.forEach((it) => {
        const tr = document.createElement("tr");
        [it.time, it.type, it.device_id, it.message].forEach((v) => {
          const td = document.createElement("td");
          td.textContent = v;
          tr.appendChild(td);
        });
        tr.appendChild(issueStatusCell(it));
        if (it.status && it.status !== "OPEN") tr.classList.add("handled");
        issBody.appendChild(tr);
      });
    }

    const noteInput = document.getElementById("handover-note-input");
    const noteMeta = document.getElementById("handover-note-meta");
    const confirmBtn = document.getElementById("handover-confirm-btn");
    if (data.note) {
      currentNoteId = data.note.id;
      noteInput.value = data.note.text || "";
      const conf = data.note.confirmed_by ? ` | 확인: ${data.note.confirmed_by} (${formatKst(data.note.confirmed_at)})` : " | 미확인";
      noteMeta.textContent = `작성: ${data.note.written_by || "-"} (${formatKst(data.note.written_at)})${conf}`;
      if (confirmBtn) confirmBtn.disabled = Boolean(data.note.confirmed_at);
    } else {
      currentNoteId = null;
      noteInput.value = "";
      noteMeta.textContent = "작성된 메모 없음";
      if (confirmBtn) confirmBtn.disabled = true;
    }
  } catch (err) {
    setMsg(msg, err.message);
  } finally {
    btn.disabled = false;
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  const msg = document.getElementById("handover-message");
  try {
    await loadLines();
    await loadHandover();
  } catch (err) {
    setMsg(msg, err.message);
  }

  document.getElementById("handover-search-btn").addEventListener("click", () => loadHandover(false));

  document.getElementById("handover-save-btn").addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    // 조건만 바꾸고 조회하지 않은 채 저장하면, 보고 있던 메모가 다른 날짜 · 교대 · 라인의 메모를 덮어쓴다
    if (handoverKey() !== loadedKey) {
      setMsg(msg, "조회 조건이 바뀌었습니다. 원래 조건으로 되돌리거나 [조회] 후 다시 작성하세요.");
      return;
    }
    const note = document.getElementById("handover-note-input").value.trim();
    if (!note) {
      setMsg(msg, "인수인계 메모 내용을 입력하세요.");
      return;
    }
    btn.disabled = true;
    setMsg(msg, "");
    try {
      await apiFetch("/api/v1/handover/", {
        method: "POST",
        body: JSON.stringify({
          date: document.getElementById("handover-date").value,
          shift: document.getElementById("handover-shift").value,
          line: document.getElementById("handover-line").value,
          note,
        }),
      });
      setMsg(msg, "인수인계 메모가 저장되었습니다.", true);
      await loadHandover(true);
    } catch (err) {
      setMsg(msg, err.message);
    } finally {
      btn.disabled = false;
    }
  });

  const confirmBtn = document.getElementById("handover-confirm-btn");
  if (confirmBtn) {
    confirmBtn.addEventListener("click", async () => {
      if (!currentNoteId) return;
      confirmBtn.disabled = true;
      setMsg(msg, "");
      try {
        await apiFetch(`/api/v1/handover/${currentNoteId}/confirm/`, { method: "POST" });
        setMsg(msg, "관리자 확인이 기록되었습니다.", true);
        await loadHandover(true);
      } catch (err) {
        setMsg(msg, err.message);
        // 다른 관리자가 먼저 확인한 경우(409) — 누가 확인했는지 보이도록 다시 불러온다 (버튼은 계속 잠김)
        if (err.code === "ALREADY_CONFIRMED") await loadHandover(true);
        else confirmBtn.disabled = false;
      }
    });
  }
});
