import { useEffect, useState } from "react";
import type { RunIndexEntry, RunsIndex } from "./types";
import { RunsList } from "./components/RunsList";
import { RunDetail } from "./components/RunDetail";

type Route =
  | { view: "list" }
  | { view: "detail"; runId: string; exported: boolean };

function parseHashRoute(): Route {
  const raw = window.location.hash || "#/";
  const cleaned = raw.startsWith("#") ? raw.slice(1) : raw;

  const exportMatch = cleaned.match(/^\/export\/([^/?#]+)/);
  if (exportMatch) {
    return {
      view: "detail",
      runId: decodeURIComponent(exportMatch[1]),
      exported: true,
    };
  }

  const runMatch = cleaned.match(/^\/run\/([^/?#]+)/);
  if (runMatch) {
    return {
      view: "detail",
      runId: decodeURIComponent(runMatch[1]),
      exported: false,
    };
  }

  return { view: "list" };
}

export function App() {
  const [route, setRoute] = useState<Route>(() => parseHashRoute());
  const [runs, setRuns] = useState<RunIndexEntry[]>([]);
  const [loadingIndex, setLoadingIndex] = useState(true);
  const [indexError, setIndexError] = useState<string | null>(null);

  useEffect(() => {
    const onHashChange = () => setRoute(parseHashRoute());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  useEffect(() => {
    let cancelled = false;
    setLoadingIndex(true);
    fetch("runs/index.json")
      .then((res) => {
        if (!res.ok) {
          throw new Error(`runs/index.json returned ${res.status}`);
        }
        return res.json() as Promise<RunsIndex>;
      })
      .then((data) => {
        if (cancelled) return;
        setRuns(Array.isArray(data.runs) ? data.runs : []);
        setLoadingIndex(false);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setIndexError(
          err instanceof Error ? err.message : "Failed to load runs index"
        );
        setLoadingIndex(false);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const isExported = route.view === "detail" && route.exported;

  function openRun(runId: string) {
    window.location.hash = `#/run/${encodeURIComponent(runId)}`;
  }

  return (
    <div className="min-h-screen bg-bg text-ink print-reset-bg print-ink">
      {!isExported && (
        <header className="no-print border-b border-rule bg-bg">
          <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
            <div className="flex items-baseline gap-6">
              <a
                href="#/"
                className="text-md font-semibold text-ink no-underline hover:opacity-85"
              >
                ProofLoop
              </a>
              <span className="hidden text-xs text-muted sm:inline">
                Evidence verification ledger
              </span>
            </div>

            {route.view === "detail" && (
              <nav aria-label="Breadcrumb" className="flex items-center gap-3">
                <a
                  href="#/"
                  className="rounded-[4px] border border-rule bg-panel px-2.5 py-1 text-xs text-ink no-underline hover:border-ink"
                >
                  All runs
                </a>
                <button
                  type="button"
                  onClick={() => window.print()}
                  className="rounded-[4px] border border-rule bg-panel px-2.5 py-1 text-xs text-muted hover:text-ink"
                >
                  Print
                </button>
              </nav>
            )}
          </div>
        </header>
      )}

      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6 sm:py-8">
        {route.view === "list" ? (
          <RunsList
            runs={runs}
            loading={loadingIndex}
            error={indexError}
            onOpenRun={openRun}
          />
        ) : (
          <RunDetail runId={route.runId} exported={route.exported} />
        )}
      </main>
    </div>
  );
}

export default App;
