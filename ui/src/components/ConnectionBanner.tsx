import { WifiSlash } from "@phosphor-icons/react";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api } from "../api";
import { exactTime } from "../format";

/** A persistent strip while the local server is unreachable, so nobody acts on frozen numbers. */
export function ConnectionBanner() {
  const health = useQuery({
    queryKey: ["health"],
    queryFn: () => api<{ ok: boolean }>("/health"),
    refetchInterval: 10_000,
    refetchIntervalInBackground: false,
    retry: 0,
  });
  const [lastOk, setLastOk] = useState<string | null>(null);
  useEffect(() => {
    if (health.isSuccess) setLastOk(new Date(health.dataUpdatedAt).toISOString());
  }, [health.isSuccess, health.dataUpdatedAt]);

  if (!health.isError) return null;
  return (
    <div
      role="alert"
      className="flex flex-none items-center gap-2 border-b border-line bg-warn-wash px-4 py-2 text-[13px] text-ink sm:px-6"
    >
      <WifiSlash size={16} className="flex-none text-warn" aria-hidden />
      <span className="min-w-0 grow">
        Cannot reach the tinyml server. Values on screen may be out of date
        {lastOk ? <> (last updated {exactTime(lastOk)})</> : null}. Check that <code>tinyml serve</code> is still running; this page retries
        every 10 s.
      </span>
      <button type="button" className="btn btn-sm" onClick={() => health.refetch()} disabled={health.isFetching}>
        Retry now
      </button>
    </div>
  );
}
