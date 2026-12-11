/* 공통 API 요청 함수 (07_공통개발규약.md 준수)
 * - /api/v1/ 은 JWT: localStorage 의 Access 를 Authorization: Bearer 헤더로 보낸다.
 * - Access 가 만료돼 401 이 오면 Refresh 로 한 번만 재발급받고 같은 요청을 다시 보낸다.
 * - 재발급도 실패하면 토큰을 지우고 로그인 화면(/login/?expired=1)으로 보낸다.
 * - 403(권한 부족)은 토큰 문제가 아니므로 재발급하지 않는다.
 * - 화면 접근 확인(guardPage): <body data-auth="user|staff"> 화면은 /api/v1/auth/me/ 로 로그인 · 관리자 여부를
 *   확인한 뒤에 보여 준다. 화면 제어일 뿐이고 실제 권한은 API 가 다시 검사한다 (5회차 STEP 08).
 * localStorage 는 교육용 저장 방식(5회차 가이드) — 운영에서는 HttpOnly 쿠키 등을 검토한다.
 */
const ACCESS_TOKEN_KEY = "access_token";
const REFRESH_TOKEN_KEY = "refresh_token";
// 토큰 없이 부르는 인증 API (만료된 토큰을 붙이면 401 로 막히므로 헤더를 넣지 않는다)
const REFRESH_URL = "/api/v1/auth/token/refresh/";   // A-03
const NO_TOKEN_URLS = ["/api/v1/auth/login/", "/api/v1/auth/signup/", REFRESH_URL];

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
      const res = await fetch(REFRESH_URL, {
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

// 로그인 뒤 돌아갈 주소 — 브라우저와 같은 방식(URL)으로 해석해 같은 사이트 경로만 받는다.
// 문자열 모양으로만 막으면 /<탭>/다른사이트 · /<줄바꿈>/다른사이트 가 통과한다 (브라우저는 탭 · 줄바꿈을 지우고 읽음).
// 다른 사이트 · 로그인 · 가입 화면 · 해석 실패 → 검사 화면
function safeNextPath(raw) {
  const fallback = "/inspection/";
  if (!raw || !raw.startsWith("/")) return fallback;
  let url;
  try {
    url = new URL(raw, window.location.origin);
  } catch (_) {
    return fallback;
  }
  if (url.origin !== window.location.origin) return fallback;
  if (url.pathname.startsWith("/login/") || url.pathname.startsWith("/signup/")) return fallback;
  return url.pathname + url.search + url.hash;
}

// 로그인 화면 주소 — 지금 보던 화면을 ?next= 로 넘겨 다시 로그인하면 그 화면으로 돌아온다
function loginUrl(expired) {
  const params = new URLSearchParams();
  if (expired) params.set("expired", "1");
  const here = window.location.pathname + window.location.search;
  if (safeNextPath(here) === here) params.set("next", here);   // 로그인 · 가입 화면 자신은 넘기지 않는다
  const qs = params.toString();
  return qs ? `/login/?${qs}` : "/login/";
}

// 토큰이 있었는데 재발급까지 실패했으면 "만료" 안내, 처음부터 없었으면 그냥 로그인 화면
// 동시에 실패한 요청이 여럿이어도 처음 한 번만 이동한다 (뒤 요청이 토큰을 이미 지운 상태로 덮어쓰지 않게)
let goingToLogin = false;
function goLogin() {
  if (goingToLogin) return;
  goingToLogin = true;
  const hadToken = Boolean(localStorage.getItem(REFRESH_TOKEN_KEY) || localStorage.getItem(ACCESS_TOKEN_KEY));
  clearTokens();
  window.location.href = loginUrl(hadToken);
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
  if (res.ok && options.asBlob) return res.blob();   // 검사 사진(I-07)처럼 JSON 이 아닌 응답. 오류는 아래에서 JSON 으로 읽는다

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

/* 화면 접근 확인 — 로그인 사용자 · 관리자만 보는 화면 (body data-auth) */
let currentUserPromise = null;
function getCurrentUser() {
  if (!currentUserPromise) currentUserPromise = apiFetch("/api/v1/auth/me/");
  return currentUserPromise;
}

async function guardPage() {
  const level = document.body.dataset.auth;          // public | user | staff
  if (level !== "user" && level !== "staff") return;
  if (!localStorage.getItem(ACCESS_TOKEN_KEY) && !localStorage.getItem(REFRESH_TOKEN_KEY)) {
    window.location.replace(loginUrl(false));         // 로그인 안 함 (보던 화면을 next 로)
    return;
  }
  let user;
  try {
    user = await getCurrentUser();                    // 401 이면 apiFetch 가 재발급 → 실패 시 로그인 화면
  } catch (_) {
    return;
  }
  if (level === "staff" && !user.is_staff) {
    window.location.replace("/inspection/");          // 작업자는 관리자 화면 대신 검사 화면 (05 공통 원칙)
    return;
  }
  const name = document.getElementById("nav-user-info");
  if (name) name.textContent = user.username;
  const role = document.getElementById("nav-role");
  if (role) {
    role.textContent = user.is_staff ? "관리자" : "작업자";
    role.classList.toggle("admin", Boolean(user.is_staff));
  }
  if (user.is_staff) document.querySelectorAll(".staff-only").forEach((el) => { el.hidden = false; });
  document.body.classList.add("auth-ok");
}

document.addEventListener("DOMContentLoaded", () => {
  guardPage();

  const logoutBtn = document.getElementById("logout-btn");
  if (logoutBtn) {
    logoutBtn.addEventListener("click", async () => {
      logoutBtn.disabled = true;
      try {
        // A-06: 서버가 Refresh 를 블랙리스트에 올려 재발급에 못 쓰게 한다
        await apiFetch("/api/v1/auth/logout/", {
          method: "POST",
          body: JSON.stringify({ refresh: localStorage.getItem(REFRESH_TOKEN_KEY) }),
        });
      } catch (_) {
        // 토큰이 이미 만료됐어도 아래에서 지우고 로그인 화면으로 간다
      }
      clearTokens();                                                     // JWT 삭제 = 로그아웃 (5회차 STEP 10)
      window.location.href = "/login/";
    });
  }
});
