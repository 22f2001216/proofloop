import type { RunIndexEntry } from "../types";
import { formatUtcTime, verdictColorClass } from "../lib/format";
import { VerdictMark } from "./StatusMark";

interface RunsListProps {
  runs: RunIndexEntry[];
  loading: boolean;
  error: string | null;
  onOpenRun: (runId: string) => void;
}

export function RunsList({ runs, loading, error, onOpenRun }: RunsListProps) {
  const sortedRuns = [...runs].sort((a, b) =>
    b.created_at.localeCompare(a.created_at)
  );

  if (loading) {
    return (
      <section className="border border-rule bg-panel px-4 py-6 text-base text-muted">
        Loading runs...
      </section>
    );
  }

  if (error) {
    return (
      <section className="border border-rule bg-panel px-4 py-6 text-base text-mismatch">
        Could not load runs index: {error}
      </section>
    );
  }

  if (sortedRuns.length === 0) {
    return (
      <section className="border border-rule bg-panel px-6 py-10 text-base">
        <p className="text-ink">No verification runs recorded yet.</p>
        <p className="mt-2 text-muted">
          Run{" "}
          <code className="font-mono text-ink">proofloop demo all</code> to
          populate the sample runs.
        </p>
      </section>
    );
  }

  return (
    <section aria-label="Recorded runs">
      <div className="mb-4 flex items-baseline justify-between gap-4">
        <h1 className="text-lg font-semibold text-ink">Evidence runs</h1>
        <span className="font-mono text-xs text-muted">
          {sortedRuns.length} {sortedRuns.length === 1 ? "run" : "runs"}
        </span>
      </div>

      <div className="overflow-x-auto border border-rule">
        <table className="w-full border-collapse text-left text-base">
          <thead>
            <tr className="border-b border-rule bg-panel text-xs font-medium text-muted">
              <th scope="col" className="px-3 py-2.5 whitespace-nowrap">
                Verdict
              </th>
              <th scope="col" className="px-3 py-2.5 whitespace-nowrap">
                Kind
              </th>
              <th scope="col" className="px-3 py-2.5 whitespace-nowrap">
                Headline claim
              </th>
              <th scope="col" className="px-3 py-2.5">
                Hypothesis
              </th>
              <th scope="col" className="px-3 py-2.5 whitespace-nowrap">
                Created
              </th>
              <th scope="col" className="px-3 py-2.5 whitespace-nowrap text-right">
                Pass
              </th>
              <th scope="col" className="px-3 py-2.5 whitespace-nowrap text-right">
                Warn
              </th>
              <th scope="col" className="px-3 py-2.5 whitespace-nowrap text-right">
                Fail
              </th>
            </tr>
          </thead>
          <tbody>
            {sortedRuns.map((run) => {
              const colorClass = verdictColorClass(run.verdict);
              const href = `#/run/${encodeURIComponent(run.run_id)}`;
              return (
                <tr
                  key={run.run_id}
                  onClick={() => onOpenRun(run.run_id)}
                  className="disclosure-transition cursor-pointer border-b border-rule last:border-b-0 hover:bg-panel"
                >
                  <td className="px-3 py-3 whitespace-nowrap align-top">
                    <a
                      href={href}
                      onClick={(e) => {
                        e.preventDefault();
                        e.stopPropagation();
                        onOpenRun(run.run_id);
                      }}
                      className={`inline-flex items-center gap-1.5 font-semibold no-underline ${colorClass}`}
                    >
                      <VerdictMark verdict={run.verdict} />
                      <span>{run.verdict ?? "Pending"}</span>
                    </a>
                  </td>
                  <td className="px-3 py-3 whitespace-nowrap align-top font-mono text-xs text-muted">
                    {run.kind}
                  </td>
                  <td className="px-3 py-3 whitespace-nowrap align-top text-ink">
                    {run.headline_claim ? (
                      <span>“{run.headline_claim}”</span>
                    ) : (
                      <span className="text-muted">No headline claim</span>
                    )}
                  </td>
                  <td className="max-w-xs px-3 py-3 align-top text-muted">
                    <span className="block truncate" title={run.hypothesis}>
                      {run.hypothesis}
                    </span>
                  </td>
                  <td className="px-3 py-3 whitespace-nowrap align-top font-mono text-xs text-muted">
                    {formatUtcTime(run.created_at)}
                  </td>
                  <td className="px-3 py-3 whitespace-nowrap align-top text-right font-mono text-xs tabular-nums text-ink">
                    {run.counts ? run.counts.pass : "-"}
                  </td>
                  <td
                    className={`px-3 py-3 whitespace-nowrap align-top text-right font-mono text-xs tabular-nums ${
                      run.counts && run.counts.warn > 0
                        ? "text-warning"
                        : "text-muted"
                    }`}
                  >
                    {run.counts ? run.counts.warn : "-"}
                  </td>
                  <td
                    className={`px-3 py-3 whitespace-nowrap align-top text-right font-mono text-xs tabular-nums ${
                      run.counts && run.counts.fail > 0
                        ? "text-mismatch"
                        : "text-muted"
                    }`}
                  >
                    {run.counts ? run.counts.fail : "-"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
