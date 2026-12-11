/* 공통 API 요청 함수 (07_공통개발규약.md 준수)
 * - /api/v1/ 은 JWT: localStorage 의 Access 를 Authorization: Bearer 헤더로 보낸다.
 * - Access 가 만료돼 401 이 오면 Refresh 로 한 번만 재발급받고 같은 요청을 다시 보낸다.
 * - 재발급도 실패하면 토큰을 지우고 로그인 화면(/login/?expired=1)으로 보낸다.
 * - 403(권한 부족)은 토큰 문제가 아니므로 재발급하지 않는다.
 * localStorage 는 교육용 저장 방식(5회차 가이드) — 운영에서는 HttpOnly 쿠키 등을 검토한다.
 */
const ACCESS_TOKEN_KEY = "access_token";
const REFRESH_TOKEN_KEY = "refresh_token";
// 토큰 없이 부르는 인증 API (만료된 토큰을 붙이면 401 로 막히므로 헤더를 넣지 않는다)
const NO_TOKEN_URLS = ["/api/v1/auth/login/", "/api/v1/auth/signup/", "/api/v1/auth/refresh/"];

function saveTokens({ access, refresh }) {
  if (access) localStorage.setItem(ACCESS_TOKEN_KEY, access);
  if (refresh) localStorage.setItem(REFRESH_TOKEN_KEY, refresh);
}

function clearTokens() {
  localStorage.removeItem(ACCESS_TOKEN_KEY);
  localStorage.removeItem(REFRESH_TOKEN_KEY);
}

// 여러 요청이 동시에 401 을 받아도 재발급은 한 번만 (같은 Promise 를 같이 기다린다)
let refreshing = null;
function refreshAccessToken() {
  if (!refreshing) {
    refreshing = (async () => {
      const refresh = localStorage.getItem(REFRESH_TOKEN_KEY);
      if (!refresh) return false;
      const res = await fetch("/api/v1/auth/refresh/", {
        method: "POST",
        credentials: "same-origin",
        headers: { Accept: "application/json", "Content-Type": "application/json" },
        body: JSON.stringify({ refresh }),
      });
      if (!res.ok) return false;
      saveTokens(await res.json());
      return true;
    })()
      .catch(() => false)
      .finally(() => { refreshing = null; });
  }
  return refreshing;
}

function goLogin() {
  clearTokens();
  window.location.href = "/login/?expired=1";
}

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

async function apiFetch(url, options = {}, retried = false) {
  const method = (options.method || "GET").toUpperCase();
  const headers = Object.assign({ Accept: "application/json" }, options.headers || {});
  const needsToken = !NO_TOKEN_URLS.some((u) => url.startsWith(u));
  const access = localStorage.getItem(ACCESS_TOKEN_KEY);
  if (needsToken && access) headers.Authorization = `Bearer ${access}`;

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

  // Access 만료 · 없음 → Refresh 로 한 번만 재발급 후 같은 요청을 다시 보낸다 (retried 로 무한 반복 방지)
  if (res.status === 401 && needsToken) {
    if (!retried && (await refreshAccessToken())) {
      return apiFetch(url, options, true);
    }
    goLogin();
    const err = new Error("로그인이 만료되었습니다. 다시 로그인하세요.");
    err.status = 401;
    throw err;
  }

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
    err.code = data ? data.code || data.error || null : null;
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
        await apiFetch("/api/v1/auth/logout/", { method: "POST" });   // 화면 세션 종료
        clearTokens();                                                   // JWT 삭제 (5회차 STEP 10)
        window.location.href = "/login/";
      } catch (_) {
        // 토큰이 이미 만료됐으면 apiFetch 가 토큰을 지우고 로그인 화면으로 보낸다
        goLogin();
      }
    });
  }
});
