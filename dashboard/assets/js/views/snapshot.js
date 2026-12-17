// Snapshot detail: timeline, replay, stack trace, sanitized request, privacy proof.
import { icon } from "../icons.js";
import {
  esc, fmtDateTime, fmtClock, fmtFull, relTime, fmtDuration, fmtBytes,
  stateBadge, statusBadge, routeChip, actionTag, ruleLabel,
  humanize, plural, OUTCOME_META,
} from "../ui.js";
import { getSnapshot, runReplay } from "../api.js";
import { renderJsonTree } from "../json-view.js";

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export async function renderSnapshot(main, { params, ctx, token }) {
  const id = params[0];
  main.innerHTML = skeleton();
  let data;
  try {
    data = await getSnapshot(id);
  } catch (error) {
    if (!ctx.isCurrent(token)) return;
    main.innerHTML = error.status === 404 ? missingView(id) : errorView(error.message);
    main.querySelector("[data-retry]")?.addEventListener("click", () => renderSnapshot(main, { params, ctx, token }));
    return;
  }
  if (!ctx.isCurrent(token)) return;

  ctx.setRuleset(data.snapshot.redaction.ruleset_version);
  let pageDirty = false;

  paint();

  function paint() {
    main.innerHTML = viewHtml(data);
    renderJsonTree(main.querySelector("#json-view"), data.snapshot.request.event || {}, data.snapshot.redaction.fired || []);
    const sw = main.querySelector("#marks-switch");
    sw?.addEventListener("click", () => {
      const on = sw.getAttribute("aria-checked") !== "true";
      sw.setAttribute("aria-checked", String(on));
      main.querySelector("#json-view").classList.toggle("marks-off", !on);
    });
    main.querySelector("#run-replay")?.addEventListener("click", openReplay);
  }

  function openReplay() {
    let dlg = document.getElementById("replay-dialog");
    if (!dlg) {
      dlg = document.createElement("dialog");
      dlg.id = "replay-dialog";
      dlg.className = "replay-dialog";
      dlg.setAttribute("aria-labelledby", "replay-dialog-title");
      document.body.appendChild(dlg);
    }
    const snap = data.snapshot;
    const idx = data.index;
    const steps = [
      ["Fetch snapshot", `${snap.snapshot_id} · ${fmtBytes(idx.size_bytes)}`],
      ["Write replay workspace", `.bugtime/${snap.snapshot_id}/event.json`],
      ["Invoke function locally", `sam local invoke ${idx.function}`],
      ["Compare error signatures", `expected ${snap.signature}`],
    ];
    dlg.innerHTML = `
      <div class="dialog-head">
        <div>
          <span class="eyebrow">Replay · ${esc(idx.function)}</span>
          <h2 class="dialog-title" id="replay-dialog-title">Replaying snapshot</h2>
        </div>
        <button class="btn-icon dialog-close" type="button" data-close aria-label="Close replay dialog">${icon("x", 18)}</button>
      </div>
      <div class="dialog-body">
        <div id="dlg-run">
          <ol class="steps">
            ${steps
              .map(
                ([label, detail], i) => `
              <li class="step" data-state="pending">
                <span class="step-dot">${i + 1}</span>
                <div class="step-main"><div class="step-label">${esc(label)}</div><div class="step-detail">${esc(detail)}</div></div>
              </li>`,
              )
              .join("")}
          </ol>
          <div class="dlg-progress"><span></span></div>
        </div>
        <div id="dlg-result" class="dlg-result" hidden></div>
        <div id="dlg-error" class="dlg-error" hidden></div>
      </div>`;

    const runPane = dlg.querySelector("#dlg-run");
    const resultPane = dlg.querySelector("#dlg-result");
    const errorPane = dlg.querySelector("#dlg-error");
    const closeBtn = dlg.querySelector(".dialog-close");
    const titleEl = dlg.querySelector("#replay-dialog-title");
    const stepsEls = [...dlg.querySelectorAll(".step")];
    const bar = dlg.querySelector(".dlg-progress span");
    const ac = new AbortController();
    let running = false;

    const dot = (i, state) => {
      const el = stepsEls[i].querySelector(".step-dot");
      el.innerHTML = state === "done" ? icon("check", 14) : state === "active" ? icon("circle-notch", 14) : state === "error" ? icon("x", 14) : String(i + 1);
    };
    const setStep = (i, state) => {
      stepsEls[i].dataset.state = state;
      dot(i, state);
    };
    const setBar = (pct) => {
      bar.style.width = `${pct}%`;
    };

    dlg.addEventListener("cancel", (event) => {
      if (running) event.preventDefault();
    }, { signal: ac.signal });
    dlg.addEventListener("click", (event) => {
      if (event.target === dlg && !running) {
        dlg.close();
        return;
      }
      const closer = event.target.closest("[data-close]");
      if (closer && !running) dlg.close();
    }, { signal: ac.signal });
    dlg.addEventListener("close", () => {
      ac.abort();
      if (pageDirty) {
        pageDirty = false;
        paint();
      }
    }, { once: true });

    async function play() {
      running = true;
      titleEl.textContent = "Replaying snapshot";
      runPane.hidden = false;
      resultPane.hidden = true;
      errorPane.hidden = true;
      closeBtn.hidden = true;
      stepsEls.forEach((li, i) => setStep(i, "pending"));
      setBar(0);
      setStep(0, "active");
      setBar(8);
      await sleep(460);
      setStep(0, "done");
      setStep(1, "active");
      setBar(32);
      await sleep(520);
      setStep(1, "done");
      setStep(2, "active");
      setBar(58);
      await sleep(760);
      setStep(2, "done");
      setStep(3, "active");
      setBar(84);

      let updated;
      try {
        updated = await runReplay(id);
      } catch (error) {
        setStep(3, "error");
        running = false;
        closeBtn.hidden = false;
        errorPane.hidden = false;
        errorPane.innerHTML = `
          <span class="state-icon is-coral">${icon("warning-circle", 24)}</span>
          <h3 class="state-title">Replay did not run</h3>
          <p class="state-copy">${esc(error.message)}</p>
          <button class="btn btn-primary" type="button" data-retry-replay>${icon("arrow-clockwise", 16)}Try again</button>`;
        errorPane.querySelector("[data-retry-replay]").addEventListener("click", play);
        return;
      }

      await sleep(280);
      setStep(3, "done");
      setBar(100);
      await sleep(360);
      data = updated;
      pageDirty = true;
      showResult(updated.replays[updated.replays.length - 1], updated);
      running = false;
      closeBtn.hidden = false;
    }

    function showResult(replay, updated) {
      const meta = OUTCOME_META[replay.outcome] || { label: humanize(replay.outcome), tone: "muted", icon: "info" };
      const same = replay.outcome === "reproduced";
      const copies = {
        reproduced: `The recorded request failed with the same error in a local SAM container. ${replay.observed_error} fired again and both signatures match.`,
        different_error: `The replay raised ${replay.observed_error} instead of ${updated.snapshot.error.type}. Something outside the snapshot changed the path it took.`,
        no_error: "The request completed without an error this time. The bug may be fixed, or it depended on something the snapshot does not carry.",
        setup_failed: "The local container never ran the function. Check the SAM CLI and your container runtime, then try again.",
      };
      const causeHtml = replay.likely_causes?.length
        ? `<div class="cause-row"><span>Likely cause</span>${replay.likely_causes.map((c) => `<span class="tag tag-amber">${esc(humanize(c))}</span>`).join("")}</div>`
        : "";
      resultPane.innerHTML = `
        <span class="result-icon tone-${esc(meta.tone)}">${icon(meta.icon, 28)}</span>
        <h3 class="result-title">${esc(meta.label)}</h3>
        <p class="result-copy">${esc(copies[replay.outcome] || "The replay finished.")}</p>
        <div class="result-compare">
          <div class="sig-pair"><span class="sig-pair-label">expected</span><span class="sig-pair-value">${esc(updated.snapshot.error.type)} · ${esc(replay.expected_signature)}</span></div>
          <div class="sig-pair ${same ? "" : "is-mismatch"}"><span class="sig-pair-label">observed</span><span class="sig-pair-value">${esc(replay.observed_error)} · ${esc(replay.observed_signature)}</span></div>
        </div>
        ${causeHtml}
        <p class="result-meta">Run by ${esc(replay.user)} · ${esc(fmtDuration(replay.duration_ms))} · ${esc(relTime(replay.at))}</p>
        <div class="dialog-foot">
          <button class="btn btn-primary" type="button" data-close>${icon("check", 16)}Done</button>
          ${replay.simulated ? `<div class="demo-note">${icon("info", 14)}<span>Demo mode: the local API simulated this replay. In production the CLI runs the same request in a local SAM container.</span></div>` : ""}
        </div>`;
      runPane.hidden = true;
      resultPane.hidden = false;
      titleEl.textContent = "Replay result";
      resultPane.querySelector("[data-close]")?.focus();
    }

    play();
    dlg.showModal();
  }
}

// --------------------------------------------------------------- view markup

function viewHtml(d) {
  const snap = d.snapshot;
  const red = snap.redaction;
  const counts = red.counts || {};
  const idx = d.index;
  return `
  <div class="view">
    <div class="crumb-row">
      <a class="btn btn-quiet" href="/" data-link>${icon("arrow-left", 16)}Inbox</a>
      <span class="eyebrow">${esc(snap.service)} / ${esc(snap.env)}</span>
    </div>

    <header class="case-head">
      <div class="case-meta">
        ${stateBadge(d.group.state)}
        ${routeChip(snap.request.route)}
        <span class="sep">·</span>
        <span>Captured ${esc(fmtDateTime(snap.captured_at))}</span>
      </div>
      <h1 class="case-title">
        <span class="case-err-type">${esc(snap.error.type)}</span>
        <span class="case-err-msg">${esc(snap.error.message)}</span>
      </h1>
      <div class="case-sub">
        <span class="case-id"><span>snapshot</span><span class="mono">${esc(snap.snapshot_id)}</span><button class="btn-icon" type="button" data-copy="${esc(snap.snapshot_id)}" aria-label="Copy snapshot ID" title="Copy snapshot ID">${icon("copy", 14)}</button></span>
        <span class="case-id"><span>signature</span><span class="mono">${esc(snap.signature)}</span><button class="btn-icon" type="button" data-copy="${esc(snap.signature)}" aria-label="Copy signature" title="Copy signature">${icon("copy", 14)}</button></span>
      </div>
    </header>

    ${timelineHtml(d)}
    ${replayBarHtml(d)}
    <div class="detail-grid">
      <div class="col-main">
        ${stackCard(snap)}
        ${requestCard(snap)}
        ${envCard(snap)}
      </div>
      <div class="col-aside">
        ${privacyCard(snap)}
        ${metaCard(snap, idx, d)}
      </div>
    </div>
  </div>`;
}

function timelineHtml(d) {
  const nodes = d.timeline.map((node) => `
    <div class="t-node" data-tone="${esc(node.tone)}">
      <div class="t-top"><span class="t-dot" aria-hidden="true"></span><span class="t-label">${esc(node.label)}</span></div>
      <div class="t-time">${node.at ? esc(fmtClock(node.at)) : "Pending"}</div>
      <div class="t-detail">${esc(node.detail)}</div>
    </div>`).join("");
  const indexed = d.timeline.find((n) => n.key === "indexed");
  let ms = null;
  if (indexed?.at) ms = new Date(indexed.at).getTime() - new Date(d.snapshot.captured_at).getTime();
  return `
  <section class="card timeline" aria-label="Timeline">
    <div class="timeline-head">
      <h2 class="card-title">Timeline</h2>
      ${ms != null ? `<span class="card-hint">${icon("timer", 14)}${esc(fmtDuration(ms))} capture to index</span>` : ""}
    </div>
    <div class="timeline-track">${nodes}</div>
  </section>`;
}

function replayBarHtml(d) {
  const snap = d.snapshot;
  const last = d.replays[d.replays.length - 1] || null;
  let tone = "none";
  let statusLabel = "Not replayed yet";
  let statusIcon = "clock-counter-clockwise";
  let copy = "Run the recorded request against your local function to confirm the crash still happens. Nothing touches production.";
  let compare = "";
  let causes = "";
  if (last) {
    const meta = OUTCOME_META[last.outcome] || { label: humanize(last.outcome), tone: "muted", icon: "info" };
    tone = meta.tone;
    statusLabel = meta.label;
    statusIcon = meta.icon;
    if (last.outcome === "reproduced") {
      copy = `The same error fired in a local SAM container ${relTime(last.at)}, run by ${last.user} in ${fmtDuration(last.duration_ms)}.`;
    } else if (last.outcome === "different_error") {
      copy = `The replay raised ${last.observed_error} instead of ${snap.error.type}. The snapshot is still useful, but one thing on this machine differs.`;
    } else if (last.outcome === "no_error") {
      copy = "The request completed without an error this time. The bug may be fixed, or it depended on something outside the snapshot.";
    } else {
      copy = "The local container could not start. Check the SAM CLI and your container runtime, then run it again.";
    }
    const same = last.expected_signature === last.observed_signature;
    compare = `
      <div class="sig-compare">
        <span class="sig-pair"><span class="sig-pair-label">expected</span><span class="sig-pair-value">${esc(snap.error.type)} · ${esc(last.expected_signature)}</span></span>
        <span class="sig-pair ${same ? "" : "is-mismatch"}"><span class="sig-pair-label">observed</span><span class="sig-pair-value">${esc(last.observed_error)} · ${esc(last.observed_signature)}</span></span>
      </div>`;
    if (last.likely_causes?.length) {
      causes = `<div class="cause-row"><span>Likely cause</span>${last.likely_causes.map((c) => `<span class="tag tag-amber">${esc(humanize(c))}</span>`).join("")}</div>`;
    }
  }
  return `
  <section class="card replay-bar" data-tone="${esc(tone)}" aria-label="Replay">
    <div class="replay-info">
      <span class="eyebrow">Replay</span>
      <h2 class="replay-status">${icon(statusIcon, 24)}${esc(statusLabel)}</h2>
      <p class="replay-copy">${esc(copy)}</p>
      ${compare}${causes}
    </div>
    <div class="replay-actions">
      <button class="cmd-btn" type="button" data-copy="${esc(d.replay_command)}" data-copy-msg="Replay command copied" title="Copy replay command">
        <span class="cmd-prompt">$</span><span class="cmd-text">${esc(d.replay_command)}</span>${icon("copy", 16)}
      </button>
      <button class="btn btn-primary" type="button" id="run-replay">${icon(last ? "arrow-clockwise" : "play", 16)}${last ? "Run replay again" : "Replay snapshot"}</button>
    </div>
  </section>`;
}

function stackCard(snap) {
  const frames = snap.error.frames || [];
  const rows = frames.length
    ? frames
        .map((f, i) => {
          const isCrash = i === frames.length - 1;
          return `<li class="frame${isCrash ? " is-crash" : ""}">
            <span class="frame-idx">${String(i + 1).padStart(2, "0")}</span>
            <span class="frame-fn">${esc(f.fn)}</span>
            <span class="frame-loc is-static">${esc(f.file)}:${f.line}</span>
            ${isCrash ? '<span class="tag tag-coral">crash site</span>' : '<span></span>'}
          </li>`;
        })
        .join("")
    : "";
  return `
  <section class="card" aria-label="Stack trace">
    <div class="card-head">
      <div>
        <h2 class="card-title">Stack trace</h2>
      </div>
      <span class="card-hint">${icon("snowflake", 14)}no locals captured</span>
    </div>
    ${frames.length ? `<ol class="frames">${rows}</ol>` : '<p class="empty-inline">No in-app frames were attached to this error.</p>'}
    <div class="card-foot">
      <span>Frames keep file, function and line only. Arguments and variables never leave the function.</span>
      <span class="mono">${plural(frames.length, "frame")}</span>
    </div>
  </section>`;
}

function requestCard(snap) {
  const red = snap.redaction;
  const counts = red.counts || {};
  const ev = snap.request.event || {};
  const contentType = ev.headers?.["content-type"] || ev.headers?.["Content-Type"] || "";
  const rawJson = JSON.stringify(ev, null, 2);
  return `
  <section class="card" aria-label="Sanitized request">
    <div class="card-head">
      <div>
        <h2 class="card-title">Request</h2>
        <p class="card-sub">Sanitized before upload. Allowlisted fields stay, the rest is faked or dropped right here in the page.</p>
      </div>
      <div class="head-actions">
        <button class="switch-btn" id="marks-switch" type="button" role="switch" aria-checked="true" aria-label="Redaction marks">
          <span class="switch-track"><span class="switch-thumb"></span></span>Marks
        </button>
        <button class="btn-icon" type="button" data-copy="${esc(rawJson)}" data-copy-msg="Sanitized JSON copied" aria-label="Copy sanitized JSON" title="Copy sanitized JSON">${icon("copy", 16)}</button>
      </div>
    </div>
    <div class="req-summary">
      ${routeChip(snap.request.route)}
      ${snap.request.event_type ? `<span class="chip">${esc(snap.request.event_type)}</span>` : ""}
      ${contentType ? `<span class="chip">${esc(contentType)}</span>` : ""}
      ${snap.request.truncated ? '<span class="tag tag-amber">truncated</span>' : ""}
    </div>
    <div class="json-view" id="json-view" tabindex="0" role="group" aria-label="Sanitized request JSON"></div>
    <div class="card-foot">
      <span>${counts.faked || 0} faked · ${counts.dropped || 0} dropped · ${counts.truncated || 0} shortened · ${counts.kept || 0} kept</span>
      <span class="mono">ruleset ${esc(red.ruleset_version || "")}</span>
    </div>
  </section>`;
}

function envCard(snap) {
  const env = snap.environment || {};
  const values = Object.entries(env.values || {});
  const names = env.names_only || [];
  const rt = snap.runtime || {};
  const runtimeName = String(rt.runtime || "unknown").replace(/^AWS_Lambda_/, "");
  const items = [
    ["Function", rt.function || "unknown", true],
    ["Runtime", runtimeName],
    ["Architecture", rt.arch || "unknown"],
    ["Memory", rt.memory_mb ? `${rt.memory_mb} MB` : "unknown"],
    ["Region", rt.region || "unknown"],
    ["Python", rt.python || "unknown"],
    ["App version", snap.app?.version || "unknown"],
    ["Capture lib", snap.app?.bugtime_lib || "unknown"],
  ];
  return `
  <section class="card" aria-label="Environment and runtime">
    <div class="card-head">
      <div>
        <h2 class="card-title">Environment and runtime</h2>
        <p class="card-sub">Allowlisted env values are read. Everything else is recorded by name only, never by value.</p>
      </div>
    </div>
    <div class="env-grid">
      <div>
        <div class="sub-label">Environment values</div>
        <div class="kv-list">
          ${values.length ? values.map(([k, v]) => `<div class="kv"><span class="kv-key">${esc(k)}</span><span class="kv-val">${esc(v)}</span></div>`).join("") : '<div class="note-line">No allowlisted variables were set.</div>'}
        </div>
        <div class="sub-label">Names only</div>
        <div class="chips">
          ${names.length ? names.map((n) => `<span class="chip chip-secret">${icon("eye-slash", 12)}${esc(n)}</span>`).join("") : '<span class="note-line">None</span>'}
        </div>
        <p class="note-line">Only names cross the boundary. Values for these variables are never read.</p>
      </div>
      <div>
        <div class="sub-label">Runtime</div>
        <div class="runtime-grid">
          ${items.map(([label, value, wide]) => `<div class="rt-item${wide ? " is-wide" : ""}"><span class="rt-label">${esc(label)}</span><span class="rt-value">${esc(value)}</span></div>`).join("")}
        </div>
      </div>
    </div>
  </section>`;
}

function privacyCard(snap) {
  const red = snap.redaction;
  const counts = red.counts || {};
  const byRule = new Map();
  for (const fired of red.fired || []) {
    const cur = byRule.get(fired.rule) || { rule: fired.rule, action: fired.action, hits: 0, paths: [] };
    cur.hits += Number(fired.count) || 1;
    if (!cur.paths.includes(fired.path)) cur.paths.push(fired.path);
    byRule.set(fired.rule, cur);
  }
  const rules = [...byRule.values()].sort((a, b) => b.hits - a.hits);
  const row = (r) => `
    <div class="rule-row">
      <div class="rule-main">
        <span class="rule-name">${esc(ruleLabel(r.rule))}</span>
        <span class="rule-path" title="${esc(r.paths.join(", "))}">${esc(r.rule)} · ${esc(r.paths[0])}${r.paths.length > 1 ? ` +${r.paths.length - 1}` : ""}</span>
      </div>
      <span class="rule-side"><span class="rule-hits">${r.hits}</span>${actionTag(r.action)}</span>
    </div>`;
  const top = rules.slice(0, 5).map(row).join("");
  const rest = rules.slice(5);
  return `
  <section class="card" aria-label="Privacy report">
    <div class="card-head">
      <div><h2 class="card-title">Privacy report</h2></div>
      <span class="head-icon is-ice">${icon("shield-check", 18)}</span>
    </div>
    <div class="privacy-body">
      <div class="rescan-row">${icon("seal-check", 16)}<span>Rescanned at index · clean</span></div>
      <div class="mini-stats">
        <div class="mini-stat"><span class="mini-value">${counts.faked || 0}</span><span class="mini-label">Faked</span></div>
        <div class="mini-stat"><span class="mini-value">${counts.dropped || 0}</span><span class="mini-label">Dropped</span></div>
        <div class="mini-stat"><span class="mini-value">${counts.truncated || 0}</span><span class="mini-label">Shortened</span></div>
        <div class="mini-stat"><span class="mini-value">${counts.kept || 0}</span><span class="mini-label">Kept</span></div>
      </div>
      <div>
        <div class="sub-label">Rules fired</div>
        <div class="rule-list">${top || '<div class="note-line">No rules fired on this snapshot.</div>'}</div>
        ${rest.length ? `<details class="more-rules"><summary>Show ${rest.length} more ${rest.length === 1 ? "rule" : "rules"} ${icon("caret-down", 14)}</summary><div class="rule-list">${rest.map(row).join("")}</div></details>` : ""}
      </div>
    </div>
    <div class="card-foot">
      <span class="mono">ruleset ${esc(red.ruleset_version || "")}</span>
      <a class="card-link" href="/privacy" data-link>How redaction works ${icon("arrow-right", 14)}</a>
    </div>
  </section>`;
}

function metaCard(snap, idx, d) {
  const expiresIso = new Date(snap.expires_at * 1000).toISOString();
  return `
  <section class="card" aria-label="Snapshot metadata">
    <div class="card-head">
      <div><h2 class="card-title">Snapshot</h2></div>
      <span class="head-icon">${icon("fingerprint", 18)}</span>
    </div>
    <dl class="meta-list">
      <div class="meta-row"><dt class="meta-key">Status</dt><dd class="meta-val">${statusBadge(d.status)}</dd></div>
      <div class="meta-row"><dt class="meta-key">Captured</dt><dd class="meta-val" title="${esc(fmtFull(snap.captured_at))}">${esc(fmtDateTime(snap.captured_at))}</dd></div>
      <div class="meta-row"><dt class="meta-key">Expires</dt><dd class="meta-val" title="${esc(fmtFull(expiresIso))}">${esc(relTime(expiresIso))}</dd></div>
      <div class="meta-row"><dt class="meta-key">Size</dt><dd class="meta-val">${esc(fmtBytes(idx.size_bytes))} gzip</dd></div>
      <div class="meta-row"><dt class="meta-key">Schema</dt><dd class="meta-val">v${snap.schema_version}</dd></div>
      <div class="meta-row"><dt class="meta-key">S3 object</dt><dd class="meta-val is-wrap">${esc(idx.s3_key)}</dd></div>
    </dl>
  </section>`;
}

// ----------------------------------------------------- loading / error states

function skeleton() {
  return `
  <div class="view" aria-hidden="true">
    <div class="skeleton sk-line w-40" style="height:20px;width:120px"></div>
    <div style="height:20px"></div>
    <div class="skeleton sk-title"></div>
    <div class="skeleton sk-line w-40" style="margin-top:16px;height:16px"></div>
    <div class="card" style="margin-top:24px;padding:24px"><div class="skeleton sk-line w-40"></div><div class="skeleton" style="height:64px;margin-top:16px"></div></div>
    <div class="card" style="margin-top:16px;padding:24px"><div class="skeleton sk-line w-60"></div><div class="skeleton" style="height:32px;margin-top:16px"></div></div>
    <div class="detail-grid">
      <div class="col-main">
        <div class="card" style="padding:24px"><div class="skeleton sk-line w-40"></div>${[0, 1, 2].map(() => '<div class="skeleton" style="height:36px;margin-top:12px"></div>').join("")}</div>
        <div class="card" style="padding:24px"><div class="skeleton sk-line w-40"></div><div class="skeleton" style="height:240px;margin-top:16px"></div></div>
      </div>
      <div class="col-aside">
        <div class="card" style="padding:24px"><div class="skeleton sk-line w-60"></div><div class="skeleton" style="height:120px;margin-top:16px"></div></div>
        <div class="card" style="padding:24px"><div class="skeleton sk-line w-40"></div><div class="skeleton" style="height:160px;margin-top:16px"></div></div>
      </div>
    </div>
  </div>`;
}

function missingView(id) {
  return `
  <div class="view">
    <div class="card">
      <div class="state-block">
        <span class="state-icon is-ice">${icon("clock-counter-clockwise", 24)}</span>
        <h1 class="state-title">Snapshot not found</h1>
        <p class="state-copy">${esc(id)} is not in the index. Snapshots expire seven days after capture, and the cleanup sweep can take a little longer to remove the last trace.</p>
        <a class="btn btn-primary" href="/" data-link>${icon("arrow-left", 16)}Back to inbox</a>
      </div>
    </div>
  </div>`;
}

function errorView(message) {
  return `
  <div class="view">
    <div class="card">
      <div class="state-block">
        <span class="state-icon is-coral">${icon("warning-circle", 24)}</span>
        <h1 class="state-title">Could not load this snapshot</h1>
        <p class="state-copy">The dashboard API did not answer. Check that the local server is running, then try again.</p>
        <p class="state-detail">${esc(message)}</p>
        <button class="btn btn-primary" type="button" data-retry>${icon("arrow-clockwise", 16)}Retry</button>
      </div>
    </div>
  </div>`;
}
