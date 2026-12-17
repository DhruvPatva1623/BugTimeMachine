// Bug Time Machine dashboard: shell, history router, workspace scope.
import { icon } from "./icons.js";
import { esc, bindCopy } from "./ui.js";
import { renderInbox } from "./views/inbox.js";
import { renderSnapshot } from "./views/snapshot.js";
import { renderReplays } from "./views/replays.js";
import { renderPrivacy } from "./views/privacy.js";

const ENV_KEY = "bugtime.scope.v1";
const state = {
  service: "orders-api",
  env: "prod",
  services: { "orders-api": ["prod", "staging"] },
};
try {
  const saved = JSON.parse(localStorage.getItem(ENV_KEY) || "null");
  if (saved?.service && saved?.env) {
    state.service = saved.service;
    state.env = saved.env;
  }
} catch {
  /* storage may be blocked; defaults are fine */
}

const routes = [
  { re: /^\/$/, nav: "inbox", title: "Inbox", view: renderInbox },
  { re: /^\/snapshots\/([A-Za-z0-9]+)$/, nav: "inbox", title: "Snapshot", view: renderSnapshot },
  { re: /^\/replays$/, nav: "replays", title: "Replays", view: renderReplays },
  { re: /^\/privacy$/, nav: "privacy", title: "Privacy", view: renderPrivacy },
];

let renderToken = 0;
let currentPath = "";
let main;
let envWrap;
let envSwitch;
let envMenu;

function boot() {
  document.getElementById("app").innerHTML = shell();
  main = document.getElementById("main");
  envWrap = document.getElementById("env-wrap");
  envSwitch = document.getElementById("env-switch");
  envMenu = document.getElementById("env-menu");

  bindCopy(document);
  bindShell();
  updateScopeUI();
  renderRoute();
}

function shell() {
  return `
  <div class="app">
    <aside class="sidebar" aria-label="Workspace">
      <a class="brand" href="/" data-link aria-label="Bug Time Machine home">
        <span class="brand-mark">${icon("clock-counter-clockwise", 20)}</span>
        <span class="brand-name">Bug Time Machine</span>
      </a>

      <div class="env-wrap" id="env-wrap">
        <button class="env-switch" id="env-switch" type="button" aria-haspopup="true" aria-expanded="false" aria-label="Switch environment">
          <span class="env-service">${icon("lightning", 16)}<span class="env-service-name">orders-api</span></span>
          <span class="env-service"><span class="env-chip" id="env-chip">prod</span>${icon("caret-down", 14)}</span>
        </button>
        <div class="env-menu" id="env-menu" role="menu" aria-label="Environments"></div>
      </div>

      <nav class="nav" aria-label="Main">
        <a class="nav-item" href="/" data-link data-nav="inbox">
          ${icon("bug", 18)}<span class="nav-label">Inbox</span><span class="nav-badge" id="nav-inbox-count" hidden></span>
        </a>
        <a class="nav-item" href="/replays" data-link data-nav="replays">
          ${icon("clock-counter-clockwise", 18)}<span class="nav-label">Replays</span>
        </a>
        <a class="nav-item" href="/privacy" data-link data-nav="privacy">
          ${icon("shield-check", 18)}<span class="nav-label">Privacy</span>
        </a>
      </nav>

      <div class="side-status">
        <div class="status-row"><span class="pulse-dot" aria-hidden="true"></span>Capture is on</div>
        <div class="status-line" id="status-scope">orders-api / prod</div>
        <div class="status-meta" id="status-ruleset">ruleset 2026.12.1</div>
        <div class="status-foot">${icon("info", 14)}<span>Local demo data · mock API</span></div>
      </div>
    </aside>
    <div class="main-col">
      <main class="main" id="main" tabindex="-1"></main>
    </div>
  </div>`;
}

// ------------------------------------------------------------------ scope, env

function persistScope() {
  try {
    localStorage.setItem(ENV_KEY, JSON.stringify({ service: state.service, env: state.env }));
  } catch {
    /* ignore */
  }
}

function updateScopeUI() {
  const chip = document.getElementById("env-chip");
  const name = document.querySelector(".env-service-name");
  const status = document.getElementById("status-scope");
  if (chip) chip.textContent = state.env;
  if (name) name.textContent = state.service;
  if (status) status.textContent = `${state.service} / ${state.env}`;
}

function menuEntries() {
  const out = [];
  for (const [svc, envs] of Object.entries(state.services || {})) {
    for (const env of envs || []) out.push([svc, env]);
  }
  if (!out.length) out.push([state.service, state.env]);
  return out;
}

function renderEnvMenu() {
  envMenu.innerHTML = menuEntries()
    .map(([svc, env]) => {
      const current = svc === state.service && env === state.env;
      return `<button class="env-option" type="button" role="menuitemradio" aria-checked="${current}" data-svc="${esc(svc)}" data-env="${esc(env)}">
        <span><span class="mono">${esc(svc)}</span> <span class="env-chip">${esc(env)}</span></span>${current ? icon("check", 16) : ""}
      </button>`;
    })
    .join("");
}

function setEnvMenu(open) {
  envWrap.classList.toggle("is-open", open);
  envSwitch.setAttribute("aria-expanded", String(open));
  if (open) renderEnvMenu();
}

function closeEnvMenu() {
  if (envWrap && envWrap.classList.contains("is-open")) setEnvMenu(false);
}

function bindShell() {
  envSwitch.addEventListener("click", (event) => {
    event.stopPropagation();
    setEnvMenu(!envWrap.classList.contains("is-open"));
  });

  envMenu.addEventListener("click", (event) => {
    const option = event.target.closest("[data-svc]");
    if (!option) return;
    const svc = option.dataset.svc;
    const env = option.dataset.env;
    closeEnvMenu();
    if (svc === state.service && env === state.env) return;
    state.service = svc;
    state.env = env;
    persistScope();
    updateScopeUI();
    if (normalizePath(location.pathname).startsWith("/snapshots/")) navigate("/");
    else renderRoute();
  });

  document.addEventListener("click", (event) => {
    if (!envWrap.contains(event.target)) closeEnvMenu();
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      closeEnvMenu();
      return;
    }
    if (event.key === "/" && !event.metaKey && !event.ctrlKey && !event.altKey && !isTypingTarget(event.target)) {
      const search = document.getElementById("search-input");
      if (search && main.contains(search)) {
        event.preventDefault();
        search.focus();
        if (typeof search.select === "function") search.select();
      }
    }
  });
}

function isTypingTarget(target) {
  if (!(target instanceof Element)) return false;
  const tag = target.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || target.isContentEditable;
}

// -------------------------------------------------------------------- router

function normalizePath(pathname) {
  const cleaned = pathname.replace(/\/+$/, "");
  return cleaned === "" ? "/" : cleaned;
}

const ctx = {
  state,
  navigate,
  isCurrent: (token) => token === renderToken,
  setBadge(count) {
    const el = document.getElementById("nav-inbox-count");
    if (!el) return;
    const n = Number(count);
    if (count == null || Number.isNaN(n)) {
      el.hidden = true;
      return;
    }
    el.hidden = false;
    el.textContent = String(n);
    const link = el.closest(".nav-item");
    if (link) link.setAttribute("aria-label", `Inbox, ${n} open ${n === 1 ? "signature" : "signatures"}`);
  },
  setRuleset(version) {
    const el = document.getElementById("status-ruleset");
    if (el) el.textContent = `ruleset ${version || "unknown"}`;
  },
  syncServices(services) {
    if (!services || typeof services !== "object") return false;
    state.services = services;
    const envs = services[state.service];
    if (Array.isArray(envs) && envs.includes(state.env)) return false;
    const svc = Object.keys(services).find((name) => Array.isArray(services[name]) && services[name].length);
    if (!svc) return false;
    state.service = svc;
    state.env = services[svc][0];
    persistScope();
    updateScopeUI();
    return true;
  },
};

function navigate(to, { replace = false } = {}) {
  const url = new URL(to, location.origin);
  if (url.origin !== location.origin) {
    location.href = to;
    return;
  }
  const same = url.pathname === location.pathname && url.search === location.search && url.hash === location.hash;
  if (!same) {
    history[replace ? "replaceState" : "pushState"]({}, "", url.pathname + url.search + url.hash);
  }
  renderRoute();
}

async function renderRoute() {
  const path = normalizePath(location.pathname);
  const token = ++renderToken;
  const route = routes.find((r) => r.re.test(path));
  const params = route ? path.match(route.re).slice(1) : [];

  setActiveNav(route ? route.nav : null);
  document.title = `${route ? route.title : "Page not found"} · Bug Time Machine`;
  closeEnvMenu();
  if (path !== currentPath) window.scrollTo(0, 0);
  currentPath = path;

  if (!route) {
    main.innerHTML = notFoundView();
    return;
  }
  try {
    await route.view(main, { params, ctx, token, path });
  } catch (error) {
    console.error(error);
    if (token === renderToken) main.innerHTML = crashView(error?.message || "Unexpected error");
  }
}

function setActiveNav(key) {
  document.querySelectorAll(".nav-item").forEach((link) => {
    const active = link.dataset.nav === key;
    link.classList.toggle("is-active", active);
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
}

document.addEventListener("click", (event) => {
  if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  const link = event.target.closest("a[data-link]");
  if (!link) return;
  const href = link.getAttribute("href");
  if (!href || /^(https?:|mailto:|tel:)/.test(href)) return;
  event.preventDefault();
  navigate(href);
});

window.addEventListener("popstate", () => renderRoute());

// ---------------------------------------------------------------- fallbacks

function notFoundView() {
  return `
  <div class="view">
    <div class="notfound">
      <div class="nf-code">404 · LOST IN TIME</div>
      <h1 class="page-title">This timeline does not exist.</h1>
      <p class="page-sub">The page you asked for is not part of Bug Time Machine. Head back to the inbox and pick a crash to inspect.</p>
      <a class="btn btn-primary" href="/" data-link>${icon("arrow-left", 16)}Back to inbox</a>
    </div>
  </div>`;
}

function crashView(message) {
  return `
  <div class="view">
    <div class="panel">
      <div class="state-block">
        <span class="state-icon is-coral">${icon("warning-circle", 24)}</span>
        <h1 class="state-title">This view crashed on the way here</h1>
        <p class="state-copy">Reload the page to try again. If it keeps happening, check the browser console for details.</p>
        <p class="state-detail">${esc(message)}</p>
        <button class="btn btn-primary" type="button" data-reload>${icon("arrow-clockwise", 16)}Reload</button>
      </div>
    </div>
  </div>`;
}

document.addEventListener("click", (event) => {
  if (event.target.closest("[data-reload]")) location.reload();
});

boot();
