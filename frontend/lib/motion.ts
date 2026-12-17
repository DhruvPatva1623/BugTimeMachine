export const easeOut = [0.22, 1, 0.36, 1] as [number, number, number, number];
export const easeInOut = [0.65, 0, 0.35, 1] as [number, number, number, number];

export const spring = {
  soft: { type: "spring", stiffness: 120, damping: 18 } as const,
  snappy: { type: "spring", stiffness: 400, damping: 30 } as const,
  premium: { type: "spring", stiffness: 100, damping: 15 } as const,
  magnetic: { type: "spring", stiffness: 150, damping: 25, mass: 0.3 } as const,
  morph: { type: "spring", stiffness: 260, damping: 40 } as const,
};

export const stagger = {
  hidden: {},
  show: { transition: { staggerChildren: 0.08 } },
};

export const reveal = {
  initial: { opacity: 0, filter: "blur(10px)", y: 12 },
  whileInView: { opacity: 1, filter: "blur(0px)", y: 0 },
  viewport: { once: true, margin: "-80px" },
  transition: { duration: 0.55, ease: easeOut },
};
