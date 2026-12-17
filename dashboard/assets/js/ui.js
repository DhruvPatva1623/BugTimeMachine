// Shared UI helpers: escaping, formatting, badges, toasts, clipboard.
import { icon } from "./icons.js";

export function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

const dtfDateTime = new Intl.DateTimeFormat(undefined, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
const dtfClock = new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit", second: "2-digit" });
const dtfFull = new Intl.DateTimeFormat(undefined, {
  day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit", second: "2-digit", timeZoneName: "short",
});

export function fmtDateTime(iso) {
  if (!iso) return "";
  return dtfDateTime.format(new Date(iso)).replace(/\b(am|pm)\b/i, (m) => m.toLowerCase());
}
export function fmtClock(iso) {
  if (!iso) return "";
  return dtfClock.format(new Date(iso)).replace(/\b(am|pm)\b/i, (m) => m.toLowerCase());
}
export function fmtFull(iso) {
  if (!iso) return "";
  return dtfFull.format(new Date(iso));
}
export function relTime(iso, now = Date.now()) {
  if (!iso) return "";
  const diff = (new Date(iso).getTime() - now) / 1000;
  if (diff > 45) {
    if (diff < 3600) return `in ${Math.max(1, Math.round(diff / 60))}m`;
    if (diff < 86400) return `in ${Math.round(diff / 3600)}h`;
    return `in ${Math.round(diff / 86400)}d`;
  }
  const ago = -diff;
  if (ago < 45) return "just now";
  if (ago < 3600) return `${Math.max(1, Math.round(ago / 60))}m ago`;
  if (ago < 86400) return `${Math.round(ago / 3600)}h ago`;
  return `${Math.round(ago / 86400)}d ago`;
}
export function fmtDuration(ms) {
  return `${(Number(ms) / 1000).toFixed(2)} s`;
}
export function fmtBytes(n) {
  const v = Number(n) || 0;
  return v < 1024 ? `${v} B` : `${(v / 1024).toFixed(1)} KB`;
}
export function plural(n, one, many = `${one}s`) {
  return `${n} ${n === 1 ? one : many}`;
}
export function humanize(value) {
  return String(value ?? "").replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
}
export function initials(name) {
  const parts = String(name || "?").trim().split(/[\s._-]+/).filter(Boolean);
  return ((parts[0]?.[0] || "?") + (parts[1]?.[0] || "")).toUpperCase();
}

// ------------------------------------------------------------------ metadata

export const STATE_META = {
  open: { label: "Open", tone: "coral" },
  regressed: { label: "Regressed", tone: "amber" },
  resolved: { label: "Resolved", tone: "mint" },
};
export const OUTCOME_META = {
  reproduced: { label: "Reproduced", tone: "mint", icon: "seal-check" },
  different_error: { label: "Different error", tone: "amber", icon: "arrows-left-right" },
  no_error: { label: "No error", tone: "muted", icon: "minus-circle" },
  setup_failed: { label: "Setup failed", tone: "coral", icon: "warning-circle" },
};
export const STATUS_META = {
  new: { label: "New", tone: "ice" },
  reproduced: { label: "Reproduced", tone: "mint" },
  not_reproducible: { label: "Not reproduced", tone: "amber" },
};
export const ACTION_META = {
  faked: { label: "Faked", tag: "tag-ice" },
  dropped: { label: "Dropped", tag: "tag-coral" },
  truncated: { label: "Shortened", tag: "tag-muted" },
  kept: { label: "Kept", tag: "tag-mint" },
};

export function badge(meta) {
  if (!meta) return "";
  return `<span class="badge tone-${meta.tone}"><span class="dot"></span>${esc(meta.label)}</span>`;
}
export function stateBadge(state) {
  return badge(STATE_META[state] || { label: humanize(state), tone: "muted" });
}
export function outcomeBadge(outcome) {
  return badge(OUTCOME_META[outcome] || { label: humanize(outcome), tone: "muted" });
}
export function statusBadge(status) {
  return badge(STATUS_META[status] || { label: humanize(status), tone: "muted" });
}
export function actionTag(action) {
  const meta = ACTION_META[action] || { label: humanize(action), tag: "tag-muted" };
  return `<span class="tag ${meta.tag}">${esc(meta.label)}</span>`;
}
export function routeChip(route) {
  const text = String(route || "").trim();
  if (!text) return "";
  const idx = text.indexOf(" ");
  if (idx === -1) return `<span class="route">${esc(text)}</span>`;
  return `<span class="route"><span class="route-method">${esc(text.slice(0, idx))}</span>${esc(text.slice(idx + 1))}</span>`;
}

const RULE_LABELS = {
  "default.string": "Unlisted text fields",
  "name.name": "Names",
  "name.email": "Email addresses",
  "name.phone": "Phone numbers",
  "name.address": "Addresses",
  "name.ip": "IP addresses",
  "name.card": "Card numbers",
  "name.upi": "UPI IDs",
  "name.aadhaar": "Aadhaar numbers",
  "name.pan": "PAN",
  "name.date": "Dates of birth",
  "secret.name": "Secrets in headers and keys",
  "secret.cookie": "Session cookies",
  "header.user_agent": "User agent strings",
  "message": "Error messages",
};
const RULE_DESC = {
  "default.string": "Any string not on the allowlist becomes a fake of the same shape.",
  "name.name": "Fields named like name, card_holder or full_name.",
  "name.email": "Fields named like email or e_mail.",
  "name.phone": "Fields named like phone, mobile or contact number.",
  "name.address": "Address, city, state and pincode fields.",
  "name.ip": "IP addresses in headers and request context.",
  "name.card": "Card numbers stay Luhn valid after faking.",
  "name.upi": "UPI IDs keep their handle@psp structure.",
  "name.aadhaar": "Aadhaar numbers stay Verhoeff valid after faking.",
  "name.pan": "PAN shaped identifiers.",
  "name.date": "Dates of birth and similar date fields.",
  "secret.name": "Auth headers, cookies, tokens, passwords and API keys.",
  "secret.cookie": "The whole cookie jar is removed before upload.",
  "header.user_agent": "Shortened so it cannot act as a fingerprint.",
  "message": "Values seen in the request are swapped, then patterns scrubbed.",
};
export function ruleLabel(rule) {
  if (RULE_LABELS[rule]) return RULE_LABELS[rule];
  if (rule.startsWith("name.")) return "Sensitive fields";
  if (rule.startsWith("secret.")) return "Secrets";
  if (rule.startsWith("pattern.")) return "Pattern matches";
  if (rule.startsWith("header.")) return "Headers";
  if (rule.startsWith("number.")) return "Long numbers";
  if (rule.startsWith("default.")) return "Unlisted values";
  return humanize(rule);
}
export function ruleDesc(rule) {
  return RULE_DESC[rule] || "Matched by the redaction ruleset before the snapshot was written.";
}

// ------------------------------------------------------------- toast, copy

let toastTimer = null;
export function toast(message) {
  let el = document.getElementById("toast");
  if (!el) {
    el = document.createElement("div");
    el.id = "toast";
    el.className = "toast";
    el.setAttribute("role", "status");
    el.setAttribute("aria-live", "polite");
    document.body.appendChild(el);
  }
  el.textContent = message;
  el.classList.add("is-visible");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("is-visible"), 2200);
}

export async function copyText(text, message = "Copied to clipboard") {
  try {
    await navigator.clipboard.writeText(text);
    toast(message);
  } catch {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.top = "-1000px";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand("copy");
      toast(message);
    } catch {
      toast("Copy failed. Select the text manually.");
    }
    ta.remove();
  }
}

// ------------------------------------------------------------- click helpers

export function bindCopy(root = document) {
  root.addEventListener("click", (event) => {
    const btn = event.target.closest("[data-copy]");
    if (!btn) return;
    event.preventDefault();
    event.stopPropagation();
    copyText(btn.dataset.copy, btn.dataset.copyMsg || "Copied to clipboard");
  });
}

export function spinner(size = 16) {
  return icon("circle-notch", size);
}
