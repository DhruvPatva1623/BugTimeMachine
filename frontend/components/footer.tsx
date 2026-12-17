import { LogoMark } from "@/components/nav";

const columns = [
  {
    title: "Product",
    links: [
      ["Features", "#features"],
      ["How it works", "#how"],
      ["Privacy", "#privacy"],
      ["FAQ", "#faq"],
    ],
  },
  {
    title: "Resources",
    links: [
      ["Documentation", "https://github.com/DhruvPatva1623/BugTimeMachine/tree/main/docs"],
      ["AWS setup", "https://github.com/DhruvPatva1623/BugTimeMachine/blob/main/docs/AWS_SETUP.md"],
      ["Architecture", "https://github.com/DhruvPatva1623/BugTimeMachine/blob/main/docs/ARCHITECTURE.md"],
    ],
  },
  {
    title: "Project",
    links: [
      ["GitHub", "https://github.com/DhruvPatva1623/BugTimeMachine"],
      ["Issues", "https://github.com/DhruvPatva1623/BugTimeMachine/issues"],
      ["MIT license", "https://github.com/DhruvPatva1623/BugTimeMachine/blob/main/LICENSE"],
    ],
  },
];

export function Footer() {
  return (
    <footer className="relative overflow-hidden border-t border-white/5">
      <div className="mx-auto max-w-7xl px-4 pb-6 pt-14 md:px-8">
        <div className="grid gap-10 md:grid-cols-[1.4fr_repeat(3,1fr)]">
          <div>
            <div className="flex items-center gap-2 text-neutral-200">
              <LogoMark />
              <span className="font-display text-[15px] font-medium tracking-tight">
                BugTime<span className="text-ember-400">Machine</span>
              </span>
            </div>
            <p className="mt-3 max-w-xs text-[12.5px] leading-relaxed text-neutral-500">
              Reproduce production crashes locally, without keeping anyone&apos;s
              personal data.
            </p>
          </div>
          {columns.map((col) => (
            <div key={col.title}>
              <h3 className="font-mono text-[10px] uppercase tracking-[0.18em] text-neutral-600">
                {col.title}
              </h3>
              <ul className="mt-4 space-y-2.5">
                {col.links.map(([label, href]) => (
                  <li key={label}>
                    <a
                      href={href}
                      target={href.startsWith("http") ? "_blank" : undefined}
                      rel={href.startsWith("http") ? "noreferrer" : undefined}
                      className="text-[12.5px] text-neutral-500 transition-colors hover:text-neutral-200"
                    >
                      {label}
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>

        <div className="group mt-14 select-none overflow-hidden">
          <div className="bg-gradient-to-b from-neutral-600/50 via-neutral-700/25 to-transparent bg-clip-text font-display text-[17.5vw] font-medium leading-[0.8] tracking-[-0.05em] text-transparent transition-colors duration-700 group-hover:from-ember-500/70 group-hover:via-ember-600/25">
            BUGTIME
          </div>
        </div>

        <div className="mt-6 flex flex-col items-start justify-between gap-3 border-t border-white/5 pt-5 pb-2 text-[11px] text-neutral-600 sm:flex-row sm:items-center">
          <span>© 2026 Bug Time Machine · Built for AWS Winter Hacks</span>
          <span className="font-mono">
            MIT · <span className="text-neutral-500">no personal data stored</span>
          </span>
        </div>
      </div>
    </footer>
  );
}
