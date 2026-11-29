import { useEffect, useRef, useState } from "react";
import excerpt from "../content/pump-excerpt.json";
import { cx } from "./ui";

const W = 480;
const H = 160;
const GAIN = 80;
const LANE = 30;

function path(values: number[], base: number) {
  const step = W / values.length;
  const twice = values.concat(values);
  return twice
    .map((v, i) => {
      const y = Math.max(base - LANE, Math.min(base + LANE, base - v * GAIN));
      return `${i ? "L" : "M"}${(i * step).toFixed(1)},${y.toFixed(1)}`;
    })
    .join("");
}

const TRACES = [
  { name: "X axis", color: "var(--series-1)", d: path(excerpt.x, 48) },
  { name: "Y axis", color: "var(--series-2)", d: path(excerpt.y, 116) },
];
const PIPE = ["Window", "Features", "Model", "C library"];

export function SignalCard({ framed = true }: { framed?: boolean }) {
  const ref = useRef<HTMLElement>(null);
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const io = new IntersectionObserver(([e]) => setVisible(e.isIntersecting));
    io.observe(el);
    return () => io.disconnect();
  }, []);

  return (
    <figure
      ref={ref}
      className={cx("m-0 overflow-hidden bg-surface", framed && "rounded-box border border-line")}
      aria-label="Vibration recordings pass through a model window and become a C library"
    >
      <div className="flex items-center gap-4 border-b border-line px-4 py-2 text-caption">
        <span className="font-medium text-ink">Pump vibration</span>
        <span className="ml-auto flex items-center gap-4 text-ink-2">
          {TRACES.map((t) => (
            <span key={t.name} className="inline-flex items-center gap-2">
              <span className="h-[2px] w-3 rounded-full" style={{ background: t.color }} aria-hidden />
              {t.name}
            </span>
          ))}
        </span>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="block h-auto w-full bg-chart" role="presentation">
        <g className="signal-scroll" data-paused={!visible || undefined}>
          {TRACES.map((t) => (
            <path key={t.name} d={t.d} fill="none" stroke={t.color} strokeWidth="1.25" strokeLinejoin="round" />
          ))}
        </g>
        <rect x="304" y="6" width="104" height={H - 12} rx="6" fill="var(--signal)" fillOpacity="0.08" stroke="var(--signal)" />
        <rect x="312" y="12" width="88" height="20" rx="6" fill="var(--surface)" />
        <text x="356" y="26" fontSize="12" textAnchor="middle" fill="var(--signal-text)" fontFamily="var(--font-sans)" fontWeight="500">
          Model window
        </text>
      </svg>
      <ol className="m-0 flex list-none flex-wrap items-center gap-2 border-t border-line px-4 py-3 text-caption">
        {PIPE.map((step, i) => (
          <li key={step} className="flex items-center gap-2">
            {i ? <span className="block h-px w-4 bg-line-strong" aria-hidden /> : null}
            <span
              className={cx(
                "inline-flex h-6 items-center rounded-ctl border border-line px-2",
                i === PIPE.length - 1 ? "font-medium text-ink" : "text-ink-2",
              )}
            >
              {step}
            </span>
          </li>
        ))}
        <li className="ml-auto hidden text-ink-3 sm:block">Checked on the chip&apos;s emulator</li>
      </ol>
    </figure>
  );
}
