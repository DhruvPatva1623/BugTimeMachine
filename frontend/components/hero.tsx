"use client";

import { motion } from "motion/react";
import { IconArrowDownRight, IconTerminal2 } from "@tabler/icons-react";
import { Eyebrow } from "@/components/ui/eyebrow";
import { Magnetic } from "@/components/ui/magnetic";
import { ReplayWindow } from "@/components/replay-window";
import { easeOut } from "@/lib/motion";

const word = {
  hidden: { opacity: 0, y: "0.35em", filter: "blur(8px)" },
  show: (i: number) => ({
    opacity: 1,
    y: 0,
    filter: "blur(0px)",
    transition: { duration: 0.6, ease: easeOut, delay: 0.15 + i * 0.07 },
  }),
};

export function Hero() {
  const words = ["Production", "crashes,", "replayed", "locally."];

  return (
    <section id="top" className="relative overflow-hidden pb-16 pt-32 md:pb-24 md:pt-40">
      <div aria-hidden className="hero-grid pointer-events-none absolute inset-0" />
      <div
        aria-hidden
        className="pointer-events-none absolute left-1/2 top-[-18rem] h-[36rem] w-[64rem] -translate-x-1/2 rounded-full bg-ember-500/12 blur-[120px]"
      />
      <div className="grain relative mx-auto max-w-7xl px-4 md:px-8">
        <div className="grid items-center gap-14 lg:grid-cols-12 lg:gap-10">
          <div className="lg:col-span-6">
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5, ease: easeOut }}
              className="mb-6"
            >
              <Eyebrow>Privacy-first debugging for AWS Lambda</Eyebrow>
            </motion.div>

            <h1 className="font-display text-[2.75rem] font-medium leading-[1.02] tracking-[-0.03em] text-neutral-50 sm:text-6xl xl:text-[4.4rem]">
              {words.map((w, i) => (
                <motion.span
                  key={w}
                  custom={i}
                  variants={word}
                  initial="hidden"
                  animate="show"
                  className={
                    w === "replayed"
                      ? "inline-block font-serif italic tracking-normal text-ember-400 text-ember-glow"
                      : "inline-block"
                  }
                >
                  {w}
                  {i < words.length - 1 ? "\u00A0" : ""}
                </motion.span>
              ))}
            </h1>

            <motion.p
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.6, ease: easeOut, delay: 0.55 }}
              className="mt-6 max-w-xl text-base leading-relaxed text-neutral-400 md:text-lg"
            >
              Bug Time Machine captures a sanitized snapshot of every failed request
              and replays it on your laptop - the same crash, without ever storing a
              user&apos;s personal data.
            </motion.p>

            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.6, ease: easeOut, delay: 0.7 }}
              className="mt-9 flex flex-wrap items-center gap-3"
            >
              <Magnetic strength={0.25}>
                <a
                  href="#install"
                  className="group inline-flex h-11 items-center gap-2 rounded-xl bg-ember-500 px-5 text-sm font-medium text-ink-950 shadow-[inset_0_1px_0_rgb(255_255_255/0.35),0_1px_2px_rgb(0_0_0/0.4),0_0_60px_-6px] shadow-ember-500/60 transition-transform duration-150 ease-out active:scale-[0.97]"
                >
                  <IconTerminal2 size={16} stroke={1.8} />
                  Install the CLI
                </a>
              </Magnetic>
              <a
                href="#how"
                className="group inline-flex h-11 items-center gap-2 rounded-xl border border-white/10 bg-white/[0.03] px-5 text-sm text-neutral-300 transition-colors duration-150 hover:border-white/20 hover:bg-white/[0.06] hover:text-neutral-100"
              >
                See how it works
                <IconArrowDownRight
                  size={16}
                  stroke={1.6}
                  className="transition-transform duration-200 group-hover:translate-x-0.5 group-hover:translate-y-0.5"
                />
              </a>
            </motion.div>

            <motion.dl
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ duration: 0.6, delay: 0.95 }}
              className="mt-10 flex flex-wrap gap-x-8 gap-y-4 border-t border-white/6 pt-6"
            >
              {[
                ["< 0.5 ms", "overhead on normal requests"],
                ["0", "personal data stored"],
                ["fail-open", "capture never breaks the app"],
              ].map(([v, k]) => (
                <div key={k}>
                  <dt className="font-mono text-sm text-neutral-200">{v}</dt>
                  <dd className="mt-0.5 text-[11px] text-neutral-500">{k}</dd>
                </div>
              ))}
            </motion.dl>
          </div>

          <div className="lg:col-span-6">
            <ReplayWindow />
          </div>
        </div>
      </div>
    </section>
  );
}
