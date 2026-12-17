import { Reveal } from "@/components/ui/reveal";

const stack = [
  "AWS Lambda",
  "Amazon S3",
  "DynamoDB",
  "EventBridge",
  "SNS alerts",
  "SAM CLI",
  "Finch · Docker",
  "Python 3.11+",
];

export function StackStrip() {
  return (
    <section className="relative border-y border-white/5 bg-ink-900/40">
      <div className="mx-auto max-w-7xl px-4 py-6 md:px-8">
        <Reveal>
          <div className="flex flex-col items-start gap-4 md:flex-row md:items-center md:gap-8">
            <span className="shrink-0 font-mono text-[10px] uppercase tracking-[0.2em] text-neutral-600">
              Runs on the stack you already use
            </span>
            <div className="mask-x-fade flex flex-wrap items-center gap-x-6 gap-y-2 md:gap-x-8">
              {stack.map((s) => (
                <span
                  key={s}
                  className="font-mono text-[12px] text-neutral-500 transition-colors duration-200 hover:text-neutral-300"
                >
                  {s}
                </span>
              ))}
            </div>
          </div>
        </Reveal>
      </div>
    </section>
  );
}
