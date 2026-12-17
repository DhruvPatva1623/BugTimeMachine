"use client";

import { motion } from "motion/react";
import { cn } from "@/lib/utils";
import { easeOut } from "@/lib/motion";

export function TextGenerate({
  text,
  step = 0.08,
  className,
}: {
  text: string;
  step?: number;
  className?: string;
}) {
  return (
    <motion.p className={className} aria-label={text}>
      {text.split(" ").map((word, i) => (
        <motion.span
          key={`${word}-${i}`}
          aria-hidden
          className="inline-block"
          initial={{ opacity: 0, filter: "blur(10px)", y: 8 }}
          animate={{ opacity: 1, filter: "blur(0px)", y: 0 }}
          transition={{ duration: 0.45, ease: easeOut, delay: 0.15 + i * step }}
        >
          {word}
          {i < text.split(" ").length - 1 ? "\u00A0" : ""}
        </motion.span>
      ))}
    </motion.p>
  );
}
