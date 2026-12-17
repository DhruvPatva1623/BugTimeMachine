"use client";

import { motion } from "motion/react";
import {
  IconBug,
  IconClockBolt,
  IconDatabase,
  IconFingerprint,
  IconTerminal2,
} from "@tabler/icons-react";
import { Eyebrow } from "@/components/ui/eyebrow";
import { Reveal } from "@/components/ui/reveal";
import { cn } from "@/lib/utils";

function Cell({
  className,
  icon,
  title,
  body,
  children,
}: {
  className?: string;
  icon: React.ReactNode;
  title: string;
  body: string;
  children: React.ReactNode;
}) {
  return (
    <Reveal className={cn("group", className)}>
      <div className="relative flex h-full flex-col overflow-hidden rounded-2xl border border-white/7 bg-ink-900/60 p-6 transition-colors duration-300 hover:border-white/12 hover:bg-ink-900">
        <div
          aria-hidden
          className="pointer-events-none absolute -right-16 -top-16 size-48 rounded-full bg-ember-500/0 blur-3xl transition-colors duration-500 group-hover:bg-ember-500/10"
        />
        <div className="flex items-center gap-2.5">
          <span className="grid size-8 place-items-center rounded-lg border border-white/8 bg-white/[0.03] text-neutral-300 transition-colors duration-300 group-hover:text-ember-300">
            {icon}
          </span>
          <h3 className="text-[15px] font-medium text-neutral-100">{title}</h3>
        </div>
        <p className="mt-3 max-w-md text-[13px] leading-relaxed text-neutral-500">{body}</p>
        <div className="mt-6 flex-1">{children}</div>
      </div>
    </Reveal>
  );
}

const codeLine = "font-mono text-[11px] leading-[1.9]";

export function Features() {
  return (
    <section id="features" className="relative mx-auto max-w-7xl px-4 py-24 md:px-8 md:py-32">
      <div className="mb-14 max-w-2xl">
        <Reveal>
          <Eyebrow>What it does</Eyebrow>
        </Reveal>
        <Reveal delay={0.05}>
          <h2 className="mt-4 font-display text-3xl font-medium tracking-tight text-neutral-50 md:text-5xl">
            Everything a bug report
            <span className="font-serif italic text-ember-400"> should have been.</span>
          </h2>
        </Reveal>
        <Reveal delay={0.1}>
          <p className="mt-4 max-w-xl text-[15px] leading-relaxed text-neutral-400">
            The failing request, the state it read, and the exact stack trace - captured
            once, sanitized in your process, replayable forever.
          </p>
        </Reveal>
      </div>

      <div className="grid gap-4 md:grid-cols-6">
        {/* capture */}
        <Cell
          className="md:col-span-4"
          icon={<IconBug size={16} stroke={1.5} />}
          title="Capture without touching your code path"
          body="A decorator or ASGI middleware catches the unhandled error and records method, path, query, headers, body, app version and environment config."
        >
          <div className="rounded-xl border border-white/6 bg-ink-950/80 p-4">
            <div className="flex items-center justify-between border-b border-white/5 pb-2">
              <span className="font-mono text-[10px] text-neutral-600">handler.py</span>
              <span className="rounded border border-white/8 px-1.5 py-0.5 font-mono text-[9px] text-neutral-500">
                fail-open
              </span>
            </div>
            <pre className={cn(codeLine, "mt-3 text-neutral-400")}>
              <span className="text-neutral-600">import</span> bugtime{"\n\n"}
              <span className="text-ember-400">@bugtime.capture</span>
              {"\n"}
              <span className="text-neutral-600">def</span>{" "}
              <span className="text-neutral-200">handler</span>(event, context):{"\n"}
              {"    "}
              <span className="text-neutral-600">return</span> app(event, context)
            </pre>
          </div>
          <div className="mt-3 flex gap-2">
            {["decorator", "ASGI middleware", "zero deps"].map((t) => (
              <span
                key={t}
                className="rounded-md border border-white/6 bg-white/[0.02] px-2 py-1 font-mono text-[9.5px] text-neutral-500"
              >
                {t}
              </span>
            ))}
          </div>
        </Cell>

        {/* redaction */}
        <Cell
          className="md:col-span-2"
          icon={<IconFingerprint size={16} stroke={1.5} />}
          title="Redacted before it leaves"
          body="Allow-list first. Names, emails, phones, cards and tokens are replaced with same-shape fakes inside your app process."
        >
          <div className="space-y-2 font-mono text-[10.5px]">
            {[
              ["email", "jane.k@corp.io", "j•••.k@corp.io"],
              ["phone", "+91 98201 44321", "+91 9•••••21"],
              ["card", "4111 1111 1111 1111", "4532 •••• 1386"],
              ["token", "ghp_9x2…", "[dropped]"],
            ].map(([k, before, after], i) => (
              <motion.div
                key={k}
                initial={{ opacity: 0, x: -6 }}
                whileInView={{ opacity: 1, x: 0 }}
                viewport={{ once: true }}
                transition={{ delay: 0.15 + i * 0.08, duration: 0.4 }}
                className="flex items-center gap-2 rounded-md border border-white/5 bg-ink-950/60 px-2 py-1.5"
              >
                <span className="w-10 shrink-0 text-neutral-600">{k}</span>
                <span className="truncate text-neutral-600 line-through">{before}</span>
                <span className="text-ember-500">→</span>
                <span className="truncate text-ember-300">{after}</span>
              </motion.div>
            ))}
          </div>
        </Cell>

        {/* replay */}
        <Cell
          className="md:col-span-2"
          icon={<IconTerminal2 size={16} stroke={1.5} />}
          title="One command to replay"
          body="The CLI pulls the snapshot, boots your app locally and re-sends the recorded request - same environment, same crash."
        >
          <div className="rounded-lg border border-white/6 bg-ink-950/80 p-3 font-mono text-[10.5px] leading-[1.9]">
            <div className="text-neutral-500">
              <span className="text-neutral-600">$</span> bugtime replay 01MA1B
            </div>
            <div className="text-neutral-600">→ SAM CLI + Finch</div>
            <div className="text-ember-400">✗ KeyError: &apos;customer_id&apos;</div>
            <div className="mt-1 text-neutral-500">reproduced · 38s</div>
          </div>
        </Cell>

        {/* index */}
        <Cell
          className="md:col-span-2"
          icon={<IconDatabase size={16} stroke={1.5} />}
          title="Grouped and deduped"
          body="Snapshots land in S3 with an index record in DynamoDB, grouped by error signature and capped per window."
        >
          <div className="space-y-1.5 font-mono text-[10.5px]">
            {[
              ["KeyError: 'customer_id'", "×12"],
              ["ValueError: invalid literal", "×3"],
              ["ZeroDivisionError", "×1"],
            ].map(([sig, n], i) => (
              <div
                key={sig}
                className={cn(
                  "flex items-center justify-between rounded-md border border-white/5 px-2 py-1.5 transition-colors",
                  i === 0 ? "bg-ember-500/[0.06] text-ember-300" : "bg-ink-950/60 text-neutral-500",
                )}
              >
                <span className="truncate">{sig}</span>
                <span className={i === 0 ? "text-ember-400" : "text-neutral-600"}>{n}</span>
              </div>
            ))}
          </div>
        </Cell>

        {/* retention */}
        <Cell
          className="md:col-span-2"
          icon={<IconClockBolt size={16} stroke={1.5} />}
          title="Expires by default"
          body="Seven days, then gone: S3 lifecycle rules plus DynamoDB TTL. Every snapshot keeps an audit manifest of rules that fired."
        >
          <div className="flex items-center gap-5">
            <div className="relative grid size-20 shrink-0 place-items-center">
              <svg viewBox="0 0 80 80" className="absolute inset-0 -rotate-90">
                <circle cx="40" cy="40" r="34" stroke="rgb(255 255 255 / 0.06)" strokeWidth="4" fill="none" />
                <motion.circle
                  cx="40"
                  cy="40"
                  r="34"
                  stroke="oklch(0.71 0.17 47)"
                  strokeWidth="4"
                  strokeLinecap="round"
                  fill="none"
                  strokeDasharray="213.6"
                  initial={{ strokeDashoffset: 213.6 }}
                  whileInView={{ strokeDashoffset: 53 }}
                  viewport={{ once: true }}
                  transition={{ duration: 1.4, delay: 0.3, ease: [0.22, 1, 0.36, 1] }}
                />
              </svg>
              <span className="font-mono text-lg text-neutral-200">7d</span>
            </div>
            <div className="space-y-1 font-mono text-[10px] text-neutral-500">
              <div>S3 lifecycle ✓</div>
              <div>DynamoDB TTL ✓</div>
              <div>manifest ✓</div>
              <div className="text-neutral-600">no originals, ever</div>
            </div>
          </div>
        </Cell>
      </div>
    </section>
  );
}
