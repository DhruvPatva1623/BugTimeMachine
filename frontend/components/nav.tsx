"use client";

import { motion } from "motion/react";
import { IconBrandGithub, IconArrowUpRight } from "@tabler/icons-react";
import { easeOut } from "@/lib/motion";

const links = [
  { label: "Features", href: "#features" },
  { label: "How it works", href: "#how" },
  { label: "Privacy", href: "#privacy" },
  { label: "FAQ", href: "#faq" },
];

export function LogoMark() {
  return (
    <svg viewBox="0 0 28 28" className="size-6" fill="none" aria-hidden>
      <circle cx="14" cy="14" r="10.5" stroke="currentColor" strokeOpacity="0.35" strokeWidth="1.4" />
      <path
        d="M14 8.5V14l3.8 2.2"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M4.5 10.5A10.5 10.5 0 0 1 14 3.5"
        stroke="#f0a35e"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
      <path
        d="M3.2 5.6l1.3 4.9 4.9-1.3"
        stroke="#f0a35e"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function Nav() {
  return (
    <motion.header
      initial={{ opacity: 0, y: -14, filter: "blur(8px)" }}
      animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
      transition={{ duration: 0.6, ease: easeOut, delay: 0.1 }}
      className="fixed inset-x-0 top-4 z-50 mx-auto flex w-[calc(100%-2rem)] max-w-3xl items-center justify-between gap-4 rounded-2xl border border-white/8 bg-ink-900/70 px-3 py-2 pl-4 shadow-pop backdrop-blur-xl"
    >
      <a href="#top" className="flex items-center gap-2 text-neutral-100">
        <LogoMark />
        <span className="font-display text-[15px] font-medium tracking-tight">
          BugTime<span className="text-ember-400">Machine</span>
        </span>
      </a>

      <nav className="hidden items-center gap-1 md:flex">
        {links.map((l) => (
          <a
            key={l.href}
            href={l.href}
            className="rounded-lg px-3 py-1.5 text-[13px] text-neutral-400 transition-colors duration-150 hover:bg-white/5 hover:text-neutral-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ember-500"
          >
            {l.label}
          </a>
        ))}
      </nav>

      <div className="flex items-center gap-1.5">
        <a
          href="https://github.com/DhruvPatva1623/BugTimeMachine"
          target="_blank"
          rel="noreferrer"
          aria-label="GitHub repository"
          className="grid size-8 place-items-center rounded-lg text-neutral-400 transition-colors hover:bg-white/5 hover:text-neutral-100"
        >
          <IconBrandGithub size={17} stroke={1.5} />
        </a>
        <a
          href="#install"
          className="group inline-flex h-8 items-center gap-1 rounded-lg bg-ember-500 px-3 text-[13px] font-medium text-ink-950 shadow-[inset_0_1px_0_rgb(255_255_255/0.35),0_0_30px_-4px] shadow-ember-500/50 transition-transform duration-150 ease-out active:scale-[0.97]"
        >
          Get started
          <IconArrowUpRight
            size={14}
            stroke={2}
            className="transition-transform duration-200 group-hover:translate-x-0.5 group-hover:-translate-y-0.5"
          />
        </a>
      </div>
    </motion.header>
  );
}
