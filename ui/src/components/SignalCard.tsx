import { CheckCircle } from "@phosphor-icons/react";
import { motion, useReducedMotion } from "motion/react";
import { cx } from "./ui";

/* A scope-style picture of what the product does: three sensor axes scroll past one model window, and the
 * window feeds the pipeline that ends in a verified C library. Illustrative only: no numbers are shown. */
const W = 480;
const H = 168;

function trace(seed: number, amp: number, base: number) {
  // Integer cycles per W so the path tiles seamlessly when it scrolls by exactly W.
  const pts: string[] = [];
  for (let x = 0; x <= W * 2; x += 3) {
    const t = (x % W) / W;
    const burst = t > 0.62 && t < 0.74 ? 1.9 : 1;
    const y =
      base +
      amp *
        burst *
        (Math.sin(2 * Math.PI * (9 + seed) * t + seed) * 0.6 +
          Math.sin(2 * Math.PI * (23 + 2 * seed) * t + seed * 2) * 0.28 +
          Math.sin(2 * Math.PI * (41 + seed) * t) * 0.12);
    pts.push(`${x === 0 ? "M" : "L"}${x},${y.toFixed(1)}`);
  }
  return pts.join("");
}

const TRACES = [
  { d: trace(0, 15, 40), color: "var(--series-1)", name: "accel_x" },
  { d: trace(1, 12, 84), color: "var(--series-2)", name: "accel_y" },
  { d: trace(2, 10, 128), color: "var(--series-4)", name: "accel_z" },
];
const PIPE = ["Window", "Features", "Model", "C library"];

export function SignalCard({ framed = true }: { framed?: boolean }) {
  const calm = useReducedMotion();
  return (
    <figure
      className={cx("m-0 overflow-hidden bg-surface", framed && "rounded-[12px] border border-line")}
      aria-label="Recordings flow through a model window into a C library"
    >
      <div className="flex items-center gap-4 border-b border-line px-4 py-2 text-[12px]">
        <span className="font-medium text-ink">pump_vibration.csv</span>
        <span className="ml-auto flex items-center gap-3 text-ink-3">
          {TRACES.map((t) => (
            <span key={t.name} className="inline-flex items-center gap-1 font-mono">
              <span className="h-[2px] w-3 rounded-full" style={{ background: t.color }} aria-hidden />
              {t.name}
            </span>
          ))}
        </span>
      </div>
      <div className="relative bg-chart">
        <svg viewBox={`0 0 ${W} ${H}`} className="block h-auto w-full" role="presentation">
          <defs>
            <pattern id="signal-grid" width="24" height="24" patternUnits="userSpaceOnUse">
              <path d="M24 0H0V24" fill="none" stroke="var(--line)" strokeWidth="1" />
            </pattern>
          </defs>
          <rect width={W} height={H} fill="url(#signal-grid)" />
          <motion.g
            initial={{ x: 0 }}
            animate={calm ? { x: 0 } : { x: -W }}
            transition={calm ? undefined : { duration: 14, ease: "linear", repeat: Infinity }}
          >
            {TRACES.map((t) => (
              <path key={t.name} d={t.d} fill="none" stroke={t.color} strokeWidth="1.5" strokeLinejoin="round" />
            ))}
          </motion.g>
          <rect
            x="312"
            y="8"
            width="96"
            height={H - 16}
            rx="4"
            fill="var(--signal)"
            fillOpacity="0.07"
            stroke="var(--signal)"
            strokeDasharray="4 4"
          />
          <rect x="316" y="12" width="84" height="20" rx="4" fill="var(--surface)" stroke="var(--signal)" strokeOpacity="0.4" />
          <text x="358" y="26" fontSize="11" textAnchor="middle" fill="var(--signal-text)" fontFamily="var(--font-sans)">
            model window
          </text>
        </svg>
      </div>
      <ol className="m-0 flex list-none items-center gap-2 border-t border-line px-4 py-3 text-[12px]">
        {PIPE.map((step, i) => (
          <li key={step} className="flex min-w-0 items-center gap-2">
            {i ? <PipeLink delay={i} /> : null}
            <span
              className={cx(
                "inline-flex h-7 items-center gap-1 rounded-[6px] border px-2 font-medium",
                i === PIPE.length - 1 ? "border-ok/40 bg-ok-wash text-ok" : "border-line bg-surface-2 text-ink-2",
              )}
            >
              {i === PIPE.length - 1 ? <CheckCircle size={14} weight="fill" aria-hidden /> : null}
              {step}
            </span>
          </li>
        ))}
        <li className="ml-auto hidden text-ink-3 sm:block">verified on emulator</li>
      </ol>
    </figure>
  );
}

/** The link between two pipeline chips: a short rule with a dot that travels along it, staggered left to right. */
function PipeLink({ delay }: { delay: number }) {
  const calm = useReducedMotion();
  return (
    <span className="relative block h-px w-6 flex-none bg-line-strong/60" aria-hidden>
      {calm ? null : (
        <motion.span
          className="absolute -top-[2px] left-0 block h-[5px] w-[5px] rounded-full bg-signal"
          initial={{ x: 0, opacity: 0 }}
          animate={{ x: [0, 20], opacity: [0, 1, 0] }}
          transition={{ duration: 0.9, ease: "easeInOut", repeat: Infinity, repeatDelay: 1.8, delay: delay * 0.3 }}
        />
      )}
    </span>
  );
}
