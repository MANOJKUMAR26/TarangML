import { ArrowRight, CheckCircle } from "@phosphor-icons/react";
import { Fragment, useEffect, useRef, useState, type ReactNode } from "react";
import { Link } from "wouter";
import excerpt from "../content/pump-excerpt.json";
import { SignalCard } from "../components/SignalCard";
import { Prov, cx } from "../components/ui";
import { VendorLogo } from "../components/VendorLogo";
import { useCatalog, useProjects } from "../data";
import { bytes, num } from "../format";
import { Mark, Wordmark } from "../shell/TitleBar";

interface ProofNumber {
  value: number;
  tag: string;
  source: string;
}
interface Proof {
  dataset: string;
  run_date: string;
  chips: {
    rank: number;
    chip_id: string;
    family: string;
    vendor: string;
    vendor_name: string;
    latency_ms: ProofNumber | null;
    flash_bytes: ProofNumber | null;
    ram_bytes: ProofNumber | null;
    parity: { ok: boolean; matches: number | null; windows: number | null };
  }[];
}

const PROOF = Object.values(import.meta.glob<Proof>("../content/proof.json", { eager: true, import: "default" }))[0];

const WRAP = "mx-auto w-full max-w-[1160px] px-6";

function scrollTo(id: string) {
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  document.getElementById(id)?.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
}

function TryNow({ size = "lg" }: { size?: "md" | "lg" }) {
  return (
    <Link href="/new" className={cx("btn btn-primary", size === "lg" && "btn-lg")}>
      Try now
      <ArrowRight size={16} weight="bold" />
    </Link>
  );
}

export function Landing() {
  const scroller = useRef<HTMLDivElement>(null);
  return (
    <div ref={scroller} id="main" className="min-h-0 grow overflow-y-auto bg-paper">
      <Nav scroller={scroller} />
      <main>
        <Hero />
        <HowItWorks />
        {PROOF ? <ProofRun proof={PROOF} /> : null}
        <Questions />
        <Close />
      </main>
      <Footer />
    </div>
  );
}

function Nav({ scroller }: { scroller: React.RefObject<HTMLDivElement | null> }) {
  const projects = useProjects();
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const box = scroller.current;
    if (!box) return;
    const onScroll = () => setScrolled(box.scrollTop > 8);
    box.addEventListener("scroll", onScroll, { passive: true });
    return () => box.removeEventListener("scroll", onScroll);
  }, [scroller]);
  return (
    <header className={cx("sticky top-0 z-30 border-b bg-paper", scrolled ? "border-line" : "border-transparent")}>
      <div className={cx(WRAP, "flex h-16 items-center gap-8")}>
        <Link href="/" className="flex items-center gap-2 rounded-ctl" aria-label="TarangML">
          <Mark />
          <Wordmark className="text-h3" />
        </Link>
        <nav aria-label="Sections" className="hidden items-center gap-6 text-body text-ink-2 md:flex">
          <a
            href="#how"
            className="hover:text-ink"
            onClick={(e) => {
              e.preventDefault();
              scrollTo("how");
            }}
          >
            How it works
          </a>
          <a
            href="#questions"
            className="hover:text-ink"
            onClick={(e) => {
              e.preventDefault();
              scrollTo("questions");
            }}
          >
            Questions
          </a>
        </nav>
        <div className="ml-auto flex items-center gap-2">
          {projects.data?.length ? (
            <Link href="/home" className="btn btn-ghost">
              Open app
            </Link>
          ) : null}
          <TryNow size="md" />
        </div>
      </div>
    </header>
  );
}

function Hero() {
  return (
    <section aria-labelledby="hero-title">
      <div className={cx(WRAP, "pb-16 pt-16 lg:pt-24")}>
        <h1 id="hero-title" className="text-display font-semibold text-ink">
          <span className="block">Sensor recordings in.</span>
          <span className="block">A verified C library out.</span>
        </h1>
        <div className="mt-10 grid items-start gap-12 lg:grid-cols-[minmax(0,4fr)_minmax(0,7fr)]">
          <div>
            <p className="max-w-[40ch] text-lede text-ink-2">
              Describe what your device should detect and add recordings. TarangML finds the smallest working model and checks it on your
              chip&apos;s emulator.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-6">
              <TryNow />
              <a
                href="#how"
                className="text-body font-medium text-ink-2 underline-offset-4 hover:text-ink hover:underline"
                onClick={(e) => {
                  e.preventDefault();
                  scrollTo("how");
                }}
              >
                How it works
              </a>
            </div>
          </div>
          <SignalCard />
        </div>
      </div>
      <BuildsFor />
    </section>
  );
}

function BuildsFor() {
  const catalog = useCatalog();
  const vendors = catalog.data?.vendors ?? [];
  return (
    <div className={cx(WRAP, "pb-16")}>
      <div className="grid gap-6 border-t border-line pt-8 lg:grid-cols-[minmax(0,4fr)_minmax(0,7fr)] lg:gap-12">
        <span className="text-caption font-medium text-ink-3">Builds for</span>
        <ul className="m-0 grid min-h-16 list-none grid-cols-2 gap-x-8 gap-y-4 p-0 sm:grid-cols-3">
          {vendors.map((v) => (
            <li key={v.id}>
              <VendorLogo id={v.id} name={v.name} className="text-body text-ink-2" />
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

const STEPS: { name: string; line: string; picture: () => ReactNode }[] = [
  { name: "Brief", line: "Say what the device should notice, in plain words.", picture: () => <BriefPicture /> },
  { name: "Targets", line: "Set your limits. Pick a chip maker, or let all compete.", picture: () => <TargetsPicture /> },
  { name: "Data", line: "Add CSV recordings. Gaps and too little data are flagged first.", picture: () => <DataPicture /> },
  { name: "Training", line: "Simple rules first. It stops at the first model that passes.", picture: () => <TrainingPicture /> },
  { name: "Benchmark", line: "Every chip that fits is built, tested and ranked.", picture: () => <BenchmarkPicture /> },
  {
    name: "Deployment",
    line: "Download a signed C library that gives the same answers as the tested model.",
    picture: () => <DeploymentPicture />,
  },
];

function HowItWorks() {
  return (
    <section id="how" aria-labelledby="how-title" className="scroll-mt-16 border-t border-line">
      <div className={cx(WRAP, "grid gap-12 py-24 lg:grid-cols-[minmax(0,4fr)_minmax(0,8fr)]")}>
        <h2 id="how-title" className="text-section font-semibold lg:sticky lg:top-24 lg:self-start">
          How it works
        </h2>
        <ol className="m-0 list-none p-0">
          {STEPS.map((s, i) => (
            <li
              key={s.name}
              className="grid gap-6 border-t border-line py-8 first:border-t-0 first:pt-0 sm:grid-cols-[minmax(0,1fr)_minmax(0,300px)]"
            >
              <div className="flex gap-4">
                <span className="w-6 flex-none text-h3 tabular-nums text-ink-3">{i + 1}</span>
                <div>
                  <h3 className="text-h3 font-semibold">{s.name}</h3>
                  <p className="mt-1 max-w-[40ch] text-lede text-ink-2">{s.line}</p>
                </div>
              </div>
              <div className="rounded-box border border-line bg-surface p-4">{s.picture()}</div>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

function Pill({ children }: { children: ReactNode }) {
  return <span className="inline-flex h-6 items-center rounded-ctl border border-line px-2 text-caption text-ink-2">{children}</span>;
}

function BriefPicture() {
  return (
    <div className="space-y-3">
      <p className="text-body text-ink">“Warn when a rotating machine vibrates differently from its normal behaviour.”</p>
      <div className="flex flex-wrap gap-2">
        <Pill>Pump, motor or bearing health</Pill>
        <Pill>Anomaly detection</Pill>
      </div>
    </div>
  );
}

function TargetsPicture() {
  return (
    <dl className="m-0 grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-caption">
      <dt className="text-ink-3">Chip maker</dt>
      <dd className="m-0 text-ink">Any</dd>
      <dt className="text-ink-3">Answer within</dt>
      <dd className="m-0 tabular-nums text-ink">1,000 ms</dd>
      <dt className="text-ink-3">Budget per chip</dt>
      <dd className="m-0 text-ink">No limit</dd>
    </dl>
  );
}

function spark(values: number[], base: number, w: number, gain: number) {
  const half = 11;
  return values
    .map((v, i) => {
      const y = Math.max(base - half, Math.min(base + half, base - v * gain));
      return `${i ? "L" : "M"}${((i * w) / values.length).toFixed(1)},${y.toFixed(1)}`;
    })
    .join("");
}

function DataPicture() {
  return (
    <div className="space-y-3">
      <svg viewBox="0 0 268 56" className="block h-14 w-full" role="presentation">
        <path d={spark(excerpt.x, 15, 268, 40)} fill="none" stroke="var(--series-1)" strokeWidth="1" />
        <path d={spark(excerpt.y, 41, 268, 40)} fill="none" stroke="var(--series-2)" strokeWidth="1" />
      </svg>
      <p className="flex items-center gap-2 text-caption text-ink-2">
        <CheckCircle size={14} weight="fill" className="flex-none text-ok" aria-hidden />
        No problems found in the data checks.
      </p>
    </div>
  );
}

function TrainingPicture() {
  const methods = ["Simple limits", "Decision rules", "Random forest", "Boosted trees"];
  return (
    <ol className="m-0 list-none space-y-2 p-0 text-caption">
      {methods.map((m, i) => (
        <li key={m} className="flex items-center gap-3">
          <span className="w-4 tabular-nums text-ink-3">{i + 1}</span>
          <span className="text-ink">{m}</span>
        </li>
      ))}
    </ol>
  );
}

function BenchmarkPicture() {
  const rows: [string, string][] = [
    ["Flash used", "from the linker"],
    ["RAM used", "from the linker"],
    ["Time per answer", "emulator or estimate"],
    ["Matches the tested model", "emulator run"],
  ];
  return (
    <dl className="m-0 grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-caption">
      {rows.map(([label, source]) => (
        <Fragment key={label}>
          <dt className="text-ink">{label}</dt>
          <dd className="m-0 whitespace-nowrap text-ink-3">{source}</dd>
        </Fragment>
      ))}
    </dl>
  );
}

function DeploymentPicture() {
  const files = ["C library", "C++ wrapper", "Example sensor loop", "Report", "Signature"];
  return (
    <ul className="m-0 flex list-none flex-wrap gap-2 p-0">
      {files.map((f) => (
        <li key={f}>
          <Pill>{f}</Pill>
        </li>
      ))}
    </ul>
  );
}

function ProofRun({ proof }: { proof: Proof }) {
  const when = new Date(proof.run_date).toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" });
  const cell = (n: ProofNumber | null, render: (v: number) => string) =>
    n ? (
      <span className="whitespace-nowrap">
        {render(n.value)}
        <Prov tag={n.tag} />
      </span>
    ) : (
      <span className="text-ink-3">–</span>
    );
  return (
    <section aria-labelledby="proof-title" className="border-t border-line">
      <div className={cx(WRAP, "py-24")}>
        <h2 id="proof-title" className="text-section font-semibold">
          A real benchmark run
        </h2>
        <p className="mt-3 text-lede text-ink-2">
          {proof.dataset}, run on {when}.
        </p>
        <div className="panel mt-8 overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr>
                <th className="w-12">Rank</th>
                <th>Chip</th>
                <th className="num">Time per answer</th>
                <th className="num">Flash</th>
                <th className="num">RAM</th>
                <th className="num">Matches the tested model</th>
              </tr>
            </thead>
            <tbody>
              {proof.chips.map((c) => (
                <tr key={c.chip_id}>
                  <td className="tabular-nums">{c.rank}</td>
                  <td>
                    <span className="flex flex-wrap items-center gap-x-3">
                      <VendorLogo id={c.vendor} name={c.vendor_name} size={16} className="text-ink-2" />
                      <span className="font-medium">{c.family}</span>
                    </span>
                  </td>
                  <td className="num">{cell(c.latency_ms, (v) => `${num(v, 3)} ms`)}</td>
                  <td className="num">{cell(c.flash_bytes, bytes)}</td>
                  <td className="num">{cell(c.ram_bytes, bytes)}</td>
                  <td className="num">{c.parity.windows ? `${c.parity.matches ?? 0} of ${c.parity.windows}` : "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}

const QUESTIONS: [string, string][] = [
  ["Do I need to know machine learning?", "No. You describe the device and add recordings. Each step tells you what to do next."],
  [
    "Does my data leave my computer?",
    "Training and builds stay on your computer. If you turn on an assistant, it receives your objective, label names and column statistics, including the first three values of each column. Asking Claude Code about a finished package lets it read that package, test windows included.",
  ],
  ["Do I need an AI assistant?", "No. Without one, anything unclear becomes a short question for you."],
  [
    "What do I get at the end?",
    "A C library for your chip with an optional C++ wrapper, a plain report, and proof that it was checked on your chip’s emulator.",
  ],
];

function Questions() {
  return (
    <section id="questions" aria-labelledby="questions-title" className="scroll-mt-16 border-t border-line">
      <div className={cx(WRAP, "grid gap-12 py-24 lg:grid-cols-[minmax(0,4fr)_minmax(0,8fr)]")}>
        <h2 id="questions-title" className="text-section font-semibold">
          Questions
        </h2>
        <dl className="m-0">
          {QUESTIONS.map(([q, a]) => (
            <div key={q} className="border-t border-line py-6 first:border-t-0 first:pt-0">
              <dt className="text-h3 font-semibold">{q}</dt>
              <dd className="m-0 mt-2 max-w-[64ch] text-lede text-ink-2">{a}</dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}

function Close() {
  return (
    <section aria-labelledby="close-title" className="border-t border-line">
      <div className={cx(WRAP, "flex flex-wrap items-center justify-between gap-6 py-20")}>
        <h2 id="close-title" className="text-h1 font-semibold">
          Start with one sentence about your device.
        </h2>
        <TryNow />
      </div>
    </section>
  );
}

function Footer() {
  return (
    <footer className="border-t border-line">
      <div className={cx(WRAP, "flex flex-wrap items-center gap-x-6 gap-y-2 py-8 text-body text-ink-2")}>
        <span className="flex items-center gap-2">
          <Mark />
          <Wordmark />
        </span>
        <Link href="/home" className="ml-auto hover:text-ink">
          Open app
        </Link>
        <Link href="/settings" className="hover:text-ink">
          Settings
        </Link>
      </div>
    </footer>
  );
}
