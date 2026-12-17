import Link from "next/link";

export default function NotFound() {
  return (
    <main className="grain grid min-h-dvh place-items-center px-6">
      <div className="text-center">
        <p className="font-mono text-[10px] uppercase tracking-[0.2em] text-neutral-600">404</p>
        <h1 className="mt-3 font-display text-3xl tracking-tight text-neutral-100">
          This page <span className="font-serif italic text-ember-400">rewound too far.</span>
        </h1>
        <p className="mt-2 text-sm text-neutral-500">The snapshot you wanted does not exist.</p>
        <Link
          href="/"
          className="mt-6 inline-flex h-10 items-center rounded-xl border border-white/10 px-4 text-sm text-neutral-300 transition-colors hover:border-white/20 hover:text-neutral-100"
        >
          Back to Bug Time Machine
        </Link>
      </div>
    </main>
  );
}
