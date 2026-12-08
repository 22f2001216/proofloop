import type { CheckResult } from "../types";
import { statusColorClass, statusLabel } from "../lib/format";
import { CheckStatusMark } from "./StatusMark";
import { DiffViewer } from "./DiffViewer";

interface CheckRowProps {
  check: CheckResult;
  isOpen: boolean;
  onToggle: () => void;
}

export function CheckRow({ check, isOpen, onToggle }: CheckRowProps) {
  const statusColor = statusColorClass(check.status);
  const diff =
    check.id === "C3" && typeof check.details.diff === "string"
      ? check.details.diff
      : null;
  const droppedIds = Array.isArray(check.details.dropped_ids)
    ? (check.details.dropped_ids as string[])
    : [];
  const extraIds = Array.isArray(check.details.extra_ids)
    ? (check.details.extra_ids as string[])
    : [];

  return (
    <div
      id={`check-${check.id}`}
      className={`disclosure-transition border-b border-rule last:border-b-0 print-rule ${
        isOpen ? "bg-panel print-reset-bg" : "bg-bg hover:bg-panel print-reset-bg"
      }`}
    >
      <button
        type="button"
        aria-expanded={isOpen}
        onClick={onToggle}
        className="w-full px-4 py-3 text-left"
      >
        <div className="flex items-start justify-between gap-4">
          <div className="flex min-w-0 flex-wrap items-baseline gap-x-3 gap-y-1">
            <span className="shrink-0 font-mono text-xs text-muted print-muted">
              {check.id}
            </span>
            <span
              className={`inline-flex shrink-0 items-center gap-1.5 text-xs font-semibold ${statusColor}`}
            >
              <CheckStatusMark status={check.status} />
              <span>{statusLabel(check.status)}</span>
            </span>
            <span className="min-w-0 text-base font-medium text-ink print-ink">
              {check.title}
            </span>
          </div>
          <span className="no-print shrink-0 font-mono text-xs text-muted">
            {isOpen ? "Hide" : "Evidence"}
          </span>
        </div>

        {(check.expected || check.actual) && (
          <div className="mt-1.5 grid gap-1 text-xs sm:grid-cols-2 sm:gap-4">
            <div className="text-muted print-muted">
              Expected:{" "}
              <span className="font-mono text-ink print-ink">
                {check.expected || "-"}
              </span>
            </div>
            <div className="text-muted print-muted">
              Actual:{" "}
              <span className="font-mono text-ink print-ink">
                {check.actual || "-"}
              </span>
            </div>
          </div>
        )}
      </button>

      <div
        className={`check-evidence-panel border-t border-rule px-4 py-3 print-rule ${
          isOpen ? "block" : "hidden"
        }`}
      >
        {check.evidence.length > 0 ? (
          <ul className="space-y-2">
            {check.evidence.map((item, idx) => {
              const location = item.file
                ? item.line !== null
                  ? `${item.file}:${item.line}`
                  : item.file
                : "No file cited";
              return (
                <li
                  key={idx}
                  className="grid grid-cols-[minmax(0,1fr)_auto] items-baseline gap-3 text-xs"
                >
                  <div className="flex min-w-0 flex-wrap items-baseline gap-x-3 gap-y-0.5">
                    <span className="break-all font-mono text-ink print-ink">
                      {location}
                    </span>
                    <span className="text-muted print-muted">{item.note}</span>
                  </div>
                  {item.ledger_seq !== null && (
                    <span className="shrink-0 font-mono text-muted print-muted">
                      seq {item.ledger_seq}
                    </span>
                  )}
                </li>
              );
            })}
          </ul>
        ) : (
          <p className="text-xs text-muted print-muted">
            No extra evidence entries attached.
          </p>
        )}

        {droppedIds.length > 0 && (
          <div className="mt-3 border border-rule bg-bg p-3 print-reset-bg print-rule">
            <p className="text-xs text-muted print-muted">
              Dropped eval ids ({droppedIds.length})
            </p>
            <p className="mt-1.5 break-words font-mono text-xs text-ink print-ink">
              {droppedIds.join(", ")}
            </p>
          </div>
        )}

        {extraIds.length > 0 && (
          <div className="mt-3 border border-rule bg-bg p-3 print-reset-bg print-rule">
            <p className="text-xs text-muted print-muted">
              Extra eval ids ({extraIds.length})
            </p>
            <p className="mt-1.5 break-words font-mono text-xs text-ink print-ink">
              {extraIds.join(", ")}
            </p>
          </div>
        )}

        {diff && <DiffViewer diff={diff} />}
      </div>
    </div>
  );
}
