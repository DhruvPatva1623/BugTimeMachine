// Inbox: crash signatures and recent snapshots for the current service/env.
import { icon } from "../icons.js";
import { esc, fmtFull, relTime, stateBadge, statusBadge, routeChip, plural, toast } from "../ui.js";
import { getInbox } from "../api.js";

export async function renderInbox(main, { ctx, token }) {
  main.innerHTML = skeleton();
  let data;
  try {
    data = await getInbox(ctx.state);
    if (ctx.syncServices(data.services)) {
      if (!ctx.isCurrent(token)) return;
      data = await getInbox(ctx.state);
    }
  } catch (error) {
    if (!ctx.isCurrent(token)) return;
    main.innerHTML = errorView(error.message);
    main.querySelector("[data-retry]")?.addEventListener("click", () => renderInbox(main, { ctx, token }));
    return;
  }
  if (!ctx.isCurrent(token)) return;

  ctx.setBadge(data.stats.open_signatures);
  ctx.setRuleset(data.ruleset_version);

  const ui = { view: "signatures", query: "", stateFilter: "all" };

  main.innerHTML = page(data);
  const panel = main.querySelector(".panel");
  const headEl = main.querySelector("#rows-head");
  const rowsEl = main.querySelector("#rows");
  const filtersEl = main.querySelector("#state-filters");
  const searchEl = main.querySelector("#search-input");
  const refreshBtn = main.querySelector("#refresh-btn");

  paint();

  panel.addEventListener("click", (event) => {
    const seg = event.target.closest("[data-view]");
    if (seg) {
      if (ui.view === seg.dataset.view) return;
      ui.view = seg.dataset.view;
      syncToolbar();
      paint();
      return;
    }
    const filter = event.target.closest("[data-filter]");
    if (filter) {
      ui.stateFilter = filter.dataset.filter;
      paint();
      return;
    }
    if (event.target.closest("[data-reset]")) {
      ui.query = "";
      ui.stateFilter = "all";
      searchEl.value = "";
      paint();
      searchEl.focus();
    }
  });

  searchEl.addEventListener("input", () => {
    ui.query = searchEl.value;
    paint();
  });
  searchEl.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && searchEl.value) {
      event.stopPropagation();
      searchEl.value = "";
      ui.query = "";
      paint();
    }
  });

  refreshBtn.addEventListener("click", refresh);

  async function refresh() {
    if (refreshBtn.disabled) return;
    refreshBtn.disabled = true;
    refreshBtn.classList.add("is-loading");
    try {
      data = await getInbox(ctx.state);
      if (!ctx.isCurrent(token)) return;
      ctx.setBadge(data.stats.open_signatures);
      ctx.setRuleset(data.ruleset_version);
      // Replace the stats row and repaint the list in place.
      main.querySelector(".stats").innerHTML = statCards(data.stats);
      paint();
    } catch (error) {
      if (ctx.isCurrent(token)) toast(`Could not refresh: ${error.message}`);
    } finally {
      refreshBtn.disabled = false;
      refreshBtn.classList.remove("is-loading");
    }
  }

  function syncToolbar() {
    main.querySelectorAll("[data-view]").forEach((btn) => {
      btn.setAttribute("aria-pressed", String(btn.dataset.view === ui.view));
    });
  }

  function counts() {
    const by = (stateName) => data.signatures.filter((s) => s.state === stateName).length;
    return { all: data.signatures.length, open: by("open"), regressed: by("regressed"), resolved: by("resolved") };
  }

  function paint() {
    const c = counts();
    const chips = [
      ["all", "All", c.all],
      ["open", "Open", c.open],
      ["regressed", "Regressed", c.regressed],
      ["resolved", "Resolved", c.resolved],
    ];
    filtersEl.innerHTML = chips
      .map(
        ([key, label, count]) =>
          `<button class="chip-btn" type="button" data-filter="${key}" aria-pressed="${ui.stateFilter === key}">${label}<span class="chip-count">${count}</span></button>`,
      )
      .join("");

    const q = ui.query.trim().toLowerCase();
    const match = (values) => !q || values.join(" ").toLowerCase().includes(q);

    if (ui.view === "signatures") {
      const rows = data.signatures.filter(
        (s) =>
          (ui.stateFilter === "all" || s.state === ui.stateFilter) &&
          match([s.error_type, s.message, s.route, s.signature, s.top_frame, s.latest_snapshot_id, s.state]),
      );
      headEl.className = "rows-head cols-sig";
      headEl.innerHTML =
        '<span class="c-main">Crash</span><span class="c-sig">Signature</span><span class="c-count">Crashes</span><span class="c-state">State</span><span class="c-seen">Last seen</span><span></span>';
      rowsEl.innerHTML = rows.length
        ? rows.map(signatureRow).join("")
        : emptyBlock(data.signatures.length, ui.query, ui.stateFilter);
      return;
    }

    const rows = data.recent.filter(
      (r) =>
        (ui.stateFilter === "all" || r.signature_state === ui.stateFilter) &&
        match([r.error_type, r.message, r.route, r.signature, r.snapshot_id, r.status, r.top_frame, r.signature_state]),
    );
    headEl.className = "rows-head cols-recent";
    headEl.innerHTML =
      '<span class="c-main">Crash</span><span class="c-snap">Snapshot</span><span class="c-state">Status</span><span class="c-seen">Captured</span><span></span>';
    rowsEl.innerHTML = rows.length
      ? rows.map(recentRow).join("")
      : emptyBlock(data.recent.length, ui.query, ui.stateFilter);
  }
}

// ------------------------------------------------------------------ fragments

function page(data) {
  return `
  <div class="view">
    <header class="page-head">
      <div>
        <h1 class="page-title">Crashes</h1>
        <p class="page-sub">Failures in <span class="mono">${esc(data.service)} / ${esc(data.env)}</span> are caught, sanitized inside the app and grouped by signature. Open one to see the exact request and replay it on your machine.</p>
      </div>
      <div class="head-actions">
        <button class="btn btn-secondary" id="refresh-btn" type="button">${icon("arrow-clockwise", 16)}Refresh</button>
      </div>
    </header>
    <section class="stats" aria-label="Overview">${statCards(data.stats)}</section>
    <section class="panel" aria-label="Crash list">
      <div class="toolbar">
        <div class="seg" role="group" aria-label="List view">
          <button class="seg-btn" type="button" data-view="signatures" aria-pressed="true">By signature</button>
          <button class="seg-btn" type="button" data-view="recent" aria-pressed="false">Recent snapshots</button>
        </div>
        <div class="search">
          ${icon("magnifying-glass", 16, "search-icon")}
          <input class="search-input" id="search-input" type="search" placeholder="Search error, route, signature" aria-label="Search crashes" autocomplete="off" spellcheck="false">
          <kbd class="search-kbd" aria-hidden="true">/</kbd>
        </div>
        <div class="filters" id="state-filters" role="group" aria-label="Filter by state"></div>
      </div>
      <div class="rows-head" id="rows-head"></div>
      <div class="rows" id="rows"></div>
    </section>
  </div>`;
}

function statCards(stats) {
  const regressedNote = stats.regressed
    ? `<span class="hl-amber">${stats.regressed} regressed</span> · ${stats.resolved} resolved`
    : `${stats.total_signatures} signatures · ${stats.resolved} resolved`;
  const rate = stats.reproduce_rate == null ? "n/a" : `${stats.reproduce_rate}%`;
  const rateSub =
    stats.replay_total > 0
      ? `<span class="hl">${stats.replay_reproduced} of ${plural(stats.replay_total, "replay")}</span> matched`
      : "No replays recorded yet";
  return `
    <article class="stat">
      <div class="stat-top"><span class="stat-label">Open signatures</span><span class="stat-icon">${icon("bug", 16)}</span></div>
      <div class="stat-value">${stats.open_signatures}</div>
      <div class="stat-sub">${regressedNote}</div>
    </article>
    <article class="stat">
      <div class="stat-top"><span class="stat-label">Crashes · last 24h</span><span class="stat-icon">${icon("pulse", 16)}</span></div>
      <div class="stat-value">${stats.crashes_24h}</div>
      <div class="stat-sub"><span class="hl">${stats.snapshots_24h} snapshots kept</span> across ${plural(stats.signatures_24h, "signature")}</div>
    </article>
    <article class="stat">
      <div class="stat-top"><span class="stat-label">Reproduce rate</span><span class="stat-icon">${icon("seal-check", 16)}</span></div>
      <div class="stat-value">${rate}</div>
      <div class="stat-sub">${rateSub}</div>
    </article>
    <article class="stat">
      <div class="stat-top"><span class="stat-label">Personal data stored</span><span class="stat-icon is-ice">${icon("shield-check", 16)}</span></div>
      <div class="stat-value">0</div>
      <div class="stat-sub"><span class="hl">${stats.faked_values} values faked</span> · ${stats.dropped_secrets} secrets dropped</div>
    </article>`;
}

function signatureRow(s) {
  return `
  <a class="row row-sig" href="/snapshots/${esc(s.latest_snapshot_id)}" data-link>
    <span class="c-main">
      <span class="crash-line"><span class="err-type">${esc(s.error_type)}</span><span class="err-msg">${esc(s.message)}</span></span>
      <span class="meta-line">${routeChip(s.route)}<span class="frame-loc">${esc(s.top_frame)}</span></span>
    </span>
    <span class="c-sig">${esc(s.signature)}</span>
    <span class="c-count"><span class="count-num">${s.count_total}</span><span class="count-sub">${s.count_captured} kept</span></span>
    <span class="c-state">${stateBadge(s.state)}</span>
    <span class="c-seen" title="${esc(fmtFull(s.last_seen))}">${esc(relTime(s.last_seen))}</span>
    <span class="c-arrow">${icon("arrow-right", 16)}</span>
  </a>`;
}

function recentRow(r) {
  return `
  <a class="row row-recent" href="/snapshots/${esc(r.snapshot_id)}" data-link>
    <span class="c-main">
      <span class="crash-line"><span class="err-type">${esc(r.error_type)}</span><span class="err-msg">${esc(r.message)}</span></span>
      <span class="meta-line">${routeChip(r.route)}<span class="frame-loc">${esc(r.top_frame)}</span></span>
    </span>
    <span class="c-snap" title="${esc(r.snapshot_id)}">${esc(r.snapshot_id)}</span>
    <span class="c-state">${statusBadge(r.status)}</span>
    <span class="c-seen" title="${esc(fmtFull(r.captured_at))}">${esc(relTime(r.captured_at))}</span>
    <span class="c-arrow">${icon("arrow-right", 16)}</span>
  </a>`;
}

function emptyBlock(total, query, stateFilter) {
  const filtered = Boolean(query.trim()) || stateFilter !== "all";
  return `
  <div class="state-block">
    <span class="state-icon">${icon("tray", 24)}</span>
    <h2 class="state-title">${filtered ? "No crashes match these filters" : "No crashes captured yet"}</h2>
    <p class="state-copy">${filtered ? `Nothing matched. Clear the search and state filter to see all ${plural(total, "signature")} again.` : "When a handler in this service raises, the snapshot lands here within a couple of seconds."}</p>
    ${filtered ? '<button class="btn btn-secondary" type="button" data-reset>Reset filters</button>' : ""}
  </div>`;
}

function skeleton() {
  return `
  <div class="view">
    <div class="sk-title skeleton"></div>
    <div class="stats" aria-hidden="true">
      ${[0, 1, 2, 3].map(() => '<div class="stat"><div class="skeleton sk-line w-40"></div><div class="skeleton sk-value"></div><div class="skeleton sk-line w-80"></div></div>').join("")}
    </div>
    <div class="panel" aria-hidden="true">
      <div class="toolbar"><div class="skeleton" style="width:220px;height:34px"></div><div class="skeleton" style="width:240px;height:34px"></div></div>
      ${[0, 1, 2, 3].map(() => '<div class="skeleton sk-row"></div>').join("")}
    </div>
    <span hidden>Loading crashes</span>
  </div>`;
}

function errorView(message) {
  return `
  <div class="view">
    <div class="panel">
      <div class="state-block">
        <span class="state-icon is-coral">${icon("warning-circle", 24)}</span>
        <h1 class="state-title">Could not load crashes</h1>
        <p class="state-copy">The dashboard API did not answer. Check that the local server is running, then try again.</p>
        <p class="state-detail">${esc(message)}</p>
        <button class="btn btn-primary" type="button" data-retry>${icon("arrow-clockwise", 16)}Retry</button>
      </div>
    </div>
  </div>`;
}
