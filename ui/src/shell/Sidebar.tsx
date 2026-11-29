import * as Dialog from "@radix-ui/react-dialog";
import {
  CaretUpDown,
  Check,
  ClockCounterClockwise,
  Cpu,
  Flask,
  FlowArrow,
  GearSix,
  Gauge,
  ListChecks,
  Moon,
  NotePencil,
  Package,
  SidebarSimple,
  SquaresFour,
  Sun,
  Waveform,
  type Icon as PhosphorIcon,
} from "@phosphor-icons/react";
import { useState } from "react";
import { Link } from "wouter";
import { Hint, cx } from "../components/ui";
import { NAV, navTitle, STEPS, useDoctor, usePanel, useSettings, useWorkspace, viewPath, type ViewSlug } from "../data";
import { local, PROVIDER_LABEL } from "../format";
import { setTheme, useMediaQuery, type Theme } from "../theme";
import { Mark, STATUS_WORDS, useSwitcher, Wordmark } from "./TitleBar";
import { useStages } from "./stages";

export const VIEW_ICONS: Record<ViewSlug, PhosphorIcon> = {
  dashboard: Gauge,
  spec: NotePencil,
  targets: Cpu,
  dataset: Waveform,
  design: FlowArrow,
  training: Flask,
  benchmark: SquaresFour,
  deploy: Package,
  runs: ClockCounterClockwise,
  decisions: ListChecks,
};

export interface ItemState {
  live?: boolean;
  waiting?: boolean;
  done?: boolean;
  locked?: boolean;
}

/** A small state mark at the end of a row: running, waiting for review, done or locked. */
export function StateMark({ live, waiting, done, locked }: ItemState) {
  if (live) return <span className="spinner !h-3 !w-3 !border-[1.5px]" aria-label="Running" />;
  if (waiting) return <span className="h-2 w-2 rounded-full bg-warn" aria-label="Needs review" />;
  if (done) return <Check size={12} weight="bold" className="text-ok" aria-label="Done" />;
  if (locked) return null;
  return <span className="h-2 w-2 rounded-full border border-line-strong" aria-label="Not done yet" />;
}

/** State of every sidebar item, derived from the stages. Pipeline design is ready once a model is chosen. */
export function useNavState(): Record<ViewSlug, ItemState> {
  const ws = useWorkspace();
  const stages = useStages();
  const out = {} as Record<ViewSlug, ItemState>;
  for (const n of NAV) {
    const s = n.step ? stages.find((x) => x.key === n.step) : undefined;
    out[n.slug] = s
      ? { live: s.live, waiting: s.waiting, done: s.state === "done" || s.state === "skipped", locked: s.state === "locked" }
      : {};
  }
  out.design = { done: ws.data.candidates.some((c) => c.selected), locked: !ws.data.dataset };
  return out;
}

export function initials(name: string) {
  const words = name
    .replace(/[^\p{L}\p{N} ]/gu, " ")
    .split(/\s+/)
    .filter(Boolean);
  return ((words[0]?.[0] ?? "w") + (words[1]?.[0] ?? "")).toUpperCase();
}

function SidebarBody({ onNavigate, onCollapse }: { onNavigate?: () => void; onCollapse?: () => void }) {
  const ws = useWorkspace();
  const state = useNavState();
  const switcher = useSwitcher();
  const d = ws.data;

  const flow = NAV.filter((n) => n.group === "flow");
  const stepNo = (slug: ViewSlug) => STEPS.findIndex((x) => x.slug === slug) + 1;

  const item = (slug: ViewSlug, title: string) => {
    const st = state[slug];
    const n = stepNo(slug);
    const child = !!NAV.find((x) => x.slug === slug)?.parent;
    const current = ws.view === slug;
    const end =
      slug === "dashboard" ? null : slug === "runs" ? (
        d.active_job ? (
          <StateMark live />
        ) : d.jobs.length ? (
          <span className={cx("text-caption tabular-nums", d.jobs[0].status === "failed" ? "text-block" : "text-ink-3")}>
            {d.jobs.length}
          </span>
        ) : null
      ) : slug === "decisions" ? (
        d.pending_decisions.length ? (
          <span className="text-caption font-medium tabular-nums text-ink-2">{d.pending_decisions.length}</span>
        ) : null
      ) : n ? (
        st.live ? (
          <StateMark live />
        ) : st.waiting ? (
          <StateMark waiting />
        ) : null
      ) : (
        <StateMark {...st} />
      );
    const cls = cx(
      "relative flex h-9 items-center gap-3 rounded-box pl-3 pr-3 text-body",
      child && "ml-[34px] h-8 pl-3",
      !n && !child && "pl-[46px]",
      current ? "bg-signal-wash font-medium text-signal-text" : st.locked ? "text-ink-3" : "text-ink-2 hover:bg-surface-2 hover:text-ink",
    );
    const lead = n ? (
      <span
        className={cx(
          "relative z-[1] grid h-[22px] w-[22px] flex-none place-items-center rounded-full border bg-pane text-caption font-medium tabular-nums",
          st.done
            ? "border-ok text-ok"
            : current
              ? "border-signal text-signal-text"
              : st.locked
                ? "border-line text-ink-3"
                : "border-line-strong text-ink-2",
        )}
        aria-label={st.done ? "Done" : undefined}
      >
        {st.done ? <Check size={12} weight="bold" /> : n}
      </span>
    ) : null;
    const body = (
      <>
        {lead}
        <span className="min-w-0 grow truncate">{title}</span>
        <span className="grid min-w-3 flex-none place-items-center">{end}</span>
      </>
    );
    const parent = NAV.find((x) => x.slug === slug)?.parent;
    const continues = n ? flow.slice(flow.findIndex((x) => x.slug === slug) + 1).some((x) => stepNo(x.slug)) : !!parent;
    const lineDone = parent ? state[parent].done : st.done;
    return (
      <li key={slug} className="relative">
        {continues ? (
          <span
            className={cx(
              "absolute left-[22px] z-0 w-px",
              n ? "top-[27px] h-[calc(100%-18px)]" : "-top-px h-[calc(100%+9px)]",
              lineDone ? "bg-ok" : "bg-line",
            )}
            aria-hidden
          />
        ) : null}
        {st.locked ? (
          <span
            className={cls}
            aria-disabled
            title={n > 1 ? `Available after ${navTitle(STEPS[n - 2].slug)}` : "Finish the earlier steps first"}
          >
            {body}
          </span>
        ) : (
          <Link
            href={viewPath(ws.pid, slug)}
            aria-current={current ? "page" : undefined}
            aria-label={n ? `${title}, step ${n} of ${STEPS.length}${st.done ? ", done" : st.waiting ? ", needs review" : ""}` : undefined}
            className={cls}
            onClick={onNavigate}
          >
            {body}
          </Link>
        )}
      </li>
    );
  };

  return (
    <>
      <div className="flex h-14 flex-none items-center gap-2 px-4">
        <Link href="/home" onClick={onNavigate} className="flex items-center gap-2 rounded-ctl" aria-label="TarangML home">
          <Mark />
          <Wordmark />
        </Link>
        {onCollapse ? (
          <Hint label="Hide the sidebar  ⌘B">
            <button type="button" className="icon-btn ml-auto !h-7 !w-7" aria-label="Hide the sidebar" onClick={onCollapse}>
              <SidebarSimple size={16} />
            </button>
          </Hint>
        ) : null}
      </div>

      <div className="flex-none px-3 pb-3">
        <button
          type="button"
          onClick={switcher.open}
          className="flex w-full items-center gap-2 rounded-box border border-line bg-surface-2 px-3 py-2 text-left hover:border-line-strong"
          aria-label={`Workspace: ${d.project.name}. Switch workspace`}
        >
          <span className="grid h-8 w-8 flex-none place-items-center rounded-ctl bg-band font-mono text-caption font-semibold text-band-ink">
            {initials(d.project.name)}
          </span>
          <span className="min-w-0 grow">
            <span className="block truncate text-body font-medium leading-tight">{d.project.name}</span>
            <span className="block text-caption leading-tight text-ink-3">{STATUS_WORDS[d.project.status] ?? d.project.status}</span>
          </span>
          <CaretUpDown size={14} className="flex-none text-ink-3" />
        </button>
      </div>

      <div className="min-h-0 grow overflow-y-auto px-3 pb-3">
        <ul className="space-y-1 pl-2">{flow.map((n) => item(n.slug, n.title))}</ul>
        <div className="mx-2 my-3 border-t border-line" />
        <div className="mb-1 px-3 text-caption font-medium text-ink-3">History</div>
        <ul className="space-y-1 pl-2">{NAV.filter((n) => n.group === "history").map((n) => item(n.slug, n.title))}</ul>
      </div>

      <EngineFooter />
      {switcher.node}
    </>
  );
}

/** What this computer can do: the assistant mode and how many chips have a working toolchain. */
function EngineFooter() {
  const settings = useSettings();
  const doctor = useDoctor();
  const [theme, setThemeState] = useState<Theme>(() => local.get<Theme>("tinyml.theme", "light"));
  const chips = doctor.data?.chips ?? [];
  const ready = chips.filter((c) => c.ready).length;
  const dark = theme === "dark" || (theme === "system" && window.matchMedia("(prefers-color-scheme: dark)").matches);
  return (
    <div className="flex flex-none items-center gap-2 border-t border-line px-4 py-3">
      <Link href="/settings" className="min-w-0 grow rounded-ctl text-caption leading-snug" title="Open settings">
        <span className="block truncate text-ink-2">
          Assistant ·{" "}
          <span className="text-ink">
            {PROVIDER_LABEL[settings.data?.assistant.provider ?? "off"] ?? settings.data?.assistant.provider}
          </span>
        </span>
        <span className="block truncate text-ink-3">
          {doctor.isPending ? "Checking toolchains…" : `${ready} of ${chips.length} chips build here`}
        </span>
      </Link>
      <Hint label={dark ? "Light theme" : "Dark theme"}>
        <button
          type="button"
          className="icon-btn !h-7 !w-7"
          aria-label={dark ? "Switch to the light theme" : "Switch to the dark theme"}
          onClick={() => {
            const next: Theme = dark ? "light" : "dark";
            setTheme(next);
            setThemeState(next);
          }}
        >
          {dark ? <Sun size={15} /> : <Moon size={15} />}
        </button>
      </Hint>
      <Hint label="Settings">
        <Link href="/settings" className="icon-btn !h-7 !w-7" aria-label="Settings">
          <GearSix size={15} />
        </Link>
      </Hint>
    </div>
  );
}

/** The project sidebar: a full-height column on wide screens, a drawer from the left below 1024 px. */
export function Sidebar() {
  const panel = usePanel();
  const wide = useMediaQuery("(min-width: 1024px)");
  if (wide) {
    if (!panel.railOpen) return null;
    return (
      <nav aria-label="Workspace" className="flex w-[248px] flex-none flex-col border-r border-line bg-pane">
        <SidebarBody onCollapse={() => panel.setRailOpen(false)} />
      </nav>
    );
  }
  return (
    <Dialog.Root open={panel.navDrawer} onOpenChange={panel.setNavDrawer}>
      <Dialog.Portal>
        <Dialog.Overlay className="anim-overlay fixed inset-0 z-40 bg-[var(--overlay)]" />
        <Dialog.Content
          aria-describedby={undefined}
          className="anim-drawer-left fixed inset-y-0 left-0 z-50 flex w-[min(300px,86vw)] flex-col border-r border-line bg-pane shadow-float"
        >
          <Dialog.Title className="sr-only">Sidebar</Dialog.Title>
          <nav aria-label="Workspace" className="flex min-h-0 grow flex-col">
            <SidebarBody onNavigate={() => panel.setNavDrawer(false)} />
          </nav>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
