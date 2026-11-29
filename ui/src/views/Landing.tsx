import {
  ArrowRight,
  ChartBar,
  CheckCircle,
  Cpu,
  FileCode,
  Gauge,
  Lock,
  NotePencil,
  Package,
  Plus,
  Question,
  ShieldCheck,
  Stairs,
  Waveform,
  type Icon as PhosphorIcon,
} from "@phosphor-icons/react";
import { AnimatePresence, motion, useReducedMotion, useScroll, useMotionValueEvent } from "motion/react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link } from "wouter";
import { SignalCard } from "../components/SignalCard";
import { cx } from "../components/ui";
import { useCatalog, useProjects } from "../data";
import { DURATION, EASE_OUT, SPRING } from "../motion";
import { Mark, Wordmark } from "../shell/TitleBar";

/**
 * The product page at `#/`: what TarangML is, how a workspace works, and one way in ("Try now" opens New
 * workspace). Every count on this page comes from the API; illustrations carry labels, never invented numbers.
 */
export function Landing() {
  const scroller = useRef<HTMLDivElement>(null);
  return (
    <div ref={scroller} className="min-h-0 grow overflow-y-auto bg-surface" id="main">
      <Nav scroller={scroller} />
      <Hero />
      <Makers />
      <Problem />
      <Tour />
      <Features />
      <Faq />
      <FinalCta />
      <Footer />
    </div>
  );
}

const WRAP = "mx-auto w-full max-w-[1160px] px-4 sm:px-6";

function Reveal({ children, className, delay = 0 }: { children: ReactNode; className?: string; delay?: number }) {
  const calm = useReducedMotion();
  return (
    <motion.div
      initial={calm ? false : { opacity: 0, y: 16 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-64px" }}
      transition={{ duration: 0.45, ease: EASE_OUT, delay }}
      className={className}
    >
      {children}
    </motion.div>
  );
}

function SectionHead({ eyebrow, title, text }: { eyebrow: string; title: string; text?: string }) {
  return (
    <Reveal className="max-w-[640px]">
      <p className="text-[13px] font-medium text-signal-text">{eyebrow}</p>
      <h2 className="mt-2 text-[32px] font-semibold leading-10 tracking-[-0.02em]">{title}</h2>
      {text ? <p className="mt-3 text-[16px] leading-6 text-ink-2">{text}</p> : null}
    </Reveal>
  );
}

function TryNow({ size = "lg", label = "Try now" }: { size?: "md" | "lg"; label?: string }) {
  return (
    <Link href="/new" className={cx("btn btn-primary", size === "lg" && "btn-lg")}>
      {label}
      <ArrowRight size={16} weight="bold" className="nudge" />
    </Link>
  );
}

/* ---------------------------------------------------------------------------------------------------- nav */

function Nav({ scroller }: { scroller: React.RefObject<HTMLDivElement | null> }) {
  const projects = useProjects();
  const { scrollY } = useScroll({ container: scroller });
  const [scrolled, setScrolled] = useState(false);
  useMotionValueEvent(scrollY, "change", (y) => setScrolled(y > 8));
  const go = (id: string) => (e: React.MouseEvent) => {
    e.preventDefault();
    document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  return (
    <header
      className={cx(
        "sticky top-0 z-30 border-b bg-surface/90 backdrop-blur transition-colors duration-150",
        scrolled ? "border-line" : "border-transparent",
      )}
    >
      <div className={cx(WRAP, "flex h-16 items-center gap-8")}>
        <Link href="/" className="flex items-center gap-2" aria-label="TarangML">
          <Mark />
          <Wordmark className="text-[16px]" />
        </Link>
        <nav aria-label="Sections" className="hidden items-center gap-6 text-[14px] text-ink-2 md:flex">
          <a href="#how" onClick={go("how")} className="hover:text-ink">
            How it works
          </a>
          <a href="#features" onClick={go("features")} className="hover:text-ink">
            Features
          </a>
          <a href="#faq" onClick={go("faq")} className="hover:text-ink">
            FAQ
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

/* ---------------------------------------------------------------------------------------------------- hero */

function Hero() {
  const calm = useReducedMotion();
  const rise = (i: number) => ({
    initial: calm ? false : { opacity: 0, y: 12 },
    animate: { opacity: 1, y: 0 },
    transition: { duration: 0.5, ease: EASE_OUT, delay: 0.06 * i },
  });
  return (
    <section className="relative overflow-hidden border-b border-line">
      <div className="hero-grid pointer-events-none absolute inset-0" aria-hidden />
      <div className={cx(WRAP, "relative pb-16 pt-16 text-center sm:pt-24")}>
        <motion.div
          {...rise(0)}
          className="inline-flex items-center gap-2 rounded-full border border-line bg-surface px-3 py-1 text-[12px] text-ink-2"
        >
          <span className="rounded-full bg-signal-wash px-2 font-medium text-signal-text">Open source</span>
          Apache-2.0 · runs on your computer
        </motion.div>
        <motion.h1
          {...rise(1)}
          className="mx-auto mt-6 max-w-[880px] text-[40px] font-semibold leading-[48px] tracking-[-0.03em] text-ink sm:text-[56px] sm:leading-[64px]"
        >
          Turn sensor recordings into firmware you can trust
        </motion.h1>
        <motion.p {...rise(2)} className="mx-auto mt-6 max-w-[620px] text-[18px] leading-7 text-ink-2">
          Describe what your device should detect, add a CSV, and get a C library for your microcontroller. Every answer it gives is checked
          against Python on the chip&apos;s emulator before you download it.
        </motion.p>
        <motion.div {...rise(3)} className="mt-8 flex flex-wrap items-center justify-center gap-3">
          <TryNow />
          <a
            href="#how"
            onClick={(e) => {
              e.preventDefault();
              document.getElementById("how")?.scrollIntoView({ behavior: "smooth" });
            }}
            className="btn btn-lg"
          >
            See how it works
          </a>
        </motion.div>
        <motion.p {...rise(4)} className="mt-4 text-[13px] text-ink-3">
          No ML background needed. Works without any AI assistant.
        </motion.p>

        <motion.div
          initial={calm ? false : { opacity: 0, y: 24 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6, ease: EASE_OUT, delay: 0.3 }}
          className="mx-auto mt-14 max-w-[1000px]"
        >
          <ProductShot />
        </motion.div>
      </div>
    </section>
  );
}

/** A window onto the app: the six steps on the left, the signal on the right. Built from the real components. */
function ProductShot() {
  const steps = ["Brief", "Targets", "Data", "Training", "Benchmark", "Deployment"];
  return (
    <div className="overflow-hidden rounded-[12px] border border-line bg-surface text-left shadow-float">
      <div className="flex h-10 items-center gap-2 border-b border-line bg-surface-2 px-4">
        <span className="h-3 w-3 rounded-full bg-surface-3" />
        <span className="h-3 w-3 rounded-full bg-surface-3" />
        <span className="h-3 w-3 rounded-full bg-surface-3" />
        <span className="mx-auto rounded-[6px] border border-line bg-surface px-3 font-mono text-[11px] leading-6 text-ink-3">
          127.0.0.1:8765
        </span>
      </div>
      <div className="grid md:grid-cols-[200px_minmax(0,1fr)]">
        <ol className="m-0 hidden list-none border-r border-line p-3 md:block">
          {steps.map((s, i) => (
            <li
              key={s}
              className={cx(
                "flex h-9 items-center gap-2 rounded-[6px] px-2 text-[13px]",
                i === 2 ? "bg-signal-wash font-medium text-signal-text" : "text-ink-2",
              )}
            >
              {i < 2 ? (
                <CheckCircle size={16} weight="fill" className="text-ok" aria-hidden />
              ) : (
                <span
                  className={cx(
                    "grid h-4 w-4 place-items-center rounded-full border text-[10px] leading-none tabular-nums",
                    i === 2 ? "border-signal" : "border-line-strong",
                  )}
                >
                  {i + 1}
                </span>
              )}
              {s}
            </li>
          ))}
        </ol>
        <div className="p-4">
          <SignalCard />
        </div>
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------------------------------------------- makers */

function Makers() {
  const catalog = useCatalog();
  const vendors = catalog.data?.vendors ?? [];
  if (!vendors.length) return <div className="h-24 border-b border-line" aria-hidden />;
  return (
    <section className="border-b border-line bg-paper">
      <div className={cx(WRAP, "py-8")}>
        <p className="text-center text-[13px] text-ink-3">
          Builds and ranks <span className="font-medium tabular-nums text-ink-2">{catalog.data!.chips.length}</span> microcontrollers from{" "}
          <span className="font-medium tabular-nums text-ink-2">{vendors.length}</span> makers
        </p>
        <ul className="m-0 mt-4 flex list-none flex-wrap items-center justify-center gap-x-8 gap-y-2 p-0">
          {vendors.map((v) => (
            <li key={v.id} className="text-[15px] font-semibold tracking-[-0.01em] text-ink-3">
              {v.name}
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

/* ---------------------------------------------------------------------------------------------------- problem */

const PAINS: { before: string; after: string }[] = [
  {
    before: "Hire an ML engineer to pick features, windows and models.",
    after: "Write one sentence. Rules are tried first, then small models, until one meets your targets.",
  },
  {
    before: "Port a Python model by hand and hope the C version behaves the same.",
    after: "The C library is checked window by window against Python on the chip's emulator.",
  },
  {
    before: "Guess which microcontroller has enough memory and speed.",
    after: "Every chip that fits your limits is built, measured and ranked for you.",
  },
];

function Problem() {
  return (
    <section className="border-b border-line">
      <div className={cx(WRAP, "py-24")}>
        <SectionHead
          eyebrow="Why TarangML"
          title="On-device ML without the ML team"
          text="Sensor products need small models that run on small chips. Getting there usually takes specialists and weeks of porting. TarangML does the parts that can be checked by code."
        />
        <div className="mt-12 grid gap-4 md:grid-cols-3">
          {PAINS.map((p, i) => (
            <Reveal key={p.before} delay={i * 0.06} className="rounded-[12px] border border-line bg-surface p-6">
              <p className="text-[13px] text-ink-3 line-through decoration-line-strong">{p.before}</p>
              <div className="my-4 h-px bg-line" />
              <p className="flex gap-2 text-[15px] leading-6 text-ink">
                <CheckCircle size={20} weight="fill" className="mt-0.5 flex-none text-signal" aria-hidden />
                {p.after}
              </p>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}

/* ---------------------------------------------------------------------------------------------------- tour */

const TOUR: { title: string; icon: PhosphorIcon; text: string; get: string; visual: () => ReactNode }[] = [
  {
    title: "Brief",
    icon: NotePencil,
    text: "Describe the device in plain words. TarangML reads the use case, radio, power source and priority from it, and asks one question if it is unsure.",
    get: "A specification you can edit",
    visual: () => (
      <div className="space-y-3">
        <Quote>Warn the farmer when the pump bearing starts to fail. Solar powered, alerts over cellular.</Quote>
        <Chips items={["Use case · pump health", "Task · anomaly", "Radio · cellular", "Power · battery"]} />
      </div>
    ),
  },
  {
    title: "Targets",
    icon: Cpu,
    text: "Choose a chip maker or let every chip compete. Limits for budget and response time narrow the field before anything is built.",
    get: "A shortlist of chips that fit",
    visual: () => <Chips items={["Espressif", "STMicroelectronics", "Nordic Semiconductor", "Raspberry Pi", "NXP", "Any maker"]} />,
  },
  {
    title: "Data",
    icon: Waveform,
    text: "Drop CSV recordings. Each column gets a role, labels are found, and problems such as gaps or too little normal data are flagged before training.",
    get: "A checked dataset",
    visual: () => (
      <div className="overflow-hidden rounded-[8px] border border-line">
        {[
          ["timestamp", "time"],
          ["accel_x", "sensor axis"],
          ["accel_y", "sensor axis"],
          ["state", "label"],
          ["trip_id", "recording"],
        ].map(([col, role]) => (
          <div key={col} className="flex h-9 items-center justify-between border-b border-line px-3 text-[13px] last:border-b-0">
            <span className="font-mono text-[12px]">{col}</span>
            <span className="rounded-[4px] bg-surface-2 px-2 text-[12px] text-ink-2">{role}</span>
          </div>
        ))}
      </div>
    ),
  },
  {
    title: "Training",
    icon: Gauge,
    text: "A ladder of methods, simplest first: thresholds and rules, then small trees, then tiny networks. It stops at the first one that meets your targets.",
    get: "The smallest model that passes",
    visual: () => (
      <ol className="m-0 list-none space-y-2 p-0">
        {[
          ["Rules and thresholds", "tried"],
          ["Small decision tree", "meets targets"],
          ["Tiny neural network", "not needed"],
        ].map(([name, state], i) => (
          <li key={name} className="flex h-10 items-center gap-3 rounded-[8px] border border-line px-3 text-[13px]">
            <Stairs size={16} className="text-ink-3" aria-hidden />
            <span className="grow">{name}</span>
            <span className={cx("rounded-[4px] px-2 text-[12px]", i === 1 ? "bg-ok-wash text-ok" : "bg-surface-2 text-ink-3")}>
              {state}
            </span>
          </li>
        ))}
      </ol>
    ),
  },
  {
    title: "Benchmark",
    icon: ChartBar,
    text: "Each passing chip gets a real build. Flash, RAM and time per answer are measured on its emulator, then chips are ranked by your priority.",
    get: "A ranking you can defend",
    visual: () => (
      <div className="space-y-2">
        {["nRF52", "ESP32-S3", "STM32L4"].map((chip, i) => (
          <div key={chip} className="flex h-10 items-center gap-3 rounded-[8px] border border-line px-3 text-[13px]">
            <span className="w-5 text-ink-3 tabular-nums">{i + 1}</span>
            <span className="grow font-medium">{chip}</span>
            <span className="rounded-[4px] bg-surface-2 px-2 text-[12px] text-ink-2">measured on emulator</span>
          </div>
        ))}
      </div>
    ),
  },
  {
    title: "Deployment",
    icon: Package,
    text: "Download a signed package with the C library, its header, the parity vectors and a plain report. It only ships if the parity test passes on the emulator.",
    get: "A C library with proof attached",
    visual: () => (
      <pre className="m-0 rounded-[8px] border border-line bg-surface-2 p-4 font-mono text-[12px] leading-5 text-ink-2">
        {`tinyml/
├── include/tinyml_model.h
├── src/tinyml_model.c
├── test/golden_vectors.h   parity vectors
├── report.md               what was measured, and how
└── manifest.json + .sig    signed contents`}
      </pre>
    ),
  },
];

function Quote({ children }: { children: ReactNode }) {
  return <p className="rounded-[8px] border border-line bg-surface-2 p-4 text-[14px] leading-6 text-ink">“{children}”</p>;
}

function Chips({ items }: { items: string[] }) {
  return (
    <div className="flex flex-wrap gap-2">
      {items.map((t) => (
        <span key={t} className="rounded-[6px] border border-line bg-surface px-3 py-1 text-[13px] text-ink-2">
          {t}
        </span>
      ))}
    </div>
  );
}

function Tour() {
  const calm = useReducedMotion();
  const [active, setActive] = useState(0);
  const [held, setHeld] = useState(false);
  // Moves to the next step every 6 s until the reader takes over; never under reduced motion.
  useEffect(() => {
    if (calm || held) return;
    const t = setTimeout(() => setActive((a) => (a + 1) % TOUR.length), 6000);
    return () => clearTimeout(t);
  }, [active, held, calm]);
  const step = TOUR[active];

  return (
    <section id="how" className="scroll-mt-16 border-b border-line bg-paper">
      <div className={cx(WRAP, "py-24")}>
        <SectionHead
          eyebrow="How it works"
          title="Six steps from a sentence to a C library"
          text="Each step ends with something you can check before you move on. You can stop, change your mind, and go back at any point."
        />
        <div
          className="mt-12 grid gap-6 lg:grid-cols-[320px_minmax(0,1fr)]"
          onMouseEnter={() => setHeld(true)}
          onFocus={() => setHeld(true)}
        >
          <div
            role="tablist"
            aria-label="Steps"
            aria-orientation="vertical"
            className="flex gap-2 overflow-x-auto lg:flex-col lg:overflow-visible"
          >
            {TOUR.map((t, i) => {
              const Icon = t.icon;
              const on = i === active;
              return (
                <button
                  key={t.title}
                  type="button"
                  role="tab"
                  aria-selected={on}
                  aria-controls="tour-panel"
                  onClick={() => {
                    setHeld(true);
                    setActive(i);
                  }}
                  className={cx(
                    "relative flex flex-none items-center gap-3 rounded-[8px] px-4 py-3 text-left",
                    on ? "text-ink" : "text-ink-2 hover:bg-surface",
                  )}
                >
                  {on ? (
                    <motion.span
                      layoutId="tour-active"
                      transition={SPRING}
                      className="absolute inset-0 rounded-[8px] border border-line bg-surface"
                      aria-hidden
                    />
                  ) : null}
                  <span className="relative grid h-8 w-8 flex-none place-items-center rounded-[6px] border border-line bg-surface-2">
                    <Icon size={16} aria-hidden />
                  </span>
                  <span className="relative">
                    <span className="block text-[12px] tabular-nums text-ink-3">Step {i + 1}</span>
                    <span className="block font-medium">{t.title}</span>
                  </span>
                  {on && !held && !calm ? (
                    <motion.span
                      key={active}
                      className="absolute bottom-0 left-4 right-4 h-[2px] origin-left rounded-full bg-signal"
                      initial={{ scaleX: 0 }}
                      animate={{ scaleX: 1 }}
                      transition={{ duration: 6, ease: "linear" }}
                      aria-hidden
                    />
                  ) : null}
                </button>
              );
            })}
          </div>
          <div id="tour-panel" role="tabpanel" className="min-h-[360px] rounded-[12px] border border-line bg-surface p-6 sm:p-8">
            <AnimatePresence mode="wait" initial={false}>
              <motion.div
                key={active}
                initial={calm ? false : { opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -8, transition: { duration: DURATION.fast } }}
                transition={{ duration: DURATION.slow, ease: EASE_OUT }}
                className="grid gap-8 md:grid-cols-2"
              >
                <div>
                  <h3 className="text-[20px] font-semibold leading-7">{step.title}</h3>
                  <p className="mt-3 text-[15px] leading-6 text-ink-2">{step.text}</p>
                  <p className="mt-6 inline-flex items-center gap-2 rounded-[6px] bg-signal-wash px-3 py-1 text-[13px] font-medium text-signal-text">
                    <ArrowRight size={14} weight="bold" aria-hidden />
                    You get: {step.get}
                  </p>
                </div>
                <div>
                  <p className="mb-2 text-[12px] text-ink-3">Example</p>
                  {step.visual()}
                </div>
              </motion.div>
            </AnimatePresence>
          </div>
        </div>
      </div>
    </section>
  );
}

/* ---------------------------------------------------------------------------------------------------- features */

const FEATURES: { icon: PhosphorIcon; title: string; text: string; wide?: boolean }[] = [
  {
    icon: ShieldCheck,
    title: "Proof, not promises",
    text: "Golden vectors run through the C library on the emulator and must match Python. A package that fails never ships, and the report says what was tested.",
    wide: true,
  },
  {
    icon: FileCode,
    title: "Numbers from code",
    text: "Every figure you see comes from a compiler, a linker, an emulator run or the catalog, and says which.",
  },
  {
    icon: Stairs,
    title: "Simplest first",
    text: "Rules and thresholds are tried before machine learning, so you only pay for a model when you need one.",
  },
  {
    icon: Lock,
    title: "Your data stays here",
    text: "Training and builds run on your computer. An assistant, if you turn one on, sees column summaries, never your recordings.",
    wide: true,
  },
  {
    icon: Cpu,
    title: "The right chip, ranked",
    text: "Chips that fit your budget and response time are built and compared on flash, RAM and speed, ordered by what you care about.",
  },
  {
    icon: Question,
    title: "AI that asks, not guesses",
    text: "When the rules are unsure, an assistant writes one plain question for you. With the assistant off, everything still works.",
  },
  {
    icon: Package,
    title: "Signed packages",
    text: "Each download carries a signed manifest, so you can tell later exactly which build went onto a device.",
  },
];

function Features() {
  return (
    <section id="features" className="scroll-mt-16 border-b border-line">
      <div className={cx(WRAP, "py-24")}>
        <SectionHead eyebrow="Features" title="Built for engineers who ship hardware" />
        <div className="mt-12 grid gap-4 md:grid-cols-3">
          {FEATURES.map((f, i) => {
            const Icon = f.icon;
            return (
              <Reveal
                key={f.title}
                delay={i * 0.05}
                className={cx(
                  "group rounded-[12px] border border-line bg-surface p-6 transition-colors hover:bg-surface-2",
                  f.wide && "md:col-span-2",
                )}
              >
                <span className="grid h-10 w-10 place-items-center rounded-[8px] border border-line bg-surface-2 text-ink-2 group-hover:bg-surface">
                  <Icon size={20} aria-hidden />
                </span>
                <h3 className="mt-4 text-[16px] font-semibold">{f.title}</h3>
                <p className="mt-2 max-w-[60ch] text-[14px] leading-6 text-ink-2">{f.text}</p>
              </Reveal>
            );
          })}
        </div>
      </div>
    </section>
  );
}

/* ---------------------------------------------------------------------------------------------------- faq */

function Faq() {
  const catalog = useCatalog();
  const chips = catalog.data
    ? `${catalog.data.chips.length} chips from ${catalog.data.vendors.length} makers`
    : "chips from several makers";
  const items: [string, string][] = [
    [
      "Do I need to know machine learning?",
      "No. You describe the device and add recordings. Machine-learning terms stay out of the first three steps, and each step tells you what comes next.",
    ],
    [
      "Does my data leave my computer?",
      "Training, builds and emulator runs happen locally. If you turn on an assistant, it receives column summaries and your objective sentence, never raw sensor rows.",
    ],
    [
      "Do I need an AI assistant or an API key?",
      "No. With the assistant off, every point the rules are unsure about becomes a question for you. Adding a Claude or Gemini key only means fewer questions.",
    ],
    [
      "Which chips are supported?",
      `The catalog has ${chips}. Which ones you can build and test depends on the compilers and emulators installed; run tinyml doctor to see what is missing.`,
    ],
    [
      "What exactly do I download?",
      "A signed zip with the C library and its header, the golden vectors used for the parity test, and a report of what was measured and how.",
    ],
  ];
  const [open, setOpen] = useState<number | null>(0);
  return (
    <section id="faq" className="scroll-mt-16 border-b border-line bg-paper">
      <div className={cx(WRAP, "grid gap-12 py-24 lg:grid-cols-[1fr_1.4fr]")}>
        <SectionHead eyebrow="FAQ" title="Questions engineers ask first" />
        <div className="divide-y divide-line rounded-[12px] border border-line bg-surface">
          {items.map(([q, a], i) => {
            const on = open === i;
            return (
              <div key={q}>
                <button
                  type="button"
                  aria-expanded={on}
                  onClick={() => setOpen(on ? null : i)}
                  className="flex w-full items-center gap-4 px-6 py-4 text-left font-medium hover:bg-surface-2"
                >
                  <span className="grow">{q}</span>
                  <Plus size={16} className={cx("flex-none text-ink-3 transition-transform duration-150", on && "rotate-45")} aria-hidden />
                </button>
                <AnimatePresence initial={false}>
                  {on ? (
                    <motion.div
                      initial={{ height: 0, opacity: 0 }}
                      animate={{ height: "auto", opacity: 1 }}
                      exit={{ height: 0, opacity: 0 }}
                      transition={{ duration: DURATION.base, ease: EASE_OUT }}
                      className="overflow-hidden"
                    >
                      <p className="max-w-[64ch] px-6 pb-4 text-[14px] leading-6 text-ink-2">{a}</p>
                    </motion.div>
                  ) : null}
                </AnimatePresence>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}

/* ---------------------------------------------------------------------------------------------------- cta + footer */

function FinalCta() {
  return (
    <section className="border-b border-line">
      <div className={cx(WRAP, "py-24")}>
        <Reveal className="relative overflow-hidden rounded-[16px] border border-line bg-paper px-6 py-16 text-center">
          <div className="hero-grid pointer-events-none absolute inset-0" aria-hidden />
          <h2 className="relative mx-auto max-w-[640px] text-[32px] font-semibold leading-10 tracking-[-0.02em]">
            Your first recording to a verified C library, on this computer
          </h2>
          <p className="relative mx-auto mt-3 max-w-[520px] text-[16px] leading-6 text-ink-2">
            Start with one sentence about your device. You can add data and pick chips once the workspace exists.
          </p>
          <div className="relative mt-8 flex justify-center">
            <TryNow label="Create your first workspace" />
          </div>
        </Reveal>
      </div>
    </section>
  );
}

function Footer() {
  return (
    <footer className={cx(WRAP, "flex flex-wrap items-center gap-x-6 gap-y-2 py-8 text-[13px] text-ink-3")}>
      <span className="flex items-center gap-2 text-ink-2">
        <Mark />
        <Wordmark />
      </span>
      <span>Apache-2.0</span>
      <span>Runs locally with tinyml serve</span>
      <Link href="/home" className="ml-auto hover:text-ink">
        Open the app
      </Link>
      <Link href="/settings" className="hover:text-ink">
        Settings
      </Link>
    </footer>
  );
}
