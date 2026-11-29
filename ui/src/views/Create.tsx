import { ArrowLeft, ArrowRight, CheckCircle, Circle } from "@phosphor-icons/react";
import { useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useMemo, useState } from "react";
import { Link, useLocation } from "wouter";
import { api, errorMessage } from "../api";
import { Button, Callout, cx } from "../components/ui";
import { keys, viewPath } from "../data";
import { DURATION, EASE_OUT } from "../motion";
import type { Project } from "../types";

/** What a good objective mentions. Only a writing aid: the server reads the sentence, not these patterns. */
const CHECKS: { label: string; hint: string; test: RegExp }[] = [
  {
    label: "What it should detect",
    hint: "a fault, an event or an activity",
    test: /\b(detect|warn|alert|notice|recogni[sz]e|classif|tell|flag|spot|count|when)\b/i,
  },
  {
    label: "The sensor or signal",
    hint: "vibration, accelerometer, current, sound…",
    test: /\b(vibrat\w*|accel\w*|imu|gyro\w*|current|sound|audio|temperature|pressure|motion|sensor)\b/i,
  },
  {
    label: "Power source",
    hint: "battery, solar or mains",
    test: /\b(battery|batteries|solar|mains|plugged|wall power|usb power|coin cell)\b/i,
  },
  {
    label: "How it reports",
    hint: "Wi-Fi, Bluetooth, cellular or none",
    test: /\b(wi-?fi|bluetooth|ble|cellular|lte|lora|zigbee|phone|app|offline|no radio)\b/i,
  },
];

const STEPS = ["Describe", "Targets", "Data"];

export function CreateWorkspace() {
  const client = useQueryClient();
  const [, navigate] = useLocation();
  const calm = useReducedMotion();
  const [text, setText] = useState("");
  const [name, setName] = useState("");
  const [touched, setTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const words = text.trim().split(/\s+/).filter(Boolean).length;
  const tooShort = words < 6;
  const met = useMemo(() => CHECKS.map((c) => c.test.test(text)), [text]);

  const create = async () => {
    setTouched(true);
    if (tooShort || busy) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api<{ project: Project }>("/projects", {
        json: { description: text.trim(), name: name.trim() || undefined },
      });
      await client.invalidateQueries({ queryKey: keys.projects });
      // The Brief shows what was read from the sentence and any question that needs an answer.
      navigate(viewPath(res.project.id, "spec"));
    } catch (err) {
      // Keep everything the user typed; say what failed and how to fix it.
      setError(errorMessage(err));
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto w-full max-w-[1040px] pt-8">
      <Link href="/home" className="inline-flex items-center gap-1 text-[13px] text-ink-3 hover:text-ink">
        <ArrowLeft size={14} aria-hidden /> Home
      </Link>

      <ol className="m-0 mt-6 flex list-none items-center gap-2 p-0 text-[13px]" aria-label="Setup steps">
        {STEPS.map((s, i) => (
          <li key={s} className="flex items-center gap-2">
            {i ? <span className="h-px w-8 bg-line-strong/50" aria-hidden /> : null}
            <span
              className={cx(
                "grid h-6 w-6 place-items-center rounded-full border text-[12px] font-medium tabular-nums",
                i === 0 ? "border-primary bg-primary text-on-primary" : "border-line text-ink-3",
              )}
            >
              {i + 1}
            </span>
            <span className={i === 0 ? "font-medium text-ink" : "text-ink-3"} aria-current={i === 0 ? "step" : undefined}>
              {s}
            </span>
          </li>
        ))}
      </ol>

      <motion.div
        initial={calm ? false : { opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: DURATION.slow, ease: EASE_OUT }}
        className="mt-6 grid gap-8 lg:grid-cols-[minmax(0,1fr)_320px]"
      >
        <form
          className="rounded-[12px] border border-line bg-surface"
          onSubmit={(e) => {
            e.preventDefault();
            void create();
          }}
        >
          <div className="border-b border-line p-6">
            <h1 className="text-[20px] font-semibold leading-7">Describe your device</h1>
            <p className="mt-1 max-w-[64ch] text-ink-2">
              One or two sentences, the way you would explain it to a colleague. TarangML reads the use case and limits from it; you can
              change them on the next page.
            </p>
          </div>
          <div className="space-y-6 p-6">
            <div>
              <label htmlFor="objective" className="mb-2 block text-[13px] font-medium">
                Objective
              </label>
              <textarea
                id="objective"
                autoFocus
                rows={5}
                value={text}
                onChange={(e) => setText(e.target.value)}
                onBlur={() => text && setTouched(true)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) void create();
                }}
                placeholder="What should the device notice, from which sensor, and how is it powered and connected?"
                aria-invalid={touched && tooShort}
                aria-describedby="objective-help"
                className={cx("field-input resize-y py-2 text-[15px] leading-6", touched && tooShort && "border-block")}
              />
              <p id="objective-help" className={cx("mt-2 text-[12px]", touched && tooShort ? "text-block" : "text-ink-3")}>
                {touched && tooShort
                  ? "Add a little more: what it should detect and from which sensor (at least six words)."
                  : `${words} ${words === 1 ? "word" : "words"}`}
              </p>
            </div>
            <div>
              <label htmlFor="ws-name" className="mb-2 block text-[13px] font-medium">
                Name <span className="font-normal text-ink-3">(optional)</span>
              </label>
              <input
                id="ws-name"
                className="field-input max-w-[360px]"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Named from the objective if left empty"
                autoComplete="off"
              />
            </div>
            {error ? (
              <Callout level="block" title="The workspace was not created">
                {error}. Your text is kept; check that <code>tinyml serve</code> is running and try again.
              </Callout>
            ) : null}
          </div>
          <div className="flex items-center justify-end gap-3 border-t border-line px-6 py-4">
            <span className="mr-auto hidden text-[12px] text-ink-3 sm:block">
              <span className="kbd">⌘</span> <span className="kbd">Enter</span> to create
            </span>
            <Link href="/home" className="btn">
              Cancel
            </Link>
            <Button type="submit" variant="primary" busy={busy}>
              Create workspace
              {!busy ? <ArrowRight size={16} weight="bold" className="nudge" /> : null}
            </Button>
          </div>
        </form>

        <aside aria-labelledby="checklist-title" className="self-start rounded-[12px] border border-line bg-surface p-6">
          <h2 id="checklist-title" className="text-[14px] font-semibold">
            A good objective mentions
          </h2>
          <ul className="m-0 mt-4 list-none space-y-4 p-0">
            {CHECKS.map((c, i) => (
              <li key={c.label} className="flex gap-3">
                <AnimatePresence mode="wait" initial={false}>
                  <motion.span
                    key={met[i] ? "on" : "off"}
                    initial={calm ? false : { scale: 0.6, opacity: 0 }}
                    animate={{ scale: 1, opacity: 1 }}
                    exit={{ scale: 0.6, opacity: 0, transition: { duration: 0.08 } }}
                    transition={{ duration: DURATION.fast, ease: EASE_OUT }}
                    className="mt-0.5 flex-none"
                  >
                    {met[i] ? (
                      <CheckCircle size={16} weight="fill" className="text-signal" aria-label="mentioned" />
                    ) : (
                      <Circle size={16} className="text-line-strong" aria-label="not mentioned yet" />
                    )}
                  </motion.span>
                </AnimatePresence>
                <span>
                  <span className={cx("block text-[13px] font-medium", met[i] ? "text-ink" : "text-ink-2")}>{c.label}</span>
                  <span className="block text-[12px] text-ink-3">{c.hint}</span>
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-6 border-t border-line pt-4 text-[12px] leading-5 text-ink-3">
            Missing something? That is fine. Anything unclear becomes one short question on the next page.
          </p>
        </aside>
      </motion.div>
    </div>
  );
}
