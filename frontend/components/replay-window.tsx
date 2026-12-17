"use client";

import { motion } from "motion/react";
import { IconPlayerPlayFilled, IconShieldCheck } from "@tabler/icons-react";
import { easeOut } from "@/lib/motion";

const container = {
  hidden: {},
  show: { transition: { staggerChildren: 0.16, delayChildren: 0.5 } },
};

const line = {
  hidden: { opacity: 0, y: 6, filter: "blur(4px)" },
  show: { opacity: 1, y: 0, filter: "blur(0px)", transition: { duration: 0.4, ease: easeOut } },
};

function Prompt({ children }: { children: React.ReactNode }) {
  return <span className="text-neutral-500">{children}</span>;
}

function Ok({ children }: { children: React.ReactNode }) {
  return <span className="text-neutral-300">{children}</span>;
}

function Dim({ children }: { children: React.ReactNode }) {
  return <span className="text-neutral-500">{children}</span>;
}

function Err({ children }: { children: React.ReactNode }) {
  return <span className="text-ember-400">{children}</span>;
}

function Masked({ children }: { children: React.ReactNode }) {
  return (
    <span className="relative rounded-[3px] bg-ember-500/10 px-1 text-ember-300 ring-1 ring-inset ring-ember-500/20">
      {children}
    </span>
  );
}

function Key({ children }: { children: React.ReactNode }) {
  return <span className="text-neutral-400">&quot;{children}&quot;</span>;
}

function Str({ children }: { children: React.ReactNode }) {
  return <span className="text-neutral-300">&quot;{children}&quot;</span>;
}

export function ReplayWindow() {
  return (
    <motion.div
      initial={{ opacity: 0, y: 24, scale: 0.97, filter: "blur(10px)" }}
      animate={{ opacity: 1, y: 0, scale: 1, filter: "blur(0px)" }}
      transition={{ duration: 0.8, ease: easeOut, delay: 0.25 }}
      className="relative w-full"
    >
      {/* glow behind the window */}
      <div
        aria-hidden
        className="absolute -inset-6 -z-10 rounded-[2rem] bg-ember-500/10 blur-3xl"
      />

      <div className="overflow-hidden rounded-2xl border border-white/8 bg-ink-900/90 shadow-pop backdrop-blur">
        {/* title bar */}
        <div className="flex items-center justify-between border-b border-white/6 px-4 py-2.5">
          <div className="flex items-center gap-3">
            <div className="flex gap-1.5">
              <span className="size-2 rounded-full bg-white/10" />
              <span className="size-2 rounded-full bg-white/10" />
              <span className="size-2 rounded-full bg-white/10" />
            </div>
            <span className="font-mono text-[10.5px] text-neutral-500">
              orders-api <span className="text-neutral-700">·</span> replay
            </span>
          </div>
          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-400/20 bg-emerald-400/5 px-2 py-0.5 font-mono text-[9.5px] uppercase tracking-wider text-emerald-300/90">
            <IconShieldCheck size={11} stroke={1.5} />
            sanitized
          </span>
        </div>

        <div className="grid gap-0 sm:grid-cols-[1.15fr_1fr]">
          {/* terminal */}
          <motion.div
            variants={container}
            initial="hidden"
            animate="show"
            className="border-b border-white/6 p-4 font-mono text-[11px] leading-[1.9] sm:border-b-0 sm:border-r"
          >
            <motion.div variants={line}>
              <Prompt>$</Prompt> <Ok>bugtime replay 01MA1BY4NJD8</Ok>
            </motion.div>
            <motion.div variants={line}>
              <Dim>→ fetched snapshot</Dim> <Dim>· 4.2 KB</Dim>
            </motion.div>
            <motion.div variants={line}>
              <Dim>→ 14 fields redacted before store</Dim>
            </motion.div>
            <motion.div variants={line}>
              <Dim>→ booting orders-api (SAM + Finch)</Dim>
            </motion.div>
            <motion.div variants={line}>
              <Dim>→ replaying</Dim> <Ok>POST /orders/4921</Ok>
            </motion.div>
            <motion.div variants={line} className="mt-4">
              <Err>✗ KeyError: &apos;customer_id&apos;</Err>
            </motion.div>
            <motion.div variants={line}>
              <Dim>  file app.py, line 42, in create_order</Dim>
            </motion.div>
            <motion.div variants={line} className="mt-1">
              <Ok>→ crash reproduced locally</Ok> <Dim>· 38s</Dim>
            </motion.div>

            <motion.div variants={line} className="mt-4 flex items-center gap-2">
              <span className="relative flex size-2">
                <span className="absolute inline-flex size-full animate-ping rounded-full bg-ember-500 opacity-40" />
                <span className="relative inline-flex size-2 rounded-full bg-ember-500" />
              </span>
              <span className="text-[10px] uppercase tracking-[0.18em] text-neutral-500">
                same stack trace
              </span>
            </motion.div>
          </motion.div>

          {/* snapshot */}
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 1.1, duration: 0.6 }}
            className="p-4 font-mono text-[10.5px] leading-[1.95]"
          >
            <div className="mb-2 flex items-center justify-between">
              <span className="text-[9.5px] uppercase tracking-[0.18em] text-neutral-600">
                snapshot
              </span>
              <span className="text-[9.5px] text-neutral-600">01MA1BY4…97EA</span>
            </div>
            <div className="text-neutral-600">{"{"}</div>
            <div className="pl-3">
              <Key>method</Key>: <Str>POST</Str>,
            </div>
            <div className="pl-3">
              <Key>path</Key>: <Str>/orders/4921</Str>,
            </div>
            <div className="pl-3">
              <Key>headers</Key>: {"{"}
            </div>
            <div className="pl-6">
              <Key>authorization</Key>: <Masked>[dropped]</Masked>,
            </div>
            <div className="pl-6">
              <Key>cookie</Key>: <Masked>[dropped]</Masked>
            </div>
            <div className="pl-3">{"},"}</div>
            <div className="pl-3">
              <Key>body</Key>: {"{"}
            </div>
            <div className="pl-6">
              <Key>email</Key>: <Masked>j•••@example.com</Masked>,
            </div>
            <div className="pl-6">
              <Key>phone</Key>: <Masked>+91 9•••••21</Masked>,
            </div>
            <div className="pl-6">
              <Key>card</Key>: <Masked>4532 •••• 1386</Masked>
            </div>
            <div className="pl-3">{"}"}</div>
            <div className="text-neutral-600">{"}"}</div>

            <div className="mt-3 flex flex-wrap gap-1.5 border-t border-white/6 pt-3">
              {["email", "phone", "card", "auth"].map((r) => (
                <span
                  key={r}
                  className="rounded-md border border-white/8 bg-white/[0.03] px-1.5 py-0.5 text-[9px] text-neutral-400"
                >
                  {r} <span className="text-ember-400">masked</span>
                </span>
              ))}
            </div>
          </motion.div>
        </div>

        {/* timeline footer */}
        <div className="relative border-t border-white/6 px-4 py-3">
          <div className="mb-2.5 flex items-center justify-between">
            <span className="font-mono text-[9.5px] uppercase tracking-[0.18em] text-neutral-600">
              rewind · 00:38
            </span>
            <div className="inline-flex h-6 items-center gap-1.5 rounded-md bg-ember-500 px-2 text-[10.5px] font-medium text-ink-950 shadow-[inset_0_1px_0_rgb(255_255_255/0.35)]">
              <IconPlayerPlayFilled size={9} />
              Replay
            </div>
          </div>
          <div className="relative h-5">
            <div className="absolute inset-x-0 top-1/2 h-px -translate-y-1/2 bg-white/8" />
            <motion.div
              className="absolute left-0 top-1/2 h-px -translate-y-1/2 bg-gradient-to-r from-transparent via-ember-500/60 to-ember-400"
              initial={{ width: "0%" }}
              animate={{ width: ["0%", "88%"] }}
              transition={{ duration: 5.5, ease: "linear", repeat: Infinity, repeatDelay: 1.2 }}
            />
            <div className="absolute inset-0 flex items-center justify-between">
              {Array.from({ length: 24 }).map((_, i) => (
                <span
                  key={i}
                  className={`h-1.5 w-px ${i % 4 === 0 ? "bg-white/25" : "bg-white/10"}`}
                />
              ))}
            </div>
            <motion.div
              className="absolute top-1/2 size-2 -translate-y-1/2 rounded-full bg-ember-400 shadow-[0_0_12px_3px] shadow-ember-500/50"
              initial={{ left: "0%" }}
              animate={{ left: ["0%", "88%"] }}
              transition={{ duration: 5.5, ease: "linear", repeat: Infinity, repeatDelay: 1.2 }}
            />
          </div>
        </div>
      </div>
    </motion.div>
  );
}
