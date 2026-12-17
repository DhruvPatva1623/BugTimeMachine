// Collapsible JSON tree with inline redaction marks.
// Marks come from the snapshot manifest (path -> {action, rule, count}).
import { esc, ACTION_META } from "./ui.js";

const CONTAINER_OPEN = { object: "{", array: "[" };
const CONTAINER_CLOSE = { object: "}", array: "]" };

function isContainer(value) {
  return value !== null && typeof value === "object";
}

function valueSpan(value) {
  if (typeof value === "string") return { cls: "j-str", text: JSON.stringify(value) };
  if (typeof value === "number") return { cls: "j-num", text: String(value) };
  if (typeof value === "boolean") return { cls: "j-bool", text: String(value) };
  if (value === null) return { cls: "j-null", text: "null" };
  return { cls: "j-str", text: JSON.stringify(value) };
}

function keyHtml(key) {
  if (key === null) return "";
  return `<span class="j-key">"${esc(key)}"</span><span class="j-punc">: </span>`;
}

function markHtml(mark) {
  if (!mark) return "";
  const meta = ACTION_META[mark.action] || { label: mark.action };
  const label = meta.label.toLowerCase();
  const title = `Redacted by rule ${mark.rule} (${label}${mark.count > 1 ? `, ${mark.count} values` : ""})`;
  return `<span class="jmark jmark-${esc(mark.action)}" title="${esc(title)}">${esc(label)}</span>`;
}

function comma(isLast) {
  return isLast ? "" : `<span class="j-punc">,</span>`;
}

function leafRow(value, key, depth, mark, isLast) {
  const { cls, text } = valueSpan(value);
  const marked = mark ? " has-mark" : "";
  const title = mark ? ` title="Rule ${esc(mark.rule)}: ${esc(ACTION_META[mark.action]?.label.toLowerCase() || mark.action)}"` : "";
  return `<div class="jrow"><span class="j-spacer"></span>${keyHtml(key)}<span class="${cls}${marked}"${title}>${esc(text)}</span>${markHtml(mark)}${comma(isLast)}</div>`;
}

export function renderJsonTree(host, event, fired = []) {
  const marks = new Map();
  for (const item of fired || []) marks.set(item.path, item);

  // Show the JSON body as a real object instead of an escaped string.
  const display = { ...event };
  if (typeof display.body === "string" && display.body.trim()) {
    try {
      display.body = JSON.parse(display.body);
    } catch {
      /* leave as a plain string when the body is not JSON */
    }
  }

  const containers = new Map(); // pathKey -> { id, depth }
  let nextId = 0;

  function renderChildren(obj, path, depth) {
    const entries = Array.isArray(obj) ? obj.map((v, i) => [String(i), v]) : Object.entries(obj);
    return entries.map(([key, value], index) => renderNode(value, key, path, depth, index === entries.length - 1)).join("");
  }

  function renderNode(value, key, path, depth, isLast) {
    const seg = depth === 0 && key === "queryStringParameters" ? "query" : key;
    const nodePath = [...path, seg];
    const pathKey = nodePath.join(".");
    const mark = marks.get(pathKey) || null;

    if (!isContainer(value)) {
      return leafRow(value, key, depth, mark, isLast);
    }

    const isArray = Array.isArray(value);
    const type = isArray ? "array" : "object";
    const size = isArray ? value.length : Object.keys(value).length;
    const open = CONTAINER_OPEN[type];
    const close = CONTAINER_CLOSE[type];

    if (size === 0) {
      return `<div class="jrow"><span class="j-spacer"></span>${keyHtml(key)}<span class="j-punc">${open}${close}</span>${comma(isLast)}</div>`;
    }

    const id = nextId++;
    containers.set(pathKey, { id, depth: depth });
    const summary = isArray ? `… ${size} ${size === 1 ? "item" : "items"} ${close}` : `… ${size} ${size === 1 ? "key" : "keys"} ${close}`;
    const startCollapsed = depth === 0 && key === "requestContext";
    const toggle = `<button type="button" class="j-toggle${startCollapsed ? " is-collapsed" : ""}" aria-expanded="${!startCollapsed}" aria-label="Toggle ${esc(key ?? "body")}">${caretSvg()}</button>`;
    const body = `<div class="jbody"><div class="jchildren">${renderChildren(value, nodePath, depth + 1)}</div><div class="jrow"><span class="j-spacer"></span><span class="j-punc">${close}${isLast ? "" : ","}</span></div></div>`;
    return `<div class="jnode${startCollapsed ? " is-collapsed" : ""}" data-jc="${id}"><div class="jrow">${toggle}${keyHtml(key)}<span class="j-punc">${open}</span><span class="j-punc j-summary">${esc(summary)}${isLast ? "" : ","}</span>${markHtml(mark)}</div>${body}</div>`;
  }

  const wrapper = document.createElement("div");
  wrapper.className = "jroot";
  wrapper.innerHTML = renderChildren(display, [], 0);

  // Dropped values are removed from the payload entirely. Show where they used to be.
  for (const mark of fired || []) {
    if (mark.action !== "dropped") continue;
    const segments = mark.path.split(".");
    const removedKey = segments[segments.length - 1];
    const parentPath = segments.slice(0, -1).join(".");
    let target;
    let ghostDepth;
    if (parentPath === "") {
      target = wrapper;
      ghostDepth = 0;
    } else {
      const parent = containers.get(parentPath);
      if (!parent) continue;
      target = wrapper.querySelector(`[data-jc="${parent.id}"] > .jbody > .jchildren`);
      ghostDepth = parent.depth + 1;
    }
    if (!target) continue;
    const title = `Rule ${mark.rule} removed this value before upload (${mark.count || 1} ${mark.count === 1 ? "value" : "values"})`;
    target.insertAdjacentHTML(
      "beforeend",
      `<div class="jrow jdrop" title="${esc(title)}"><span class="j-spacer"></span><span class="j-key">"${esc(removedKey)}"</span><span class="j-punc">: </span><span class="jdrop-val">removed</span><span class="jmark jmark-dropped">dropped</span></div>`,
    );
    void ghostDepth;
  }

  host.innerHTML = "";
  host.appendChild(wrapper);

  wrapper.addEventListener("click", (clickEvent) => {
    const btn = clickEvent.target.closest(".j-toggle");
    if (!btn) return;
    const node = btn.closest(".jnode");
    if (!node) return;
    const collapsed = node.classList.toggle("is-collapsed");
    btn.classList.toggle("is-collapsed", collapsed);
    btn.setAttribute("aria-expanded", String(!collapsed));
  });
}

function caretSvg() {
  return '<svg class="icon" width="16" height="16" viewBox="0 0 256 256" fill="currentColor" aria-hidden="true" focusable="false"><path d="M213.66,101.66l-80,80a8,8,0,0,1-11.32,0l-80-80A8,8,0,0,1,53.66,90.34L128,164.69l74.34-74.35a8,8,0,0,1,11.32,11.32Z"/></svg>';
}
