// Replays: every replay attempt, its verdict and duration.
import { icon } from "../icons.js";
import { esc, fmtFull, relTime, fmtDuration, outcomeBadge, routeChip, initials, plural } from "../ui.js";
import { getReplays } from "../api.js";

export async function renderReplays(main, { ctx, token }) {
  main.innerHTML = skeleton();
  let data;
  try {
    data = await getReplays(ctx.state);
  } catch (error) {
    if (!ctx.isCurrent(token)) return;
    main.innerHTML = errorView(error.message);
    main.querySelector("[data-retry]")?.addEventListener("click", () => renderReplays(main, { ctx, token }));
    return;
  }
  if (!ctx.isCurrent(token)) return;

  const ui = { query: "", outcome: "all" };
  main.innerHTML = page(data);
  const rowsEl = main.querySelector("#rows");
  const headEl = main.querySelector("#rows-head");
  const filtersEl = main.querySelector("#outcome-filters");
  const searchEl = main.querySelector("#search-input");

  paint();

  main.querySelector(".panel").addEventListener("click", (event) => {
    const filter = event.target.closest("[data-outcome]");
    if (filter) {
      ui.outcome = filter.dataset.outcome;
      paint();
      return;
    }
    if (event.target.closest("[data-reset]")) {
      ui.query = "";
      ui.outcome = "all";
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

  function counts() {
    const c = { all: data.items.length, reproduced: 0, different_error: 0, no_error: 0, setup_failed: 0 };
    for (const item of data.items) c[item.outcome] = (c[item.outcome] || 0) + 1;
    return c;
  }

  function paint() {
    const c = counts();
    const chips = [
      ["all", "All", c.all],
      ["reproduced", "Reproduced", c.reproduced],
      ["different_error", "Different error", c.different_error],
      ["no_error", "No error", c.no_error],
    ].filter(([key]) => key === "all" || c[key] > 0);
    filtersEl.innerHTML = chips
      .map(
        ([key, label, count]) =>
          `<button class="chip-btn" type="button" data-outcome="${key}" aria-pressed="${ui.outcome === key}">${label}<span class="chip-count">${count}</span></button>`,
      )
      .join("");

    const q = ui.query.trim().toLowerCase();
    const rows = data.items.filter((r) => {
      if (ui.outcome !== "all" && r.outcome !== ui.outcome) return false;
      if (!q) return true;
      return [r.error_type, r.message, r.route, r.snapshot_id, r.user, r.outcome, r.observed_error, ...(r.likely_causes || [])]
        .join(" ")
        .toLowerCase()
        .includes(q);
    });

    headEl.className = "rows-head cols-replay";
    headEl.innerHTML =
      '<span class="c-main">Crash</span><span class="c-snap">Snapshot</span><span class="c-state">Outcome</span><span class="c-user">Run by</span><span class="c-seen">When</span><span></span>';
    rowsEl.innerHTML = rows.length
      ? rows.map(rowHtml).join("")
      : emptyBlock(data.items.length, Boolean(q.trim()) || ui.outcome !== "all");
  }

  function rowHtml(r) {
    return `
    <a class="row row-replay" href="/snapshots/${esc(r.snapshot_id)}" data-link>
      <span class="c-main">
        <span class="crash-line"><span class="err-type">${esc(r.error_type)}</span><span class="err-msg">${esc(r.message)}</span></span>
        <span class="meta-line">${routeChip(r.route)}<span class="frame-loc">${esc(r.top_frame)}</span></span>
      </span>
      <span class="c-snap" title="${esc(r.snapshot_id)}">${esc(r.snapshot_id)}</span>
      <span class="c-state">${outcomeBadge(r.outcome)}</span>
      <span class="c-user"><span class="user-cell"><span class="user-avatar" aria-hidden="true">${esc(initials(r.user))}</span>${esc(r.user)}</span></span>
      <span class="c-seen" title="${esc(fmtFull(r.at))}">${esc(relTime(r.at))}<span class="dur-sub">${esc(fmtDuration(r.duration_ms))}</span></span>
      <span class="c-arrow">${icon("arrow-right", 16)}</span>
    </a>`;
  }
}

function page(data) {
  const s = data.stats;
  const rate = s.reproduce_rate == null ? "n/a" : `${s.reproduce_rate}%`;
  const median = s.median_duration_ms == null ? "n/a" : fmtDuration(s.median_duration_ms);
  return `
  <div class="view">
    <header class="page-head">
      <div>
        <h1 class="page-title">Replays</h1>
        <p class="page-sub">Each replay writes its verdict back to the snapshot. A matching signature means the recorded request fired the exact same error in a local SAM container.</p>
      </div>
    </header>
    <section class="stats stats-3" aria-label="Replay summary">
      <article class="stat">
        <div class="stat-top"><span class="stat-label">Replay runs</span><span class="stat-icon">${icon("clock-counter-clockwise", 16)}</span></div>
        <div class="stat-value">${s.total}</div>
        <div class="stat-sub">Recorded against <span class="hl">${esc(data.service)} / ${esc(data.env)}</span> snapshots</div>
      </article>
      <article class="stat">
        <div class="stat-top"><span class="stat-label">Reproduce rate</span><span class="stat-icon">${icon("seal-check", 16)}</span></div>
        <div class="stat-value">${rate}</div>
        <div class="stat-sub">${s.total ? `<span class="hl">${s.reproduced} of ${plural(s.total, "replay")}</span> matched the captured signature` : "No replays recorded yet"}</div>
      </article>
      <article class="stat">
        <div class="stat-top"><span class="stat-label">Median run time</span><span class="stat-icon">${icon("timer", 16)}</span></div>
        <div class="stat-value">${median}</div>
        <div class="stat-sub">From snapshot fetch to signature comparison</div>
      </article>
    </section>
    <section class="panel" aria-label="Replay attempts">
      <div class="toolbar">
        <div class="search">
          ${icon("magnifying-glass", 16, "search-icon")}
          <input class="search-input" id="search-input" type="search" placeholder="Search error, snapshot, user" aria-label="Search replays" autocomplete="off" spellcheck="false">
          <kbd class="search-kbd" aria-hidden="true">/</kbd>
        </div>
        <div class="filters" id="outcome-filters" role="group" aria-label="Filter by outcome"></div>
      </div>
      <div class="rows-head" id="rows-head"></div>
      <div class="rows" id="rows"></div>
    </section>
  </div>`;
}

function emptyBlock(total, filtered) {
  return `
  <div class="state-block">
    <span class="state-icon is-ice">${icon("clock-counter-clockwise", 24)}</span>
    <h2 class="state-title">${total === 0 ? "No replays yet" : "No replays match these filters"}</h2>
    <p class="state-copy">${total === 0 ? "Open a crash and choose Replay snapshot. Each run records whether the same error and signature fired locally." : "Nothing matched. Clear the search and outcome filter to see every replay."}</p>
    ${filtered ? '<button class="btn btn-secondary" type="button" data-reset>Reset filters</button>' : '<a class="btn btn-primary" href="/" data-link>Open inbox</a>'}
  </div>`;
}

function skeleton() {
  return `
  <div class="view" aria-hidden="true">
    <div class="skeleton sk-title"></div>
    <div class="stats stats-3">
      ${[0, 1, 2].map(() => '<div class="stat"><div class="skeleton sk-line w-40"></div><div class="skeleton sk-value"></div><div class="skeleton sk-line w-80"></div></div>').join("")}
    </div>
    <div class="panel">${[0, 1, 2, 3].map(() => '<div class="skeleton sk-row"></div>').join("")}</div>
  </div>`;
}

function errorView(message) {
  return `
  <div class="view">
    <div class="panel">
      <div class="state-block">
        <span class="state-icon is-coral">${icon("warning-circle", 24)}</span>
        <h1 class="state-title">Could not load replays</h1>
        <p class="state-copy">The dashboard API did not answer. Check that the local server is running, then try again.</p>
        <p class="state-detail">${esc(message)}</p>
        <button class="btn btn-primary" type="button" data-retry>${icon("arrow-clockwise", 16)}Retry</button>
      </div>
    </div>
  </div>`;
}
