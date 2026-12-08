/* 공통 Session + CSRF API 요청 함수 (07_공통개발규약.md 준수) */
function getCookie(name) {
  const cookies = document.cookie ? document.cookie.split(";") : [];
  for (const raw of cookies) {
    const c = raw.trim();
    if (c.startsWith(name + "=")) {
      return decodeURIComponent(c.slice(name.length + 1));
    }
  }
  return "";
}

async function apiFetch(url, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = Object.assign({ Accept: "application/json" }, options.headers || {});

  if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (!["GET", "HEAD", "OPTIONS", "TRACE"].includes(method)) {
    const csrf = getCookie("csrftoken");
    if (csrf) headers["X-CSRFToken"] = csrf;
  }

  const res = await fetch(url, {
    credentials: "same-origin",
    ...options,
    method,
    headers,
  });

  if (res.status === 204) return null;

  let data = null;
  try {
    data = await res.json();
  } catch (_) {
    data = null;
  }

  if (!res.ok) {
    let msg = `요청 실패 (HTTP ${res.status})`;
    if (data) {
      if (typeof data.message === "string") msg = data.message;
      else if (typeof data.detail === "string") msg = data.detail;
      else {
        const firstKey = Object.keys(data)[0];
        if (firstKey) {
          const val = data[firstKey];
          msg = Array.isArray(val) ? String(val[0]) : String(val);
        }
      }
    }
    const err = new Error(msg);
    err.status = res.status;
    err.code = data && data.error ? data.error : null;
    err.data = data;
    throw err;
  }

  return data;
}

function setMsg(el, text, isOk = false) {
  if (!el) return;
  el.textContent = text || "";
  el.classList.toggle("ok", Boolean(isOk));
}

function formatKst(iso) {
  if (!iso) return "-";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("ko-KR", { hour12: false });
}

document.addEventListener("DOMContentLoaded", () => {
  const logoutBtn = document.getElementById("logout-btn");
  if (logoutBtn) {
    logoutBtn.addEventListener("click", async () => {
      logoutBtn.disabled = true;
      try {
        await apiFetch("/api/v1/auth/logout/", { method: "POST" });
      } catch (_) {
        // 세션 만료 상태여도 로그인 화면으로 이동
      } finally {
        window.location.href = "/login/";
      }
    });
  }
});
