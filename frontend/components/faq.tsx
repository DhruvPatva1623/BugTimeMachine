"use client";

import { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { IconPlus } from "@tabler/icons-react";
import { Eyebrow } from "@/components/ui/eyebrow";
import { Reveal } from "@/components/ui/reveal";
import { easeOut } from "@/lib/motion";

const items = [
  {
    q: "Can the capture library break my app?",
    a: "No - it fails open. Every capture path is wrapped so an error in Bug Time Machine is swallowed and your handler's original response is returned. The normal path adds under 0.5 ms of overhead.",
  },
  {
    q: "What exactly gets stored?",
    a: "Only a sanitized snapshot: request method, path, query, headers (secrets dropped), body (personal data replaced with same-shape fakes), app version, environment config, error type and stack trace. Original values are never written to disk, logs or the network.",
  },
  {
    q: "How long do snapshots live?",
    a: "Seven days by default. S3 lifecycle rules and DynamoDB TTL delete them automatically; retention is configurable per deployment.",
  },
  {
    q: "Which runtime do I need?",
    a: "Python 3.11+ on AWS Lambda for the MVP - a @bugtime.capture decorator or ASGI middleware. The replay CLI runs on macOS, Linux and Windows via Finch or Docker.",
  },
  {
    q: "Do I need an AWS account?",
    a: "To deploy capture and storage, yes: S3, DynamoDB, KMS, SNS and CloudWatch are provisioned by the included CDK stack. The test suite runs fully offline with moto - no account needed.",
  },
  {
    q: "Is it open source?",
    a: "Yes, MIT licensed. The full source, docs and the sample app with three planted bugs are in the GitHub repository.",
  },
];

function Item({ q, a, i }: { q: string; a: string; i: number }) {
  const [open, setOpen] = useState(false);
  return (
    <Reveal delay={i * 0.03}>
      <div className="border-b border-white/6">
        <button
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          className="group flex w-full items-center justify-between gap-6 py-5 text-left focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ember-500"
        >
          <span className="text-[14.5px] text-neutral-200 transition-colors group-hover:text-neutral-50">
            {q}
          </span>
          <motion.span
            animate={{ rotate: open ? 45 : 0 }}
            transition={{ duration: 0.2, ease: easeOut }}
            className="grid size-6 shrink-0 place-items-center rounded-md border border-white/8 text-neutral-500 group-hover:text-neutral-300"
          >
            <IconPlus size={13} stroke={1.6} />
          </motion.span>
        </button>
        <AnimatePresence initial={false}>
          {open && (
            <motion.div
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: "auto", opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              transition={{ duration: 0.22, ease: easeOut }}
              className="overflow-hidden"
            >
              <p className="max-w-2xl pb-5 pr-10 text-[13px] leading-relaxed text-neutral-500">{a}</p>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </Reveal>
  );
}

export function Faq() {
  return (
    <section id="faq" className="mx-auto max-w-7xl px-4 py-24 md:px-8 md:py-32">
      <div className="grid gap-12 lg:grid-cols-12">
        <div className="lg:col-span-4">
          <Reveal>
            <Eyebrow>Questions</Eyebrow>
          </Reveal>
          <Reveal delay={0.05}>
            <h2 className="mt-4 font-display text-3xl font-medium tracking-tight text-neutral-50 md:text-4xl">
              The honest
              <span className="font-serif italic text-ember-400"> answers.</span>
            </h2>
          </Reveal>
          <Reveal delay={0.1}>
            <p className="mt-4 text-[13.5px] leading-relaxed text-neutral-500">
              Something missing? Open an issue on GitHub and it lands in the docs.
            </p>
          </Reveal>
        </div>
        <div className="lg:col-span-8">
          {items.map((it, i) => (
            <Item key={it.q} q={it.q} a={it.a} i={i} />
          ))}
        </div>
      </div>
    </section>
  );
}
