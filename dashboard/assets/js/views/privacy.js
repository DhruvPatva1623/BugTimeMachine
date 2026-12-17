// Privacy: aggregated redaction ledger, pipeline and the rules that fired.
import { icon } from "../icons.js";
import { esc, actionTag, ruleLabel, ruleDesc, plural } from "../ui.js";
import { getPrivacy } from "../api.js";

export async function renderPrivacy(main, { ctx, token }) {
  main.innerHTML = skeleton();
  let data;
  try {
    data = await getPrivacy(ctx.state);
  } catch (error) {
    if (!ctx.isCurrent(token)) return;
    main.innerHTML = errorView(error.message);
    main.querySelector("[data-retry]")?.addEventListener("click", () => renderPrivacy(main, { ctx, token }));
    return;
  }
  if (!ctx.isCurrent(token)) return;

  main.innerHTML = page(data);
}

function page(data) {
  const t = data.totals;
  const rulesVersion = data.ruleset_versions.join(", ") || "unknown";
  return `
  <div class="view">
    <header class="page-head">
      <div>
        <h1 class="page-title">Privacy</h1>
        <p class="page-sub">Every snapshot is sanitized inside the app before it reaches storage, then scanned again at the indexer. These are the totals for <span class="mono">${esc(data.service)} / ${esc(data.env)}</span>.</p>
      </div>
      <span class="eyebrow">ruleset ${esc(rulesVersion)}</span>
    </header>

    <section class="stats" aria-label="Privacy totals">
      <article class="stat">
        <div class="stat-top"><span class="stat-label">Values faked</span><span class="stat-icon is-ice">${icon("snowflake", 16)}</span></div>
        <div class="stat-value">${t.faked}</div>
        <div class="stat-sub">Same shape as the original, so validation logic still breaks the same way.</div>
      </article>
      <article class="stat">
        <div class="stat-top"><span class="stat-label">Secrets dropped</span><span class="stat-icon">${icon("scissors", 16)}</span></div>
        <div class="stat-value">${t.dropped}</div>
        <div class="stat-sub">Auth headers, cookies, tokens and keys are removed before upload.</div>
      </article>
      <article class="stat">
        <div class="stat-top"><span class="stat-label">Snapshots rescanned</span><span class="stat-icon">${icon("shield-check", 16)}</span></div>
        <div class="stat-value">${t.snapshots_rescanned}</div>
        <div class="stat-sub"><span class="hl">${t.quarantined} quarantined</span> by the second scan at the indexer.</div>
      </article>
      <article class="stat">
        <div class="stat-top"><span class="stat-label">Personal data stored</span><span class="stat-icon is-ice">${icon("seal-check", 16)}</span></div>
        <div class="stat-value">${t.quarantined}</div>
        <div class="stat-sub">Second scan found nothing across ${plural(t.snapshots_rescanned, "snapshot")}.</div>
      </article>
    </section>

    <section class="card" style="margin-top:16px" aria-label="Redaction pipeline">
      <div class="card-head">
        <div>
          <h2 class="card-title">The redaction pipeline</h2>
          <p class="card-sub">Runs in process before the snapshot leaves your Lambda, then runs again at the indexer.</p>
        </div>
      </div>
      <div class="pipe-grid">
        ${[
          ["01", "scissors", "Drop secrets", "Authorization headers, cookies, tokens, passwords and API keys are removed entirely. They never become fakes."],
          ["02", "snowflake", "Fake the rest", "Allowlisted fields stay. Every other value becomes a fake of the same length, classes and separators. Cards stay Luhn valid, Aadhaar stays Verhoeff valid."],
          ["03", "shield-check", "Rescan at the index", "The indexer runs the pattern detectors again over every string. On a hit it moves the object to quarantine, deletes the original and pages the privacy owner."],
          ["04", "timer", "Expire on schedule", "S3 lifecycle and DynamoDB TTL remove snapshots after seven days. The app role can only write to one prefix: it cannot read, list or delete."],
        ]
          .map(
            ([num, ic, title, copy]) => `
        <div class="pipe-step">
          <div class="pipe-top"><span class="pipe-num">${num}</span><span class="pipe-icon">${icon(ic, 18)}</span></div>
          <h3 class="pipe-title">${title}</h3>
          <p class="pipe-copy">${copy}</p>
        </div>`,
          )
          .join("")}
      </div>
    </section>

    <section class="card" style="margin-top:16px" aria-label="Rules that fired">
      <div class="card-head">
        <div>
          <h2 class="card-title">Rules that fired</h2>
          <p class="card-sub">${plural(data.rules.length, "rule")} touched ${t.faked + t.dropped + t.truncated} values across ${plural(t.snapshots, "snapshot")}. Rules live in the repo and change by pull request.</p>
        </div>
      </div>
      <div class="rows-head cols-privacy">
        <span class="c-main">Rule</span><span class="c-where">Rule id and example path</span><span class="c-count">Hits</span><span class="c-state">Action</span>
      </div>
      <div class="rows">
        ${
          data.rules.length
            ? data.rules
                .map(
                  (r) => `
          <div class="row row-privacy">
            <div class="c-main">
              <span class="rule-name">${esc(ruleLabel(r.rule))}</span>
              <span class="rule-desc">${esc(ruleDesc(r.rule))}</span>
            </div>
            <span class="c-where" title="${esc(r.paths.join(", "))}">${esc(r.rule)} · ${esc(r.paths[0])}${r.paths.length > 1 ? ` +${r.paths.length - 1}` : ""}</span>
            <span class="c-count">${r.hits}</span>
            <span class="c-state">${actionTag(r.action)}</span>
          </div>`,
                )
                .join("")
            : '<div class="state-block"><span class="state-icon">' + icon("shield-check", 24) + '</span><h2 class="state-title">No rules have fired yet</h2><p class="state-copy">Once a failure is captured in this environment, the values it touched will be listed here.</p></div>'
        }
      </div>
    </section>

    <section class="card" style="margin-top:16px" aria-label="Guarantees">
      <div class="card-head">
        <div>
          <h2 class="card-title">What stays true</h2>
          <p class="card-sub">The tradeoffs that make local replays work without keeping personal data.</p>
        </div>
      </div>
      <div class="guarantees">
        ${[
          "Same value, same fake inside a snapshot. user.email equals billing.email still holds, so comparison bugs reproduce.",
          "Booleans, nulls and numbers under seven digits stay as they are, so logic like 100 / qty still fails.",
          "Long numbers and unlisted strings are faked, never replaced with a placeholder that would change the error.",
          "Snapshots sit in S3 and DynamoDB under a customer managed KMS key with short retention.",
          "Replay verdicts are written back to the snapshot, and every read is a CloudTrail data event.",
          "The capture library fails open: if redaction itself breaks, only metadata is sent.",
        ]
          .map((text) => `<div class="guarantee">${icon("check", 16)}<span>${esc(text)}</span></div>`)
          .join("")}
      </div>
    </section>

    <section class="card cta-strip" aria-label="See it on a snapshot">
      <p><strong>See it on a real request.</strong> Every snapshot page marks faked, shortened and dropped values inline, right where they were.</p>
      <a class="btn btn-primary" href="/" data-link>Open inbox ${icon("arrow-right", 16)}</a>
    </section>
  </div>`;
}

function skeleton() {
  return `
  <div class="view" aria-hidden="true">
    <div class="skeleton sk-title"></div>
    <div class="stats">
      ${[0, 1, 2, 3].map(() => '<div class="stat"><div class="skeleton sk-line w-40"></div><div class="skeleton sk-value"></div><div class="skeleton sk-line w-80"></div></div>').join("")}
    </div>
    <div class="card" style="margin-top:16px">${[0, 1].map(() => '<div class="skeleton sk-row"></div>').join("")}</div>
    <div class="card" style="margin-top:16px">${[0, 1, 2, 3].map(() => '<div class="skeleton sk-row"></div>').join("")}</div>
  </div>`;
}

function errorView(message) {
  return `
  <div class="view">
    <div class="panel">
      <div class="state-block">
        <span class="state-icon is-coral">${icon("warning-circle", 24)}</span>
        <h1 class="state-title">Could not load the privacy ledger</h1>
        <p class="state-copy">The dashboard API did not answer. Check that the local server is running, then try again.</p>
        <p class="state-detail">${esc(message)}</p>
        <button class="btn btn-primary" type="button" data-retry>${icon("arrow-clockwise", 16)}Retry</button>
      </div>
    </div>
  </div>`;
}
