import { FolderSimplePlus, MagnifyingGlass, Plus } from "@phosphor-icons/react";
import { motion, useReducedMotion } from "motion/react";
import { useMemo, useState } from "react";
import { Link } from "wouter";
import { errorMessage } from "../api";
import { Callout, Empty, PageHeader, Time } from "../components/ui";
import { useProjects, useRecipes, viewPath } from "../data";
import { DURATION, EASE_OUT, useDelayed } from "../motion";
import { STATUS_WORDS } from "../shell/TitleBar";

export function Launcher() {
  const projects = useProjects();
  const recipes = useRecipes();
  const calm = useReducedMotion();
  const [query, setQuery] = useState("");
  const showLoading = useDelayed(projects.isPending);

  const list = useMemo(() => {
    const q = query.trim().toLowerCase();
    const all = projects.data ?? [];
    return q ? all.filter((p) => p.description.toLowerCase().includes(q)) : all;
  }, [projects.data, query]);
  const recipeTitle = (id?: string) => recipes.data?.find((r) => r.id === id)?.title ?? "–";

  return (
    <div>
      <PageHeader
        title="Workspaces"

        actions={
          <Link href="/new" className="btn btn-primary">
            <Plus size={16} weight="bold" /> New workspace
          </Link>
        }
      />

      {projects.error ? (
        <Callout level="block" title="Workspaces could not be loaded">
          {errorMessage(projects.error)}. Check that <code>tinyml serve</code> is running.
        </Callout>
      ) : projects.isPending ? (
        showLoading ? (
          <div className="flex items-center gap-2 py-10 text-ink-2" role="status">
            <span className="spinner" /> Loading workspaces…
          </div>
        ) : null
      ) : !projects.data.length ? (
        <Empty
          icon={FolderSimplePlus}
          title="No workspaces yet"
          action={
            <Link href="/new" className="btn btn-primary">
              <Plus size={16} weight="bold" /> New workspace
            </Link>
          }
        >
          Start with an objective. Add recordings on the Data page.
        </Empty>
      ) : (
        <section className="panel overflow-hidden">
          <div className="flex items-center gap-3 border-b border-line px-4 py-2">
            <span className="text-[13px] font-semibold">Recent</span>
            <span className="text-[12px] text-ink-3">{projects.data.length} workspaces</span>
            <label className="relative ml-auto w-[min(260px,50%)]">
              <span className="sr-only">Search workspaces</span>
              <MagnifyingGlass size={14} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-ink-3" />
              <input
                className="field-input !min-h-8 !py-1 pl-7 text-[13px]"
                placeholder="Search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </label>
          </div>
          {list.length ? (
            <div className="overflow-x-auto">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Objective</th>
                    <th>Use case</th>
                    <th>Stage</th>
                    <th>Updated</th>
                  </tr>
                </thead>
                <tbody>
                  {list.map((p, i) => (
                    <motion.tr
                      key={p.id}
                      initial={calm ? false : { opacity: 0, y: 6 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ duration: DURATION.slow, ease: EASE_OUT, delay: Math.min(i, 12) * 0.03 }}
                      className="hover:bg-surface-2"
                    >
                      <td className="max-w-[460px]">
                        <Link href={viewPath(p.id, "dashboard")} className="line-clamp-1 font-medium hover:underline">
                          {p.description}
                        </Link>
                        <div className="font-mono text-[12px] tabular-nums text-ink-3">{p.id}</div>
                      </td>
                      <td className="whitespace-nowrap text-ink-2">{recipeTitle(p.spec?.recipe)}</td>
                      <td className="whitespace-nowrap text-ink-2">{STATUS_WORDS[p.status] ?? p.status}</td>
                      <td className="whitespace-nowrap text-ink-3">
                        <Time iso={p.updated_at} />
                      </td>
                    </motion.tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="px-4 py-6 text-[13px] text-ink-2">Nothing matches “{query}”.</p>
          )}
        </section>
      )}
    </div>
  );
}
