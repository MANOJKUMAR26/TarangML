import * as Switch from "@radix-ui/react-switch";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { api, errorMessage } from "../api";
import { toast } from "../components/Toast";
import { Button, Callout, CopyText, cx, PageHeader, Segmented, Status } from "../components/ui";
import { keys, useCatalog, useSettings } from "../data";
import { local } from "../format";
import { setTheme, type Theme } from "../theme";
import type { AiProviderStatus, AiStatus, Doctor, LlmProvider, Settings } from "../types";

const AI_STATUS = ["ai-status"] as const;
const SECRETS_PATH = "~/.tinyml/secrets.toml";
const TASKS: [string, string][] = [
  ["choose", "Choosing"],
  ["follow_up", "Follow-up questions"],
  ["explain", "Explanations"],
  ["qa", "Package questions"],
];

type ChooserMode = "off" | "jev" | "gemini";

const KEY_LABEL: Record<string, string> = { TYPESAFE_API_KEY: "Jev", ANTHROPIC_API_KEY: "Claude API", GEMINI_API_KEY: "Gemini API" };

export function SettingsPage() {
  const client = useQueryClient();
  const settings = useSettings();
  const catalog = useCatalog();
  const doctor = useQuery({ queryKey: keys.doctor, queryFn: () => api<Doctor>("/doctor"), staleTime: 60_000 });
  const ai = useQuery({ queryKey: AI_STATUS, queryFn: () => api<AiStatus>("/ai/status"), staleTime: 15_000 });
  const [theme, setThemeState] = useState<Theme>(local.get<Theme>("tinyml.theme", "light"));
  const [pending, setPending] = useState<string | null>(null);

  /** Saves one change. Returns false on failure so a form can keep what the user typed. */
  const update = async (patch: Record<string, unknown>, message: string, what: string) => {
    setPending(what);
    try {
      const next = await api<Settings>("/settings", { method: "PUT", json: patch });
      client.setQueryData(keys.settings, next);
      await Promise.all([client.invalidateQueries({ queryKey: AI_STATUS }), client.invalidateQueries({ queryKey: ["project"] })]);
      toast(message);
      return true;
    } catch (err) {
      toast(`Settings not saved: ${errorMessage(err)}`, "error");
      return false;
    } finally {
      setPending(null);
    }
  };

  if (settings.isPending) return <SettingsSkeleton />;
  if (settings.error) {
    return (
      <div className="pt-6">
        <Callout level="block" title="Settings could not be loaded">
          {errorMessage(settings.error)}
        </Callout>
      </div>
    );
  }

  const st = settings.data;
  const status = ai.data;
  const keyFound = (name: string) => status?.keys?.[name];
  const keyText = (name: string) =>
    keyFound(name) === undefined ? "Checking for the key…" : keyFound(name) ? `${name} found.` : `Needs ${name}.`;
  const found = doctor.data?.assistant?.claude_code_found;
  const providers: { id: LlmProvider; title: string; text: string; ready?: boolean }[] = [
    { id: "off", title: "Rules only, no AI", text: "Every unsure point becomes a question for you. Everything works this way." },
    { id: "anthropic_api", title: "Claude API", text: keyText("ANTHROPIC_API_KEY"), ready: keyFound("ANTHROPIC_API_KEY") },
    { id: "gemini_api", title: "Gemini API", text: keyText("GEMINI_API_KEY"), ready: keyFound("GEMINI_API_KEY") },
    {
      id: "claude_code",
      title: "Claude Code",
      text: doctor.isPending
        ? "Checking whether Claude Code is installed…"
        : found
          ? `Found ${doctor.data?.assistant?.claude_version}. Uses your own login on this computer.`
          : "Not found on this computer.",
      ready: doctor.isPending ? undefined : !!found,
    },
    { id: "claude_chat", title: "Claude chat", text: "Shows a prompt to paste into Claude chat yourself.", ready: true },
  ];
  const mode: ChooserMode = st.assistant.jev_stand_in === "gemini" ? "gemini" : st.assistant.jev_enabled ? "jev" : "off";
  const setMode = (next: ChooserMode) => {
    const patch =
      next === "gemini"
        ? { jev_stand_in: "gemini" }
        : next === "jev"
          ? { jev_stand_in: "", jev_enabled: true }
          : { jev_stand_in: "", jev_enabled: false };
    const words = { off: "Chooser turned off", jev: "Jev chooses", gemini: "Gemini stands in for Jev" }[next];
    void update(patch, words, "chooser");
  };
  const llmModels =
    st.assistant.provider === "gemini_api"
      ? st.assistant.gemini_models
      : st.assistant.provider === "anthropic_api"
        ? st.assistant.anthropic_models
        : null;
  const testable = catalog.data?.chips.filter((c) => c.testable).length ?? 0;

  return (
    <div>
      <PageHeader title="Settings" lede="These apply to every workspace on this computer." />
      <div className="max-w-[760px]">
        <Section
          id="assistant-title"
          title="Assistant"
          lede="Writes one plain follow-up question when the rules are unsure. It sees column summaries and your objective, never sensor data."
        >
          <div
            role="radiogroup"
            aria-labelledby="assistant-title"
            className="divide-y divide-line rounded-[8px] border border-line bg-surface"
          >
            {providers.map((p) => {
              const on = st.assistant.provider === p.id;
              return (
                <button
                  key={p.id}
                  type="button"
                  role="radio"
                  aria-checked={on}
                  disabled={pending === "provider"}
                  onClick={() => !on && update({ provider: p.id }, `Assistant set to ${p.title}`, "provider")}
                  className="flex w-full items-center gap-3 px-4 py-3 text-left first:rounded-t-[8px] last:rounded-b-[8px] hover:bg-surface-2"
                >
                  <span
                    className={cx(
                      "grid h-4 w-4 flex-none place-items-center rounded-full border",
                      on ? "border-primary" : "border-line-strong",
                    )}
                    aria-hidden
                  >
                    {on ? <span className="h-2 w-2 rounded-full bg-primary" /> : null}
                  </span>
                  <span className="min-w-0 grow">
                    <span className="block font-medium">{p.title}</span>
                    <span className="block text-[13px] text-ink-2">{p.text}</span>
                  </span>
                  {p.id !== "off" && p.ready === false ? <Status tone="warn">Not ready</Status> : null}
                </button>
              );
            })}
          </div>
          {status && st.assistant.provider !== "off" ? (
            <ProviderFacts facts={status.llm} models={llmModels} loading={ai.isFetching} onRetry={() => ai.refetch()} />
          ) : null}
        </Section>

        <Section
          id="chooser-title"
          title="Chooser"
          lede="Picks one option from a fixed list, with a confidence score. Jev does this in production; Gemini can stand in while you test."
        >
          <Segmented<ChooserMode>
            label="Chooser"
            value={mode}
            onChange={setMode}
            options={[
              ["off", "Off"],
              ["jev", "Jev"],
              ["gemini", "Gemini (testing)"],
            ]}
          />
          {mode === "gemini" ? (
            <p className="mt-3 max-w-[72ch] text-[13px] text-ink-2">
              Gemini reports its own confidence, which is not calibrated. Its decisions are logged as Gemini, never as Jev, so they do not
              count when Jev is evaluated.
            </p>
          ) : null}
          {mode === "jev" ? (
            <JevForm
              key={`${st.assistant.jev_base_url}|${st.assistant.jev_model}`}
              baseUrl={st.assistant.jev_base_url}
              model={st.assistant.jev_model}
              saving={pending === "jev"}
              onSave={(patch) => update(patch, "Jev settings saved", "jev")}
            />
          ) : null}
          {status && mode !== "off" ? (
            <ProviderFacts
              facts={status.jev}
              models={status.jev.model ? { choose: status.jev.model } : null}
              loading={ai.isFetching}
              onRetry={() => ai.refetch()}
            />
          ) : null}
        </Section>

        <Section id="keys-title" title="API keys">
          <p className="max-w-[72ch] text-ink-2">
            Keys are read from environment variables or from this file, and are never saved in settings or shown here. Restart{" "}
            <code className="rounded-[4px] bg-surface-2 px-1">tinyml serve</code> after changing an environment variable.
          </p>
          <dl className="spec-list mt-4 rounded-[8px] border border-line bg-surface px-4 text-[13px]">
            <Pair label="Key file">
              <CopyText value={SECRETS_PATH} />
            </Pair>
            {Object.entries(status?.keys ?? {}).map(([name, present]) => (
              <Pair key={name} label={KEY_LABEL[name] ?? name}>
                <span className="flex items-center gap-2">
                  <span className="font-mono text-[12px]">{name}</span>
                  <Status tone={present ? "ok" : "neutral"}>{present ? "Found" : "Not set"}</Status>
                </span>
              </Pair>
            ))}
          </dl>
        </Section>

        <section className="flex items-start gap-6 border-t border-line py-6">
          <div className="grow">
            <h2 id="gates-title" className="text-[14px] font-semibold">
              Review gates
            </h2>
            <p className="mt-1 max-w-[72ch] text-ink-2">
              When on, training waits until you approve the data checks, and comparing chips or building waits until you approve the model.
              Review cards appear in the assistant panel after every stage either way.
            </p>
          </div>
          <Switch.Root
            aria-labelledby="gates-title"
            checked={st.review_gates}
            disabled={pending === "gates"}
            onCheckedChange={(v) =>
              update({ review_gates: v }, v ? "Each stage now waits for your approval" : "Review gates are off", "gates")
            }
            className="relative mt-1 h-6 w-10 flex-none rounded-full border border-line-strong bg-surface-3 transition-colors data-[state=checked]:border-primary data-[state=checked]:bg-primary"
          >
            <Switch.Thumb className="block h-4 w-4 translate-x-[3px] rounded-full bg-surface transition-transform data-[state=checked]:translate-x-[19px]" />
          </Switch.Root>
        </section>

        <Section title="Appearance">
          <Segmented<Theme>
            label="Theme"
            value={theme}
            onChange={(v) => {
              setTheme(v);
              setThemeState(v);
            }}
            options={[
              ["system", "Match the system"],
              ["light", "Light"],
              ["dark", "Dark"],
            ]}
          />
        </Section>

        <Section title="Chip catalog">
          {catalog.data ? (
            <>
              <p className="max-w-[72ch]">
                {catalog.data.chips.length} chips from {catalog.data.vendors.length} makers, version{" "}
                <span className="font-mono">{catalog.data.info.version}</span>. {catalog.data.info.source}.
              </p>
              <p className="mt-1 max-w-[72ch] text-ink-2">
                {testable} of them can be built and tested on this computer. Prices and currents are estimates; memory, cores and clocks are
                datasheet values. Run <code className="rounded-[4px] bg-surface-2 px-1">tinyml doctor</code> to see what is missing for the
                rest.
              </p>
            </>
          ) : (
            <div className="h-10 max-w-[520px] animate-pulse rounded-[6px] bg-surface-2" aria-label="Loading the catalog" />
          )}
        </Section>
      </div>
    </div>
  );
}

function Section({ id, title, lede, children }: { id?: string; title: string; lede?: ReactNode; children: ReactNode }) {
  return (
    <section className="border-t border-line py-6 first:border-t-0 first:pt-0">
      <h2 id={id} className="text-[14px] font-semibold">
        {title}
      </h2>
      {lede ? <p className="mt-1 max-w-[72ch] text-ink-2">{lede}</p> : null}
      <div className={lede ? "mt-4" : "mt-3"}>{children}</div>
    </section>
  );
}

/** What is configured and whether it is answering: models, key, connection. Never the key itself. */
function ProviderFacts({
  facts,
  models,
  loading,
  onRetry,
}: {
  facts: AiProviderStatus;
  models: Record<string, string> | null | undefined;
  loading: boolean;
  onRetry: () => void;
}) {
  const connection = !facts.configured ? (
    <Status>Not set up</Status>
  ) : facts.circuit === "open" ? (
    <Status tone="block">Paused after repeated failures</Status>
  ) : (
    <Status tone="ok">Ready</Status>
  );
  return (
    <dl className="spec-list mt-4 rounded-[8px] border border-line bg-surface px-4 text-[13px]">
      {models
        ? TASKS.filter(([task]) => models[task]).map(([task, label]) => (
            <Pair key={task} label={label}>
              <span className="font-mono text-[12px]">{models[task]}</span>
            </Pair>
          ))
        : null}
      {facts.key_present !== undefined ? <Pair label="API key">{facts.key_present ? "Found" : "Missing"}</Pair> : null}
      <Pair label="Connection">
        <span className="flex flex-wrap items-center gap-2">
          {connection}
          {facts.last_error ? <span className="font-mono text-[12px] text-ink-2">{facts.last_error}</span> : null}
          <Button size="sm" busy={loading} onClick={onRetry}>
            Check again
          </Button>
        </span>
      </Pair>
    </dl>
  );
}

function Pair({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </>
  );
}

const FLOATING = new Set(["", "latest", "stable", "default", "current"]);

/** Jev's address and pinned version. Checked when a field loses focus; what you typed stays if saving fails. */
function JevForm({
  baseUrl,
  model,
  saving,
  onSave,
}: {
  baseUrl: string;
  model: string;
  saving: boolean;
  onSave: (patch: { jev_base_url: string; jev_model: string }) => Promise<boolean>;
}) {
  const [url, setUrl] = useState(baseUrl);
  const [version, setVersion] = useState(model);
  const [touched, setTouched] = useState({ url: false, version: false });
  const urlError = url && !url.startsWith("https://") ? "Use an https:// address." : !url ? "Enter Jev's address." : null;
  const versionError =
    FLOATING.has(version.trim().toLowerCase()) || version.trim().toLowerCase().endsWith("-latest")
      ? "Enter a pinned version such as jev-1.14, not an alias like latest."
      : null;
  const dirty = url !== baseUrl || version !== model;
  const submit = async () => {
    setTouched({ url: true, version: true });
    if (urlError || versionError) return;
    await onSave({ jev_base_url: url.trim(), jev_model: version.trim() });
  };
  return (
    <form
      className="mt-4 grid gap-4 rounded-[8px] border border-line bg-surface p-4 sm:grid-cols-2"
      onSubmit={(e) => {
        e.preventDefault();
        void submit();
      }}
    >
      <Field label="Address" error={touched.url ? urlError : null} htmlFor="jev-url">
        <input
          id="jev-url"
          className={cx("field-input", touched.url && urlError && "border-block")}
          value={url}
          placeholder="https://"
          inputMode="url"
          autoComplete="off"
          spellCheck={false}
          aria-invalid={!!(touched.url && urlError)}
          onChange={(e) => setUrl(e.target.value)}
          onBlur={() => setTouched((t) => ({ ...t, url: true }))}
        />
      </Field>
      <Field label="Version" error={touched.version ? versionError : null} htmlFor="jev-version">
        <input
          id="jev-version"
          className={cx("field-input font-mono", touched.version && versionError && "border-block")}
          value={version}
          placeholder="jev-1.14"
          autoComplete="off"
          spellCheck={false}
          aria-invalid={!!(touched.version && versionError)}
          onChange={(e) => setVersion(e.target.value)}
          onBlur={() => setTouched((t) => ({ ...t, version: true }))}
        />
      </Field>
      <div className="flex items-center justify-end gap-2 sm:col-span-2">
        <span className="mr-auto text-[13px] text-ink-3">The key comes from TYPESAFE_API_KEY.</span>
        <Button type="submit" variant="primary" busy={saving} disabled={!dirty}>
          Save
        </Button>
      </div>
    </form>
  );
}

function Field({ label, error, htmlFor, children }: { label: string; error: string | null; htmlFor: string; children: ReactNode }) {
  return (
    <div>
      <label htmlFor={htmlFor} className="mb-1 block text-[13px] font-medium">
        {label}
      </label>
      {children}
      {error ? (
        <p className="mt-1 text-[12px] text-block" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}

/** Same geometry as the loaded page, so nothing jumps when the settings arrive. */
function SettingsSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading settings">
      <PageHeader title="Settings" lede="These apply to every workspace on this computer." />
      <div className="max-w-[760px] space-y-3">
        <div className="h-5 w-32 animate-pulse rounded-[4px] bg-surface-3" />
        <div className="h-4 w-[60ch] max-w-full animate-pulse rounded-[4px] bg-surface-2" />
        <div className="h-[280px] animate-pulse rounded-[8px] border border-line bg-surface" />
      </div>
    </div>
  );
}
