import type { LockFile, TimelineEvent } from "../types";
import {
  findLockedMatch,
  formatUtcTime,
  isLockedFileEditedByHook,
  normalizePath,
  timelineEventLabel,
} from "../lib/format";

interface TimelineProps {
  events: TimelineEvent[];
  lock: LockFile;
}

function eventDetail(event: TimelineEvent, lock: LockFile): string | null {
  const payload = event.payload;
  if (event.event === "file.changed" && typeof payload.file_path === "string") {
    const matched = findLockedMatch(payload.file_path, lock);
    if (matched) return matched;
    const normalized = normalizePath(payload.file_path);
    const parts = normalized.split("/");
    return parts.slice(-3).join("/");
  }
  if (event.event === "exec.completed") {
    const n = payload.n;
    const exitCode = payload.exit_code;
    if (typeof n === "number" && typeof exitCode === "number") {
      return `exec #${n}, exit ${exitCode}`;
    }
  }
  if (event.event === "bash.executed" && typeof payload.command === "string") {
    return payload.command;
  }
  if (event.event === "run.locked" && typeof payload.lock_sha256 === "string") {
    return `sha256 ${payload.lock_sha256.slice(0, 12)}`;
  }
  if (
    event.event === "claim.submitted" &&
    typeof payload.claim_sha256 === "string"
  ) {
    return `sha256 ${payload.claim_sha256.slice(0, 12)}`;
  }
  if (
    event.event === "report.written" &&
    typeof payload.verdict === "string"
  ) {
    return payload.verdict;
  }
  return null;
}

export function Timeline({ events, lock }: TimelineProps) {
  const lockEvent = events.find((e) => e.event === "run.locked");
  const lockSeq = lockEvent ? lockEvent.seq : null;

  return (
    <section aria-label="Custody timeline">
      <h2 className="mb-3 text-md font-semibold text-ink print-ink">
        Custody timeline
      </h2>

      <div className="border border-rule bg-panel p-4 print-reset-bg print-rule">
        {events.length === 0 ? (
          <p className="text-base text-muted print-muted">
            No timeline events recorded for this run.
          </p>
        ) : (
          <ol className="relative space-y-4 border-l border-rule pl-5 print-rule">
            {events.map((event) => {
              const tamperedHookEdit = isLockedFileEditedByHook(
                event,
                lock,
                lockSeq
              );
              const detail = eventDetail(event, lock);
              const rawPath =
                typeof event.payload.file_path === "string"
                  ? event.payload.file_path
                  : undefined;

              return (
                <li key={event.seq} className="relative">
                  <span
                    aria-hidden="true"
                    className={`absolute -left-[25px] top-1.5 h-2 w-2 border ${
                      tamperedHookEdit
                        ? "border-mismatch bg-mismatch"
                        : "border-rule bg-bg print-reset-bg"
                    }`}
                  />

                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <div className="flex items-baseline gap-2">
                      <span className="font-mono text-xs text-muted print-muted">
                        #{event.seq}
                      </span>
                      <span
                        className={`text-base font-medium ${
                          tamperedHookEdit
                            ? "text-mismatch"
                            : "text-ink print-ink"
                        }`}
                      >
                        {timelineEventLabel(event.event)}
                      </span>
                    </div>
                    <span className="font-mono text-xs text-muted print-muted">
                      {formatUtcTime(event.ts)}
                    </span>
                  </div>

                  {tamperedHookEdit && (
                    <p className="mt-1 text-xs font-medium text-mismatch">
                      Locked file modified after lock
                    </p>
                  )}

                  {detail && (
                    <p
                      className={`mt-1 break-all font-mono text-xs ${
                        tamperedHookEdit
                          ? "text-mismatch"
                          : "text-muted print-muted"
                      }`}
                      title={rawPath}
                    >
                      {detail}
                    </p>
                  )}
                </li>
              );
            })}
          </ol>
        )}
      </div>
    </section>
  );
}
