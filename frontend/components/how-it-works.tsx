"use client";

import { useState } from "react";
import { motion } from "motion/react";
import { Eyebrow } from "@/components/ui/eyebrow";
import { Reveal } from "@/components/ui/reveal";
import { cn } from "@/lib/utils";

const steps = [
  {
    n: "01",
    title: "A request fails",
    body: "An unhandled error fires in your Lambda. The capture decorator or ASGI middleware records the request - method, path, headers, body, app version, environment.",
    visual: (
      <div className="font-mono text-[11px] leading-[2]">
        <div className="text-neutral-500">POST /orders/4921</div>
        <div className="text-neutral-600">content-type: application/json</div>
        <div className="text-neutral-600">&quot;items&quot;: [ ... ]</div>
        <div className="mt-2 text-ember-400">✗ KeyError: &apos;customer_id&apos;</div>
      </div>
    ),
  },
  {
    n: "02",
    title: "Personal data is masked",
    body: "Before anything is written, redaction runs inside your process: name and pattern rules, allow-list first, shape-preserving fakes. Secrets are dropped entirely.",
    visual: (
      <div className="space-y-1.5 font-mono text-[11px]">
        <div className="flex justify-between gap-3">
          <span className="text-neutral-600">email</span>
          <span>
            <span className="text-neutral-600 line-through">jane@corp.io</span>{" "}
            <span className="text-ember-500">→</span>{" "}
            <span className="text-ember-300">j••@corp.io</span>
          </span>
        </div>
        <div className="flex justify-between gap-3">
          <span className="text-neutral-600">authorization</span>
          <span className="text-ember-300">[dropped]</span>
        </div>
        <div className="pt-1 text-[10px] text-neutral-600">shape preserved · same length, same type</div>
      </div>
    ),
  },
  {
    n: "03",
    title: "Stored, indexed, announced",
    body: "The sanitized snapshot goes to S3 under KMS. A DynamoDB index record groups it by error signature, applies dedupe and daily caps, and SNS raises the alert - with the snapshot ID.",
    visual: (
      <div className="grid grid-cols-3 gap-2 font-mono text-[10px]">
        {[
          ["S3", "snapshot.json.gz"],
          ["DynamoDB", "signature index"],
          ["SNS", "alert + ID"],
        ].map(([k, v]) => (
          <div key={k} className="rounded-lg border border-white/6 bg-ink-950/70 p-2.5">
            <div className="text-neutral-300">{k}</div>
            <div className="mt-1 text-neutral-600">{v}</div>
          </div>
        ))}
      </div>
    ),
  },
  {
    n: "04",
    title: "You get the alert",
    body: "One notification, one ID, one command away from the crash. No log archaeology, no asking the user what they clicked.",
    visual: (
      <div className="flex items-start gap-3 rounded-lg border border-white/6 bg-ink-950/70 p-3">
        <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-md bg-ember-500/10 text-ember-400">
          !
        </span>
        <div className="font-mono text-[11px] leading-relaxed">
          <div className="text-neutral-300">New crash · orders-api</div>
          <div className="text-neutral-500">KeyError: &apos;customer_id&apos;</div>
          <div className="mt-1 text-ember-300">01MA1BY4NJD8EAH5YPSQ2N97EA</div>
        </div>
      </div>
    ),
  },
  {
    n: "05",
    title: "Replay it locally",
    body: "The CLI fetches the snapshot, starts your app through SAM CLI and Finch, and re-sends the exact request. If external state was missing, it says so instead of pretending.",
    visual: (
      <div className="rounded-lg border border-white/6 bg-ink-950/80 p-3 font-mono text-[11px] leading-[2]">
        <div>
          <span className="text-neutral-600">$</span>{" "}
          <span className="text-neutral-300">bugtime replay 01MA1B</span>
        </div>
        <div className="text-neutral-600">→ pulled snapshot (sanitized)</div>
        <div className="text-neutral-600">→ booted orders-api · SAM + Finch</div>
        <div className="text-ember-400">✗ crash reproduced</div>
      </div>
    ),
  },
  {
    n: "06",
    title: "Fix it, keep it",
    body: "You debug on your machine, fix the bug, and turn the snapshot into a regression test - so the same production crash can never come back quietly.",
    visual: (
      <div className="rounded-lg border border-white/6 bg-ink-950/80 p-3 font-mono text-[11px] leading-[2]">
        <div>
          <span className="text-neutral-600">$</span>{" "}
          <span className="text-neutral-300">bugtime test add 01MA1B</span>
        </div>
        <div className="text-neutral-600">→ tests/test_orders_4921.py</div>
        <div className="mt-1 text-emerald-300/90">✓ regression test written</div>
      </div>
    ),
  },
];

export function HowItWorks() {
  const [active, setActive] = useState(0);

  return (
    <section id="how" className="relative border-t border-white/5">
      <div className="mx-auto max-w-7xl px-4 py-24 md:px-8 md:py-32">
        <div className="grid gap-12 lg:grid-cols-12 lg:gap-16">
          <div className="lg:col-span-5">
            <div className="lg:sticky lg:top-28">
              <Reveal>
                <Eyebrow>How it works</Eyebrow>
              </Reveal>
              <Reveal delay={0.05}>
                <h2 className="mt-4 font-display text-3xl font-medium tracking-tight text-neutral-50 md:text-5xl">
                  From alert to
                  <span className="font-serif italic text-ember-400"> local crash.</span>
                </h2>
              </Reveal>
              <Reveal delay={0.1}>
                <p className="mt-4 max-w-md text-[15px] leading-relaxed text-neutral-400">
                  Six steps, one of them yours. The user&apos;s data is masked at step two,
                  before anything leaves the app.
                </p>
              </Reveal>

              <div className="mt-10 hidden lg:block">
                <div className="relative space-y-1">
                  <div className="absolute bottom-2 left-[7px] top-2 w-px bg-white/6" />
                  {steps.map((s, i) => (
                    <motion.div
                      key={s.n}
                      animate={{ opacity: i === active ? 1 : 0.35 }}
                      transition={{ duration: 0.3 }}
                      className="relative flex items-center gap-3 py-2"
                    >
                      <span
                        className={cn(
                          "relative z-10 size-[15px] rounded-full border transition-colors duration-300",
                          i === active
                            ? "border-ember-400 bg-ember-500 shadow-[0_0_12px_2px] shadow-ember-500/40"
                            : "border-white/15 bg-ink-950",
                        )}
                      />
                      <span
                        className={cn(
                          "font-mono text-[11px] transition-colors duration-300",
                          i === active ? "text-neutral-200" : "text-neutral-600",
                        )}
                      >
                        {s.n} · {s.title}
                      </span>
                    </motion.div>
                  ))}
                </div>
              </div>
            </div>
          </div>

          <div className="lg:col-span-7">
            <div className="space-y-5">
              {steps.map((s, i) => (
                <motion.article
                  key={s.n}
                  onViewportEnter={() => setActive(i)}
                  viewport={{ margin: "-45% 0px -45% 0px" }}
                  initial={{ opacity: 0, y: 24 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
                  className={cn(
                    "overflow-hidden rounded-2xl border p-6 transition-colors duration-300 md:p-8",
                    i === active
                      ? "border-ember-500/20 bg-ink-900/70"
                      : "border-white/6 bg-ink-900/30",
                  )}
                >
                  <div className="flex items-baseline gap-3">
                    <span className="font-mono text-[11px] text-ember-400">{s.n}</span>
                    <h3 className="font-display text-xl font-medium tracking-tight text-neutral-100 md:text-2xl">
                      {s.title}
                    </h3>
                  </div>
                  <p className="mt-3 max-w-xl text-[13.5px] leading-relaxed text-neutral-400">
                    {s.body}
                  </p>
                  <div className="mt-6 rounded-xl border border-white/5 bg-ink-950/50 p-4">
                    {s.visual}
                  </div>
                </motion.article>
              ))}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
