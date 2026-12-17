"use client";

import { useState } from "react";
import { motion } from "motion/react";
import { IconBrandGithub, IconCheck, IconCopy, IconArrowUpRight } from "@tabler/icons-react";
import { Eyebrow } from "@/components/ui/eyebrow";
import { Reveal } from "@/components/ui/reveal";
import { Magnetic } from "@/components/ui/magnetic";

const command = [
  "git clone https://github.com/DhruvPatva1623/BugTimeMachine",
  "cd BugTimeMachine",
  "uv sync --group dev",
  "uv run bugtime --help",
].join("\n");

export function FinalCta() {
  const [copied, setCopied] = useState(false);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(command);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      /* clipboard unavailable */
    }
  };

  return (
    <section id="install" className="px-4 pb-24 md:px-8 md:pb-32">
      <Reveal>
        <div className="grain relative mx-auto max-w-7xl overflow-hidden rounded-3xl border border-white/8 bg-ink-900">
          <div
            aria-hidden
            className="pointer-events-none absolute left-1/2 top-[-14rem] h-[30rem] w-[54rem] -translate-x-1/2 rounded-full bg-ember-500/15 blur-[110px]"
          />
          <div className="relative grid gap-10 p-8 md:p-14 lg:grid-cols-12 lg:items-center">
            <div className="lg:col-span-6">
              <Eyebrow>Get started</Eyebrow>
              <h2 className="mt-4 font-display text-3xl font-medium tracking-tight text-neutral-50 md:text-5xl">
                Stop saying
                <span className="font-serif italic text-ember-400"> &ldquo;works on my machine.&rdquo;</span>
              </h2>
              <p className="mt-4 max-w-md text-[14px] leading-relaxed text-neutral-400">
                Clone it, run the offline suite, and replay your first crash in minutes.
                Python 3.11+ · MIT licensed.
              </p>
              <div className="mt-8 flex flex-wrap items-center gap-3">
                <Magnetic strength={0.2}>
                  <a
                    href="https://github.com/DhruvPatva1623/BugTimeMachine"
                    target="_blank"
                    rel="noreferrer"
                    className="group inline-flex h-11 items-center gap-2 rounded-xl bg-ember-500 px-5 text-sm font-medium text-ink-950 shadow-[inset_0_1px_0_rgb(255_255_255/0.35),0_0_50px_-8px] shadow-ember-500/60 transition-transform duration-150 active:scale-[0.97]"
                  >
                    <IconBrandGithub size={16} stroke={1.7} />
                    View on GitHub
                  </a>
                </Magnetic>
                <a
                  href="#faq"
                  className="inline-flex h-11 items-center gap-1.5 rounded-xl border border-white/10 px-5 text-sm text-neutral-300 transition-colors hover:border-white/20 hover:text-neutral-100"
                >
                  Read the FAQ
                  <IconArrowUpRight size={15} stroke={1.6} />
                </a>
              </div>
            </div>

            <div className="lg:col-span-6">
              <div className="overflow-hidden rounded-2xl border border-white/8 bg-ink-950/80 shadow-card">
                <div className="flex items-center justify-between border-b border-white/6 px-4 py-2.5">
                  <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-neutral-600">
                    terminal
                  </span>
                  <button
                    onClick={copy}
                    className="inline-flex items-center gap-1.5 rounded-md border border-white/8 px-2 py-1 font-mono text-[10px] text-neutral-400 transition-colors hover:bg-white/5 hover:text-neutral-200"
                  >
                    {copied ? <IconCheck size={11} /> : <IconCopy size={11} />}
                    {copied ? "copied" : "copy"}
                  </button>
                </div>
                <pre className="p-4 font-mono text-[11px] leading-[2.1] text-neutral-400 md:text-[12px]">
                  {command.split("\n").map((l, i) => (
                    <motion.div
                      key={l}
                      initial={{ opacity: 0, x: -6 }}
                      whileInView={{ opacity: 1, x: 0 }}
                      viewport={{ once: true }}
                      transition={{ delay: 0.15 + i * 0.12, duration: 0.35 }}
                    >
                      <span className="mr-2 text-neutral-700">$</span>
                      {i === 0 ? (
                        <>
                          git clone{" "}
                          <span className="text-neutral-300">
                            https://github.com/DhruvPatva1623/BugTimeMachine
                          </span>
                        </>
                      ) : (
                        <span className="text-neutral-300">{l}</span>
                      )}
                    </motion.div>
                  ))}
                </pre>
              </div>
            </div>
          </div>
        </div>
      </Reveal>
    </section>
  );
}
