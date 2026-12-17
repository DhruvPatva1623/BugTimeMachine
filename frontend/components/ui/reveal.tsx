"use client";

import { motion } from "motion/react";
import { cn } from "@/lib/utils";
import { easeOut } from "@/lib/motion";

export function Reveal({
  children,
  delay = 0,
  className,
  y = 12,
}: {
  children: React.ReactNode;
  delay?: number;
  className?: string;
  y?: number;
}) {
  return (
    <motion.div
      initial={{ opacity: 0, filter: "blur(10px)", y }}
      whileInView={{ opacity: 1, filter: "blur(0px)", y: 0 }}
      viewport={{ once: true, margin: "-80px" }}
      transition={{ duration: 0.55, ease: easeOut, delay }}
      className={className}
    >
      {children}
    </motion.div>
  );
}
