import { ArrowRight, FolderSimplePlus, Plus } from "@phosphor-icons/react";
import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { Link, useLocation } from "wouter";
import { api, errorMessage } from "../api";
import { Callout, cx, Empty, PageHeader, Status, Time } from "../components/ui";
import { useCatalog, useDoctor, useProjects, useRecipes, useSettings, viewPath } from "../data";
import { local, PROVIDER_LABEL } from "../format";
import { Reveal } from "../motion";
import { STATUS_WORDS } from "../shell/TitleBar";
import type { AiStatus, Project } from "../types";

/** How far a workspace has come, read from its status. Six steps, the same order as the sidebar. */
const STEP_OF_STATUS: Record<string, number> = { described: 1, data_ready: 3, needs_choice: 4, trained: 4, ranked: 5, built: 6 };
const STEP_COUNT = 6;

/** The app's home at `#/home`: pick up where you left off, start something new, see what this computer can do. */
export function Home() {
  const projects = useProjects();
  const recent = useMemo(
    () => [...(projects.data ?? [])].sort((a, b) => b.updated_at.localeCompare(a.updated_at)).slice(0, 6),
    [projects.data],
  );
  const lastId = local.get<string | null>("tinyml.lastProject", null);
  const last = recent.find((p) => p.id === lastId) ?? recent[0];

  return (
    <div>
      <PageHeader
        title="Home"
        lede="Pick up where you left off, or start a workspace for a new device."
        actions={
          <>
            {last ? (
              <Link href={viewPath(last.id, "dashboard")} className="btn max-w-[280px]">
                <span className="truncate">Continue {last.name}</span>
                <ArrowRight size={14} weight="bold" className="nudge flex-none" />
              </Link>
            ) : null}
            <Link href="/new" className="btn btn-primary">
              <Plus size={16} weight="bold" /> New workspace
            </Link>
          </>
        }
      />
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <Reveal>
          <Recent projects={projects} recent={recent} />
        </Reveal>
        <Reveal order={1}>
          <ThisComputer />
        </Reveal>
      </div>
    </div>
  );
}

/* ----------------------------------------------------------------------------------------------- recent */

function Recent({ projects, recent }: { projects: ReturnType<typeof useProjects>; recent: Project[] }) {
  const recipes = useRecipes();
  const [, navigate] = useLocation();
  const recipeTitle = (id?: string) => recipes.data?.find((r) => r.id === id)?.title ?? "No use case yet";

  return (
    <section className="panel min-w-0 overflow-hidden" aria-labelledby="recent-title">
      <div className="flex h-12 items-center gap-3 border-b border-line px-4">
        <h2 id="recent-title" className="text-[14px] font-semibold">
          Recent workspaces
        </h2>
        {projects.data?.length ? <span className="text-[12px] tabular-nums text-ink-3">{projects.data.length} in total</span> : null}
        <Link
          href="/workspaces"
          className="ml-auto inline-flex items-center gap-1 text-[13px] font-medium text-signal-text hover:underline"
        >
          All workspaces <ArrowRight size={12} weight="bold" />
        </Link>
      </div>
      {projects.error ? (
        <div className="p-4">
          <Callout level="block" title="Workspaces could not be loaded">
            {errorMessage(projects.error)}. Check that <code>tinyml serve</code> is running.
          </Callout>
        </div>
      ) : projects.isPending ? (
        <ul className="m-0 list-none p-0" aria-busy="true" aria-label="Loading workspaces">
          {[0, 1, 2].map((i) => (
            <li key={i} className="flex h-16 items-center gap-4 border-b border-line px-4 last:border-b-0">
              <div className="h-4 w-1/2 animate-pulse rounded-[4px] bg-surface-3" />
              <div className="ml-auto h-2 w-24 animate-pulse rounded-full bg-surface-2" />
            </li>
          ))}
        </ul>
      ) : !recent.length ? (
        <Empty
          icon={FolderSimplePlus}
          title="No workspaces yet"
          action={
            <Link href="/new" className="btn btn-primary">
              <Plus size={16} weight="bold" /> New workspace
            </Link>
          }
        >
          A workspace holds one device: its objective, recordings, models and builds.
        </Empty>
      ) : (
        <ul className="m-0 list-none p-0">
          {recent.map((p) => {
            const step = STEP_OF_STATUS[p.status] ?? 1;
            return (
              <li key={p.id} className="border-b border-line last:border-b-0">
                <button
                  type="button"
                  onClick={() => navigate(viewPath(p.id, "dashboard"))}
                  className="group grid w-full grid-cols-[minmax(0,1fr)_auto] items-center gap-x-6 gap-y-1 px-4 py-3 text-left hover:bg-surface-2 sm:grid-cols-[minmax(0,1fr)_160px_96px]"
                >
                  <span className="min-w-0">
                    <span className="block truncate font-medium text-ink">{p.name}</span>
                    <span className="block truncate text-[13px] text-ink-3">
                      {recipeTitle(p.spec?.recipe)} · {p.description}
                    </span>
                  </span>
                  <span className="hidden sm:block">
                    <Progress step={step} failed={p.status === "failed"} />
                    <span className="mt-1 block text-[12px] text-ink-3">{STATUS_WORDS[p.status] ?? p.status}</span>
                  </span>
                  <span className="flex items-center justify-end gap-2 text-[12px] text-ink-3">
                    <Time iso={p.updated_at} />
                    <ArrowRight size={14} className="nudge text-ink-3 opacity-0 transition-opacity group-hover:opacity-100" aria-hidden />
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

/** Six segments, filled up to the step the workspace has reached. */
function Progress({ step, failed }: { step: number; failed?: boolean }) {
  return (
    <span className="flex gap-1" role="img" aria-label={`Step ${step} of 6`}>
      {Array.from({ length: STEP_COUNT }, (_, i) => (
        <span
          key={i}
          className={cx("h-1 grow rounded-full", i < step ? (failed && i === step - 1 ? "bg-block" : "bg-signal") : "bg-surface-3")}
        />
      ))}
    </span>
  );
}

/* ----------------------------------------------------------------------------------------------- machine */

function ThisComputer() {
  const doctor = useDoctor();
  const settings = useSettings();
  const catalog = useCatalog();
  const ai = useQuery({ queryKey: ["ai-status"], queryFn: () => api<AiStatus>("/ai/status"), staleTime: 15_000 });
  const chips = doctor.data?.chips ?? [];
  const ready = chips.filter((c) => c.ready).length;
  const provider = settings.data?.assistant.provider;
  const chooser = settings.data
    ? settings.data.assistant.jev_stand_in === "gemini"
      ? "Gemini (testing)"
      : settings.data.assistant.jev_enabled
        ? "Jev"
        : "Off"
    : null;

  return (
    <section className="panel min-w-0" aria-labelledby="machine-title">
      <div className="flex h-12 items-center border-b border-line px-4">
        <h2 id="machine-title" className="text-[14px] font-semibold">
          This computer
        </h2>
        <Link href="/settings" className="ml-auto text-[13px] font-medium text-signal-text hover:underline">
          Settings
        </Link>
      </div>
      <dl className="spec-list px-4 text-[13px]">
        <dt>Chips you can build</dt>
        <dd>
          {doctor.isPending ? (
            <Skeleton />
          ) : (
            <span className="flex items-center gap-2">
              <span className="tabular-nums">
                {ready} of {chips.length}
              </span>
              {ready === 0 ? <Status tone="warn">Toolchains missing</Status> : null}
            </span>
          )}
        </dd>
        <dt>Assistant</dt>
        <dd>
          {provider ? (
            <span className="flex items-center gap-2">
              {PROVIDER_LABEL[provider] ?? provider}
              {ai.data && provider !== "off" && !ai.data.llm.configured ? <Status tone="warn">Not ready</Status> : null}
            </span>
          ) : (
            <Skeleton />
          )}
        </dd>
        <dt>Chooser</dt>
        <dd>{chooser ?? <Skeleton />}</dd>
        <dt>Catalog</dt>
        <dd>{catalog.data ? <span className="font-mono text-[12px]">{catalog.data.info.version}</span> : <Skeleton />}</dd>
      </dl>
      {ready === 0 && !doctor.isPending ? (
        <p className="border-t border-line px-4 py-3 text-[13px] text-ink-2">
          Run <code className="rounded-[4px] bg-surface-2 px-1">tinyml doctor</code> to see which compilers and emulators to install.
        </p>
      ) : null}
    </section>
  );
}

function Skeleton() {
  return <span className="inline-block h-3 w-20 animate-pulse rounded-[4px] bg-surface-3 align-middle" aria-hidden />;
}
