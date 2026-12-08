import { Fragment, useEffect, useState } from "react";
import type { CheckId, ClaimFile, LockFile, ReportFile, RunDetailData } from "../types";
import {
  buildClaimProvenRows,
  outcomeForClaim,
  statusColorClass,
  verdictColorClass,
  verdictReason,
} from "../lib/format";
import { VerdictMark } from "./StatusMark";
import { Timeline } from "./Timeline";
import { CheckRow } from "./CheckRow";
import { NarrativePanel } from "./NarrativePanel";

interface RunDetailProps {
  runId: string;
  exported?: boolean;
}

function ClaimSummaryWithSpans({
  claimFile,
  report,
}: {
  claimFile: ClaimFile;
  report: ReportFile;
}) {
  const { summary, claims } = claimFile;
  const spans = claims
    .filter(
      (c): c is typeof c & { span: [number, number] } =>
        Array.isArray(c.span) &&
        c.span.length === 2 &&
        c.span[0] >= 0 &&
        c.span[1] > c.span[0] &&
        c.span[1] <= summary.length
    )
    .map((c) => ({
      start: c.span[0],
      end: c.span[1],
      status: outcomeForClaim(c, report),
    }))
    .sort((a, b) => a.start - b.start);

  const segments: Array<{
    text: string;
    underlineClass: string | null;
  }> = [];
  let cursor = 0;

  for (const item of spans) {
    if (item.start < cursor) continue;
    if (item.start > cursor) {
      segments.push({
        text: summary.slice(cursor, item.start),
        underlineClass: null,
      });
    }
    const decorationColor =
      item.status === "fail"
        ? "decoration-mismatch"
        : item.status === "warn"
          ? "decoration-warning"
          : "decoration-verified";
    segments.push({
      text: summary.slice(item.start, item.end),
      underlineClass: `underline decoration-2 underline-offset-4 ${decorationColor}`,
    });
    cursor = item.end;
  }

  if (cursor < summary.length) {
    segments.push({
      text: summary.slice(cursor),
      underlineClass: null,
    });
  }

  return (
    <blockquote className="text-lg font-semibold leading-snug text-ink sm:text-xl print-ink">
      “
      {segments.map((seg, idx) =>
        seg.underlineClass ? (
          <span key={idx} className={seg.underlineClass}>
            {seg.text}
          </span>
        ) : (
          <Fragment key={idx}>{seg.text}</Fragment>
        )
      )}
      ”
    </blockquote>
  );
}

export function RunDetail({ runId, exported = false }: RunDetailProps) {
  const [data, setData] = useState<RunDetailData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [openChecks, setOpenChecks] = useState<Set<CheckId>>(new Set());

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);

    const encodedId = encodeURIComponent(runId);

    async function fetchJson<T>(path: string): Promise<T> {
      const res = await fetch(path);
      if (!res.ok) {
        throw new Error(`${path} returned ${res.status}`);
      }
      return (await res.json()) as T;
    }

    Promise.all([
      fetchJson<ReportFile>(`runs/${encodedId}/report.json`),
      fetchJson<ClaimFile>(`runs/${encodedId}/claim.json`),
      fetchJson<LockFile>(`runs/${encodedId}/lock.json`),
    ])
      .then(([report, claim, lock]) => {
        if (cancelled) return;
        setData({ report, claim, lock });
        if (exported) {
          setOpenChecks(
            new Set(
              report.checks
                .filter((c) => c.status !== "skipped")
                .map((c) => c.id)
            )
          );
        } else {
          setOpenChecks(new Set());
        }
        setLoading(false);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "Failed to load run");
        setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [runId, exported]);

  if (loading) {
    return (
      <section className="border border-rule bg-panel px-4 py-6 text-base text-muted">
        Loading run <span className="font-mono text-ink">{runId}</span>...
      </section>
    );
  }

  if (error || !data) {
    return (
      <section className="border border-rule bg-panel px-4 py-6 text-base text-mismatch">
        Could not load run <span className="font-mono">{runId}</span>:{" "}
        {error ?? "missing data"}
      </section>
    );
  }

  const { report, claim, lock } = data;
  const activeChecks = report.checks.filter((c) => c.status !== "skipped");
  const skippedChecks = report.checks.filter((c) => c.status === "skipped");
  const provenRows = buildClaimProvenRows(claim, report);
  const verdictClass = verdictColorClass(report.verdict);
  const reason = verdictReason(report);

  function toggleCheck(id: CheckId) {
    setOpenChecks((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  }

  function openAndScrollToCheck(id: CheckId) {
    const isSkipped = skippedChecks.some((c) => c.id === id);
    if (!isSkipped) {
      setOpenChecks((prev) => {
        const next = new Set(prev);
        next.add(id);
        return next;
      });
    }

    const prefersReduced =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    requestAnimationFrame(() => {
      const targetId = isSkipped ? "skipped-checks" : `check-${id}`;
      const el = document.getElementById(targetId);
      if (el) {
        el.scrollIntoView({
          behavior: prefersReduced ? "auto" : "smooth",
          block: "nearest",
        });
      }
    });
  }

  const allExpanded =
    activeChecks.length > 0 &&
    activeChecks.every((c) => openChecks.has(c.id));

  function toggleAllChecks() {
    if (allExpanded) {
      setOpenChecks(new Set());
    } else {
      setOpenChecks(new Set(activeChecks.map((c) => c.id)));
    }
  }

  return (
    <article className="space-y-8">
      {/* The claim on trial (one bold element) */}
      <header className="border border-rule bg-panel p-5 sm:p-6 print-reset-bg print-rule">
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_auto] lg:items-start">
          <div>
            <ClaimSummaryWithSpans claimFile={claim} report={report} />
          </div>

          <div className="lg:max-w-xs lg:text-right">
            <div
              className={`inline-flex items-center gap-2 text-lg font-bold ${verdictClass}`}
            >
              <VerdictMark verdict={report.verdict} />
              <span>{report.verdict}</span>
            </div>
            <p className="mt-1.5 text-base text-ink print-ink">{reason}</p>
          </div>
        </div>

        <div className="mt-5 flex flex-col gap-1 border-t border-rule pt-4 text-xs text-muted sm:flex-row sm:flex-wrap sm:items-baseline sm:gap-6 print-rule print-muted">
          <div>
            <span>Run </span>
            <span className="font-mono text-ink print-ink">
              {report.run_id}
            </span>
          </div>
          <div>
            <span>Hypothesis: </span>
            <span className="text-ink print-ink">{lock.hypothesis}</span>
          </div>
        </div>
      </header>

      {/* Claimed vs Proven */}
      <section aria-label="Claimed versus Proven">
        <h2 className="mb-3 text-md font-semibold text-ink print-ink">
          Claimed vs Proven
        </h2>
        <div className="overflow-x-auto border border-rule print-rule">
          <table className="w-full border-collapse text-left text-base">
            <thead>
              <tr className="border-b border-rule bg-panel text-xs font-medium text-muted print-reset-bg print-rule print-muted">
                <th scope="col" className="w-1/2 px-4 py-2.5">
                  Claimed
                </th>
                <th scope="col" className="w-1/2 px-4 py-2.5">
                  Proven
                </th>
              </tr>
            </thead>
            <tbody>
              {provenRows.length === 0 ? (
                <tr>
                  <td
                    colSpan={2}
                    className="px-4 py-3 text-muted print-muted"
                  >
                    No structured claims extracted from the summary.
                  </td>
                </tr>
              ) : (
                provenRows.map((row, idx) => (
                  <tr
                    key={idx}
                    className="border-b border-rule last:border-b-0 print-rule"
                  >
                    <td className="px-4 py-3 align-top font-mono text-base text-ink print-ink">
                      {row.claimedText}
                    </td>
                    <td className="px-4 py-3 align-top">
                      <ul className="space-y-1">
                        {row.provenItems.map((item, itemIdx) => (
                          <li
                            key={itemIdx}
                            className="flex flex-wrap items-baseline gap-2.5"
                          >
                            <span
                              className={`font-mono text-base font-medium ${statusColorClass(
                                item.status
                              )}`}
                            >
                              {item.value}
                            </span>
                            <button
                              type="button"
                              onClick={() =>
                                openAndScrollToCheck(item.checkId)
                              }
                              className="rounded-[4px] border border-rule bg-panel px-1.5 py-0.5 font-mono text-xs text-muted hover:text-ink print-reset-bg print-rule print-muted"
                            >
                              {item.checkId}
                            </button>
                          </li>
                        ))}
                      </ul>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* Two-column body: Timeline (~40%) + Checks (~60%) */}
      <div className="grid gap-8 lg:grid-cols-[2fr_3fr] lg:items-start">
        <Timeline events={report.timeline} lock={lock} />

        <section aria-label="Verification checks">
          <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="text-md font-semibold text-ink print-ink">
              Checks
            </h2>
            {!exported && activeChecks.length > 0 && (
              <button
                type="button"
                onClick={toggleAllChecks}
                className="no-print rounded-[4px] border border-rule bg-panel px-2.5 py-1 text-xs text-muted hover:text-ink"
              >
                {allExpanded ? "Collapse all" : "Expand all"}
              </button>
            )}
          </div>

          <div className="border border-rule print-rule">
            {activeChecks.map((check) => (
              <CheckRow
                key={check.id}
                check={check}
                isOpen={exported || openChecks.has(check.id)}
                onToggle={() => toggleCheck(check.id)}
              />
            ))}
          </div>

          {skippedChecks.length > 0 && (
            <p
              id="skipped-checks"
              className="mt-3 text-xs text-muted print-muted"
            >
              Not applicable to this run:{" "}
              <span className="font-mono">
                {skippedChecks.map((c) => c.id).join(", ")}
              </span>
            </p>
          )}
        </section>
      </div>

      {/* Narrative panel */}
      <NarrativePanel
        narrative={report.narrative}
        onSelectCheck={openAndScrollToCheck}
      />
    </article>
  );
}
