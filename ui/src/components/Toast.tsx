import { CheckCircle, WarningOctagon, X } from "@phosphor-icons/react";
import { AnimatePresence, motion } from "motion/react";
import { useSyncExternalStore } from "react";
import { EASE_OUT, SPRING } from "../motion";

type Kind = "info" | "error";
interface Item {
  id: number;
  text: string;
  kind: Kind;
}

let items: Item[] = [];
let nextId = 1;
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((l) => l());

export function toast(text: string, kind: Kind = "info") {
  const item = { id: nextId++, text, kind };
  items = [...items.slice(-2), item];
  emit();
  // Confirmations leave on their own; errors stay until dismissed so they are not missed.
  if (kind !== "error") setTimeout(() => dismiss(item.id), 4000);
}

function dismiss(id: number) {
  items = items.filter((i) => i.id !== id);
  emit();
}

export function Toaster() {
  const list = useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => items,
  );
  return (
    <div
      role="status"
      aria-live="polite"
      className="pointer-events-none fixed inset-x-4 bottom-4 z-[60] flex flex-col items-center gap-2 sm:left-auto sm:right-6 sm:items-end"
    >
      <AnimatePresence initial={false}>
        {list.map((t) => (
          <motion.div
            key={t.id}
            layout
            initial={{ opacity: 0, y: 14, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, x: 24, transition: { duration: 0.16, ease: EASE_OUT } }}
            transition={SPRING}
            className="pointer-events-auto flex max-w-md items-start gap-2 rounded-[8px] border border-line bg-surface px-3 py-2 text-[13px] shadow-float"
          >
            {t.kind === "error" ? (
              <WarningOctagon size={18} weight="fill" className="mt-px flex-none text-block" />
            ) : (
              <CheckCircle size={18} weight="fill" className="mt-px flex-none text-ok" />
            )}
            <span className="min-w-0 grow">{t.text}</span>
            <button className="-mr-1 flex-none text-ink-3 hover:text-ink" aria-label="Dismiss" onClick={() => dismiss(t.id)}>
              <X size={14} />
            </button>
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  );
}
