"use client";

import { motion } from "motion/react";
import { IconCheck, IconShieldLock } from "@tabler/icons-react";
import { Eyebrow } from "@/components/ui/eyebrow";
import { Reveal } from "@/components/ui/reveal";

const points = [
  ["Allow-list first", "Only known-safe fields (method, route, content type, error type) are kept as-is. Everything else is masked unless a rule marks it safe."],
  ["No secrets, ever", "Authorization headers, cookies and API keys are dropped entirely - not masked, dropped."],
  ["Shape preserved", "A 10-digit phone stays a 10-digit phone. A valid card stays Luhn-valid. The crash still happens."],
  ["Short-lived by default", "Seven days, then S3 lifecycle and DynamoDB TTL delete it. No manual cleanup, no hoarding."],
  ["Auditable", "Each snapshot records which rules fired - without the original values."],
];

const manifest = [
  { field: "customer.email", rule: "email", action: "fake" },
  { field: "customer.phone", rule: "phone.in", action: "fake" },
  { field: "payment.card", rule: "card.luhn", action: "fake" },
  { field: "headers.authorization", rule: "secret", action: "drop" },
  { field: "headers.cookie", rule: "secret", action: "drop" },
  { field: "body.password", rule: "secret", action: "drop" },
  { field: "body.items[].sku", rule: "safe-list", action: "keep" },
];

export function Privacy() {
  return (
    <section id="privacy" className="relative overflow-hidden border-t border-white/5">
      <div
        aria-hidden
        className="pointer-events-none absolute -left-40 top-1/3 h-[30rem] w-[30rem] rounded-full bg-ember-500/5 blur-[100px]"
      />
      <div className="mx-auto max-w-7xl px-4 py-24 md:px-8 md:py-32">
        <div className="grid gap-14 lg:grid-cols-12 lg:gap-10">
          <div className="lg:col-span-5">
            <Reveal>
              <Eyebrow>Privacy by construction</Eyebrow>
            </Reveal>
            <Reveal delay={0.05}>
              <h2 className="mt-4 font-display text-3xl font-medium tracking-tight text-neutral-50 md:text-5xl">
                Redaction runs
                <span className="font-serif italic text-ember-400"> inside your app.</span>
              </h2>
            </Reveal>
            <Reveal delay={0.1}>
              <p className="mt-4 max-w-md text-[15px] leading-relaxed text-neutral-400">
                Raw personal data never reaches the snapshot store - not S3, not logs,
                not the network. Designed for India&apos;s DPDP Act, 2023: collect the
                minimum, keep it briefly, document the purpose.
              </p>
            </Reveal>

            <div className="mt-10 space-y-6">
              {points.map(([t, b], i) => (
                <Reveal key={t} delay={0.05 + i * 0.04}>
                  <div className="flex gap-3">
                    <span className="mt-0.5 grid size-5 shrink-0 place-items-center rounded-full border border-ember-500/25 bg-ember-500/10 text-ember-400">
                      <IconCheck size={11} stroke={2.2} />
                    </span>
                    <div>
                      <h3 className="text-[13.5px] font-medium text-neutral-200">{t}</h3>
                      <p className="mt-1 max-w-md text-[12.5px] leading-relaxed text-neutral-500">{b}</p>
                    </div>
                  </div>
                </Reveal>
              ))}
            </div>
          </div>

          <div className="lg:col-span-7">
            <Reveal className="h-full">
              <div className="relative h-full overflow-hidden rounded-2xl border border-white/7 bg-ink-900/60 p-6 shadow-card md:p-8">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <span className="grid size-8 place-items-center rounded-lg border border-white/8 bg-white/[0.03] text-ember-400">
                      <IconShieldLock size={16} stroke={1.5} />
                    </span>
                    <div>
                      <div className="text-[13px] font-medium text-neutral-200">redaction manifest</div>
                      <div className="font-mono text-[10px] text-neutral-600">
                        snapshot 01MA1BY4… · orders-api
                      </div>
                    </div>
                  </div>
                  <span className="rounded-full border border-emerald-400/20 bg-emerald-400/5 px-2.5 py-1 font-mono text-[9.5px] uppercase tracking-wider text-emerald-300/90">
                    0 originals stored
                  </span>
                </div>

                <div className="mt-6 overflow-hidden rounded-xl border border-white/6">
                  <div className="grid grid-cols-[1.6fr_1fr_0.7fr] gap-2 border-b border-white/6 bg-white/[0.02] px-4 py-2 font-mono text-[9.5px] uppercase tracking-[0.16em] text-neutral-600">
                    <span>field</span>
                    <span>rule</span>
                    <span className="text-right">action</span>
                  </div>
                  {manifest.map((row, i) => (
                    <motion.div
                      key={row.field}
                      initial={{ opacity: 0, x: -8 }}
                      whileInView={{ opacity: 1, x: 0 }}
                      viewport={{ once: true }}
                      transition={{ delay: 0.2 + i * 0.07, duration: 0.35 }}
                      className="grid grid-cols-[1.6fr_1fr_0.7fr] items-center gap-2 border-b border-white/4 px-4 py-2.5 font-mono text-[11px] last:border-0 hover:bg-white/[0.02]"
                    >
                      <span className="truncate text-neutral-400">{row.field}</span>
                      <span className="truncate text-neutral-600">{row.rule}</span>
                      <span className="text-right">
                        <span
                          className={
                            row.action === "drop"
                              ? "rounded bg-white/5 px-1.5 py-0.5 text-[9.5px] text-neutral-500"
                              : row.action === "fake"
                                ? "rounded bg-ember-500/10 px-1.5 py-0.5 text-[9.5px] text-ember-300"
                                : "rounded bg-emerald-400/5 px-1.5 py-0.5 text-[9.5px] text-emerald-300/80"
                          }
                        >
                          {row.action}
                        </span>
                      </span>
                    </motion.div>
                  ))}
                </div>

                <div className="mt-6 grid grid-cols-3 gap-3">
                  {[
                    ["7 days", "default retention"],
                    ["KMS", "encrypted at rest"],
                    ["IAM", "named developer roles"],
                  ].map(([v, k]) => (
                    <div key={k} className="rounded-lg border border-white/5 bg-ink-950/50 p-3">
                      <div className="font-mono text-[12px] text-neutral-300">{v}</div>
                      <div className="mt-0.5 text-[10px] text-neutral-600">{k}</div>
                    </div>
                  ))}
                </div>
              </div>
            </Reveal>
          </div>
        </div>
      </div>
    </section>
  );
}
