/* SCR-06 품질 대시보드 (D-01 ~ D-08 · 관리자 전용)
 *
 * - 요약 숫자와 차트는 마지막 Data Mart 집계(MartSnapshot) 기준이다. [데이터 갱신]이 D-01 로 다시 집계한다.
 * - 실패 작업 표만 운영 DB 를 바로 읽는다(D-08 · 실시간).
 * - 기간 · 교대를 바꾸면 바로 다시 조회한다. 빠르게 여러 번 바꾸면 마지막 조건의 응답만 그린다.
 * - 판정 색은 앱 전체와 같다(common.css --fill-ok · --fill-ng · --fill-unknown). 색만으로 구분하지 않도록
 *   범례 · 글자 · 표로 보기를 함께 둔다.
 */
(() => {
  const API = "/api/v1";
  const SHIFT_KO = { OFF_SHIFT: "심야", DAY: "주간", NIGHT: "야간" };
  const VERDICTS = [
    { key: "ok", label: "정상 OK", fill: "--fill-ok" },
    { key: "ng", label: "불량 NG", fill: "--fill-ng" },
    { key: "unknown", label: "판정보류", fill: "--fill-unknown" },
  ];

  const $ = (id) => document.getElementById(id);
  const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const num = (n) => (n === null || n === undefined ? "—" : Number(n).toLocaleString("ko-KR"));
  const pct = (n) => (n === null || n === undefined ? "—" : `${Number(n).toFixed(1)}%`);
  const ms = (n) => (n === null || n === undefined ? "—" : n >= 1000 ? `${(n / 1000).toFixed(1)}초` : `${Math.round(n)}ms`);
  const kst = (iso, opts = {}) => new Date(iso).toLocaleString("ko-KR", { timeZone: "Asia/Seoul", hour12: false, ...opts });

  const hasChartLib = typeof window.Chart !== "undefined";   // CDN 을 못 받으면 표로 보여 준다
  const charts = {};
  const state = { seq: 0, failPage: 1 };

  // ── 메시지 ─────────────────────────────────────────
  function say(text, ok = false) {
    $("dashboard-message").textContent = text;
    $("dashboard-message").classList.toggle("ok", ok);
  }

  // ── 기간 ───────────────────────────────────────────
  const ymd = (d) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  function presetRange(kind) {
    const now = new Date();
    const to = ymd(now);
    if (kind === "today") return [to, to];
    if (kind === "7d") {
      const from = new Date(now);
      from.setDate(from.getDate() - 6);
      return [ymd(from), to];
    }
    if (kind === "month") return [to.slice(0, 8) + "01", to];
    return ["", ""];   // 전체
  }
  function markPreset(kind) {
    document.querySelectorAll("#dashboard-range button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.range === kind)));
  }
  function setRange(kind) {
    [$("dashboard-from").value, $("dashboard-to").value] = presetRange(kind);
    markPreset(kind);
  }

  function query(extra = {}) {
    const p = new URLSearchParams({
      from: $("dashboard-from").value, to: $("dashboard-to").value, shift: $("dashboard-shift").value, ...extra,
    });
    for (const [k, v] of [...p]) if (!v) p.delete(k);
    return p.toString();
  }
  const get = (path, extra) => apiFetch(`${API}${path}?${query(extra)}`);   // 실패 시 Error(message · code · status)

  // ── 차트 공통: 가는 막대 · 둥근 끝 · 막대 사이 2px · 흐린 격자 ──
  function baseOptions({ horizontal = true, stacked = false, legend = false } = {}) {
    const ink = css("--text-secondary");
    const valueAxis = { stacked, beginAtZero: true, grid: { color: css("--grid") }, border: { display: false },
                        ticks: { color: ink, precision: 0, callback: (v) => num(v) } };
    const catAxis = { stacked, grid: { display: false }, border: { color: css("--axis") }, ticks: { color: ink } };
    return {
      indexAxis: horizontal ? "y" : "x", maintainAspectRatio: false, animation: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { display: legend, position: "top", align: "start",
                  labels: { color: css("--text-primary"), boxWidth: 10, boxHeight: 10, useBorderRadius: true, borderRadius: 3, padding: 14 } },
        tooltip: { callbacks: { label: (c) => ` ${c.dataset.label}: ${num(c.raw)}` } },
      },
      scales: horizontal ? { x: valueAxis, y: catAxis } : { x: catAxis, y: valueAxis },
    };
  }
  function bars(fill, label, data, maxBarThickness = 22) {
    return { label, data, backgroundColor: css(fill), borderColor: css("--surface-1"), borderWidth: 2,
             borderSkipped: false, borderRadius: 4, maxBarThickness };
  }
  // 막대 수에 맞춰 높이를 정한다 (막대 1개에 280px 를 쓰지 않는다)
  function fitHeight(key, count, legend) {
    $(`dashboard-${key}-chart`).parentElement.style.height = `${Math.max(96, count * 40 + (legend ? 64 : 32))}px`;
  }
  function draw(key, config, hasData) {
    const box = $(`dashboard-${key}-chart`).parentElement;
    const empty = $(`dashboard-${key}-empty`);
    box.hidden = !hasData || !hasChartLib;
    if (empty) empty.style.display = hasData ? "none" : "block";
    charts[key]?.destroy();
    charts[key] = hasData && hasChartLib ? new Chart($(`dashboard-${key}-chart`), config) : null;
    if (hasData && !hasChartLib) box.closest(".panel").querySelector("details").open = true;
  }
  function table(id, head, rows) {
    $(id).innerHTML =
      `<thead><tr>${head.map(([h, cls]) => `<th class="${cls || ""}">${h}</th>`).join("")}</tr></thead>` +
      `<tbody>${rows.map((r) => `<tr>${r.map((c, i) => `<td class="${head[i][1] || ""}">${c}</td>`).join("")}</tr>`).join("")}</tbody>`;
  }
  const verdictHead = [["OK", "num"], ["NG", "num"], ["판정보류", "num"], ["전체", "num"], ["불량률", "num"]];
  const ngRate = (r) => (r.ok + r.ng ? (r.ng / (r.ok + r.ng)) * 100 : null);
  const verdictCells = (r) => [num(r.ok), num(r.ng), num(r.unknown), num(r.ok + r.ng + r.unknown), pct(ngRate(r))];

  // ── 1. 품질 요약 (D-03) ─────────────────────────────
  function renderSummary(s) {
    $("dashboard-ng-rate").textContent = pct(s.ng_rate_pct);
    $("dashboard-total").textContent = `검사 ${num(s.total)}건${s.shift ? ` · ${SHIFT_KO[s.shift]} 교대` : ""}`;

    const parts = VERDICTS.map((v) => ({ ...v, n: s[v.key] || 0 }));
    $("dashboard-mix").innerHTML = parts.filter((p) => p.n > 0)
      .map((p) => `<span style="flex:${p.n} 1 0;background:var(${p.fill})" title="${p.label} ${num(p.n)}건"></span>`).join("");
    $("dashboard-mix").setAttribute("aria-label", `판정 비율: ${parts.map((p) => `${p.label} ${num(p.n)}건`).join(", ")}`);
    $("dashboard-mix-legend").innerHTML = parts.map((p) =>
      `<li><span class="swatch" style="background:var(${p.fill})"></span>${p.label} <b>${num(p.n)}</b>` +
      `<span class="muted">${s.total ? `${((p.n / s.total) * 100).toFixed(1)}%` : ""}</span></li>`).join("");

    $("dashboard-unknown-rate").textContent = pct(s.unknown_rate_pct);
    // 비율과 건수만 오므로 정정 건수는 되돌려 계산한다 (검토 건수가 작아 반올림 오차 없음)
    const corrected = Math.round(((s.review_correction_rate_pct || 0) * s.reviewed_count) / 100);
    $("dashboard-unknown-sub").textContent = `판정보류 ${num(s.unknown)}건 · ` + (s.reviewed_count
      ? `관리자 검토 ${num(s.reviewed_count)}건 중 판정 정정 ${num(corrected)}건`
      : "관리자 검토 기록 없음");
    $("dashboard-fail-rate").textContent = pct(s.job_fail_rate_pct);
    $("dashboard-fail-sub").textContent = `실패 ${num(s.failed_job_count)}건 · 끝난 작업 ${num(s.finished_job_count)}건`;
    $("dashboard-ai-ms").textContent = ms(s.avg_ai_http_ms);
    $("dashboard-action-rate").textContent = pct(s.ng_action_rate_pct);
    $("dashboard-action-sub").textContent = s.ng
      ? `NG ${num(s.ng)}건 중 제거 · 재투입을 기록한 비율`
      : "NG 가 없어 조치할 것이 없어요";
  }
  function clearSummary() {
    for (const id of ["ng-rate", "unknown-rate", "fail-rate", "ai-ms", "action-rate"]) $(`dashboard-${id}`).textContent = "—";
    for (const id of ["unknown-sub", "fail-sub", "ai-sub", "action-sub"]) $(`dashboard-${id}`).textContent = "";
    $("dashboard-total").textContent = "검사 —건";
    $("dashboard-mix").innerHTML = "";
    $("dashboard-mix-legend").innerHTML = "";
  }

  // ── 2. 확인할 일 ───────────────────────────────────
  function renderAttention(s, fails, stale, shift) {
    const items = [];
    if (s && s.unknown > 0) items.push(`판정보류 <b>${num(s.unknown)}</b>건`);
    if (fails.open_count > 0) {
      items.push(`재시도 안 한 실패 작업 <b>${num(fails.open_count)}</b>건${shift ? " (모든 교대)" : ""}`);
    }
    const box = $("dashboard-attention");
    const staleNote = stale ? `<span class="muted">집계한 뒤 새 실패가 생겼어요. [데이터 갱신]을 누르면 위 숫자에도 반영돼요.</span>` : "";
    if (!items.length) {
      box.className = "attention";
      box.innerHTML = `<span class="icon" aria-hidden="true">✓</span><span>확인이 필요한 판정보류 · 실패 작업이 없어요.</span>${staleNote}`;
      return;
    }
    box.className = "attention todo";
    box.innerHTML = `<span class="icon" aria-hidden="true">!</span><span>확인이 필요해요</span>` +
      items.map((i) => `<span class="item">${i}</span>`).join("") + staleNote +
      `<span class="spacer"></span><a class="link-btn" href="/review/">판정 검토로 이동</a>`;
  }

  // ── 3. 교대 · 날짜 · 이물 · 장치 (D-04 ~ D-06) ─────────
  function renderShifts(d, shift) {
    $("dashboard-shift-panel").hidden = Boolean(shift);   // 교대 하나만 보면 비교할 게 없다
    const rows = d.by_shift;
    const opts = baseOptions({ stacked: true, legend: true });
    opts.plugins.tooltip.callbacks.title = (it) => {
      const r = rows[it[0].dataIndex];
      return `${SHIFT_KO[r.shift]} 교대 · 검사 ${num(r.total)}건 · 불량률 ${pct(r.ng_rate_pct)}`;
    };
    fitHeight("shift", rows.length, true);
    draw("shift", { type: "bar", options: opts, data: {
      labels: rows.map((r) => SHIFT_KO[r.shift]),
      datasets: VERDICTS.map((v) => bars(v.fill, v.label, rows.map((r) => r[v.key]))),
    } }, rows.some((r) => r.total > 0));
    table("dashboard-shift-table", [["교대"], ...verdictHead], rows.map((r) => [`${SHIFT_KO[r.shift]} (${r.shift})`, ...verdictCells(r)]));
  }

  function renderTrend(d) {
    const byDate = new Map();
    for (const r of d.rows) {
      const a = byDate.get(r.date) || { date: r.date, ok: 0, ng: 0, unknown: 0 };
      a.ok += r.ok; a.ng += r.ng; a.unknown += r.unknown;
      byDate.set(r.date, a);
    }
    const days = [...byDate.values()].sort((a, b) => a.date.localeCompare(b.date));
    const opts = baseOptions({ horizontal: false, stacked: true, legend: true });
    opts.scales.x.ticks.maxRotation = 0;
    opts.plugins.tooltip.callbacks.title = (it) => {
      const r = days[it[0].dataIndex];
      return `${r.date} · 검사 ${num(r.ok + r.ng + r.unknown)}건 · 불량률 ${pct(ngRate(r))}`;
    };
    $("dashboard-trend-panel").hidden = days.length < 2;   // 하루치면 추이가 없다 — 빈 칸을 두지 않는다
    $("dashboard-trend-chart").parentElement.style.height = "240px";
    draw("trend", { type: "bar", options: opts, data: {
      labels: days.map((r) => r.date.slice(5)),
      datasets: VERDICTS.map((v) => bars(v.fill, v.label, days.map((r) => r[v.key]), 28)),
    } }, days.length >= 2);
    table("dashboard-trend-table", [["날짜"], ...verdictHead], days.map((r) => [r.date, ...verdictCells(r)]));
  }

  function renderDefects(d) {
    $("dashboard-defect-sub").textContent = d.total
      ? `확정 이물 ${num(d.total)}개 · 확신도가 NG 기준 이상인 것만 세요`
      : "확신도가 NG 기준 이상인 이물 수";
    fitHeight("defect", d.items.length, false);
    draw("defect", { type: "bar", options: baseOptions(), data: {
      labels: d.items.map((i) => i.class_label_ko),
      datasets: [bars("--fill-neutral", "검출 수", d.items.map((i) => i.count))],
    } }, d.items.length > 0);
    table("dashboard-defect-table", [["클래스"], ["영문명"], ["검출 수", "num"]],
      d.items.map((i) => [`${i.class_id} ${esc(i.class_label_ko)}`, esc(i.class_name), num(i.count)]));
  }

  function renderDevices(d) {
    const items = d.items.map((i) => ({ ...i, ok: i.total - i.ng - i.unknown }));
    const opts = baseOptions({ stacked: true, legend: true });
    opts.plugins.tooltip.callbacks.title = (it) => {
      const i = items[it[0].dataIndex];
      return `${i.device_id} (${i.line_name}) · 검사 ${num(i.total)}건 · 판정보류율 ${pct(i.unknown_rate_pct)}`;
    };
    fitHeight("device", items.length, true);
    draw("device", { type: "bar", options: opts, data: {
      labels: items.map((i) => i.device_id),
      datasets: VERDICTS.map((v) => bars(v.fill, v.label, items.map((i) => i[v.key]))),
    } }, items.length > 0);
    table("dashboard-device-table", [["장치"], ["라인"], ...verdictHead],
      items.map((i) => [esc(i.device_id), esc(i.line_name), ...verdictCells(i)]));
  }

  function renderModels(d, shift) {
    $("dashboard-model-sub").textContent = shift
      ? "모델 통계는 교대를 나누지 않고 기간 전체로 세요"
      : "모델 버전별 추론 수와 평균 시간";
    if (!d.items.length) {
      $("dashboard-model-table").innerHTML = `<tbody><tr><td class="muted">이 기간에는 추론 기록이 없어요</td></tr></tbody>`;
    } else {
      table("dashboard-model-table",
        [["모델 · 버전"], ["추론 수", "num"], ["평균 응답", "num"], ["모델 추론", "num"]],
        d.items.map((i) => [`${esc(i.model_key)} <span class="muted">${esc(i.model_version)}</span>`,
                            num(i.event_count), ms(i.avg_ai_http_ms), ms(i.avg_inference_ms)]));
    }
    $("dashboard-ai-sub").textContent = shift
      ? "교대를 나누지 않은 기간 전체 값이에요"
      : d.items.length === 1
        ? `${d.items[0].model_version} · 모델 추론만 ${ms(d.items[0].avg_inference_ms)}`
        : "Django → AI 서버 왕복";
  }

  // 2열 격자에서 보이는 패널이 홀수면 마지막 패널이 한 줄을 다 쓴다 (교대 하나만 고르면 교대 패널이 빠져 홀수가 된다)
  function balanceGrid() {
    const panels = [...$("dashboard-grid").children].filter((p) => p.id !== "dashboard-trend-panel" && !p.hidden);
    panels.forEach((p, i) => p.classList.toggle("wide", panels.length % 2 === 1 && i === panels.length - 1));
  }

  // ── 4. 실패 작업 (D-08 · 실시간 · 교대 구분 없음) ──────────
  async function loadFailures() {
    const d = await get("/dashboard/failures/", { shift: "", page: state.failPage, page_size: 10 });
    if (!d.items.length) {
      $("dashboard-fail-table").innerHTML = `<tbody><tr><td class="muted">이 기간에는 실패한 작업이 없어요</td></tr></tbody>`;
    } else {
      // 내용 앞에 오류 코드가 한 번 더 붙어 오면("AI_INVALID_IMAGE: …") 오류 칸과 겹치므로 뗀다
      const detail = (i) => {
        const msg = String(i.error_message || "");
        const dup = i.error_code ? `${i.error_code}:` : null;
        return (dup && msg.startsWith(dup) ? msg.slice(dup.length).trim() : msg) || "-";
      };
      table("dashboard-fail-table", [["발생 시각"], ["교대"], ["장치"], ["오류"], ["내용"], ["재시도"]],
        d.items.map((i) => [
          kst(i.created_at, { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit" }),
          SHIFT_KO[i.shift], esc(i.device_id), `<code>${esc(i.error_code || "-")}</code>`,
          `<span title="요청 ID ${esc(i.request_id)}">${esc(detail(i))}</span>`,
          i.retried ? `<span class="muted">완료</span>` : `<span class="retry-open">필요</span>`,
        ]));
      $("dashboard-fail-table").querySelectorAll("td:nth-child(5)").forEach((td) => td.classList.add("msgcell"));
    }
    $("dashboard-fail-info").textContent = d.count ? `${d.page} / ${d.num_pages}쪽 · ${num(d.count)}건` : "";
    $("dashboard-fail-prev").disabled = d.page <= 1;
    $("dashboard-fail-next").disabled = d.page >= d.num_pages;
    return d;
  }

  // ── 조회 ───────────────────────────────────────────
  async function loadLatest() {
    const s = await apiFetch(`${API}/marts/latest/`);
    if (!s || s.id === null) {
      $("dashboard-last-gen").textContent = "아직 집계한 데이터가 없어요";
      return null;
    }
    const t = kst(s.generated_at, { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" });
    $("dashboard-last-gen").textContent = `${t} 집계 · 검사 결과 ${num(s.source_count)}건 기준`;
    return s;
  }

  async function loadAll() {
    const seq = ++state.seq;
    const from = $("dashboard-from").value, to = $("dashboard-to").value;
    if (from && to && from > to) { say("시작일이 종료일보다 늦어요."); return; }
    say(hasChartLib ? "" : "차트 도구를 불러오지 못해 표로 보여 드려요.");
    document.querySelector("main").setAttribute("aria-busy", "true");
    try {
      state.failPage = 1;
      const [latest, fails] = await Promise.all([loadLatest(), loadFailures()]);
      if (seq !== state.seq) return;
      if (!latest) {
        clearSummary();
        renderAttention(null, fails, false);
        say("아직 집계한 데이터가 없어요. [데이터 갱신]을 눌러 주세요.");
        return;
      }
      const shift = $("dashboard-shift").value;
      const [s, sh, dt, dv, md] = await Promise.all([
        get("/dashboard/summary/"), get("/dashboard/shifts/"), get("/dashboard/defect-types/"),
        get("/dashboard/devices/"), get("/dashboard/models/"),
      ]);
      if (seq !== state.seq) return;   // 그사이 조건이 바뀌었으면 이 응답은 버린다
      renderSummary(s);
      renderShifts(sh, shift);
      renderTrend(sh);
      renderDefects(dt);
      renderDevices(dv);
      renderModels(md, shift);
      balanceGrid();
      renderAttention(s, fails, !shift && fails.count > s.failed_job_count, shift);
    } catch (e) {
      if (seq !== state.seq) return;
      say(e.status === 403 ? "관리자만 볼 수 있어요. 관리자 계정으로 다시 로그인해 주세요." : `불러오지 못했어요: ${e.message}`);
    } finally {
      if (seq === state.seq) document.querySelector("main").removeAttribute("aria-busy");
    }
  }

  // ── 이벤트 ─────────────────────────────────────────
  document.querySelectorAll("#dashboard-range button").forEach((b) =>
    b.addEventListener("click", () => { setRange(b.dataset.range); loadAll(); }));
  for (const id of ["dashboard-from", "dashboard-to"]) {
    $(id).addEventListener("change", () => { markPreset(null); loadAll(); });
  }
  $("dashboard-shift").addEventListener("change", loadAll);
  $("dashboard-fail-prev").addEventListener("click", () => { state.failPage--; loadFailures().catch((e) => say(e.message)); });
  $("dashboard-fail-next").addEventListener("click", () => { state.failPage++; loadFailures().catch((e) => say(e.message)); });
  $("dashboard-refresh-btn").addEventListener("click", async () => {
    const btn = $("dashboard-refresh-btn");
    btn.disabled = true;
    btn.textContent = "집계 중…";
    say("");
    try {
      await apiFetch(`${API}/marts/refresh/`, { method: "POST" });
      await loadAll();
      say("최신 데이터로 다시 집계했어요.", true);
    } catch (e) {
      say(`갱신하지 못했어요: ${e.message} (이전 숫자는 그대로예요)`);
    } finally {
      btn.disabled = false;
      btn.textContent = "데이터 갱신";
    }
  });

  setRange("month");
  loadAll();
})();
