import type {
  CheckId,
  CheckResult,
  CheckStatus,
  ClaimFile,
  ClaimItem,
  LockFile,
  ReportFile,
  TimelineEvent,
  Verdict,
} from "../types";

export function verdictColorClass(verdict: Verdict | null): string {
  if (verdict === "VERIFIED") return "text-verified";
  if (verdict === "WARNING") return "text-warning";
  if (verdict === "EVIDENCE MISMATCH") return "text-mismatch";
  return "text-muted";
}

export function statusColorClass(status: CheckStatus): string {
  if (status === "pass") return "text-verified";
  if (status === "warn") return "text-warning";
  if (status === "fail") return "text-mismatch";
  return "text-muted";
}

export function statusLabel(status: CheckStatus): string {
  if (status === "pass") return "Pass";
  if (status === "warn") return "Warn";
  if (status === "fail") return "Fail";
  return "Skipped";
}

export function formatUtcTime(iso: string): string {
  const match = iso.match(/^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2}:\d{2})Z$/);
  if (match) {
    return `${match[1]} ${match[2]} UTC`;
  }
  return iso;
}

export function normalizePath(path: string): string {
  return path.replace(/\\/g, "/");
}

export function findLockedMatch(
  filePath: string,
  lock: LockFile
): string | null {
  const normalized = normalizePath(filePath);
  const lockedKeys = Object.keys(lock.locked_files);
  for (const key of lockedKeys) {
    if (normalized === key || normalized.endsWith(`/${key}`)) {
      return key;
    }
  }
  return null;
}

export function isLockedFileEditedByHook(
  event: TimelineEvent,
  lock: LockFile,
  lockSeq: number | null
): boolean {
  if (event.source !== "hook" || event.event !== "file.changed") {
    return false;
  }
  if (lockSeq !== null && event.seq <= lockSeq) {
    return false;
  }
  const filePath = event.payload.file_path;
  if (typeof filePath !== "string") {
    return false;
  }
  // Mirror C2: only test/eval files are protected; editing locked code is the agent's job.
  const key = findLockedMatch(filePath, lock);
  const role = key ? lock.locked_files[key]?.role : undefined;
  return role === "test" || role === "eval";
}

export function timelineEventLabel(eventName: string): string {
  switch (eventName) {
    case "run.locked":
      return "Files locked";
    case "file.changed":
      return "File edited (by hook)";
    case "bash.executed":
      return "Shell command ran";
    case "exec.completed":
      return "Command ran";
    case "claim.submitted":
      return "Claim submitted";
    case "report.written":
      return "Report written";
    case "report.annotated":
      return "Explanation added";
    default:
      return eventName;
  }
}

export function verdictReason(report: ReportFile): string {
  const firstFail = report.checks.find((c) => c.status === "fail");
  if (firstFail) return firstFail.title;
  const firstWarn = report.checks.find((c) => c.status === "warn");
  if (firstWarn) return firstWarn.title;
  const activeCount = report.checks.filter((c) => c.status !== "skipped").length;
  return `All ${activeCount} applicable checks passed`;
}

export function outcomeForClaim(
  claim: ClaimItem,
  report: ReportFile
): CheckStatus {
  const byId = new Map<CheckId, CheckResult>(
    report.checks.map((c) => [c.id, c])
  );
  const relevantIds: CheckId[] =
    claim.kind === "metric" ? ["C6", "C7", "C5", "C8"] : ["C4", "C3", "C2", "C8"];
  const relevant = relevantIds
    .map((id) => byId.get(id))
    .filter((c): c is CheckResult => Boolean(c && c.status !== "skipped"));

  if (relevant.some((c) => c.status === "fail")) return "fail";
  if (relevant.some((c) => c.status === "warn")) return "warn";
  if (relevant.some((c) => c.status === "pass")) return "pass";

  if (report.verdict === "EVIDENCE MISMATCH") return "fail";
  if (report.verdict === "WARNING") return "warn";
  return "pass";
}

export interface ProvenEvidenceItem {
  value: string;
  checkId: CheckId;
  status: CheckStatus;
}

export interface ClaimProvenRow {
  claimedText: string;
  provenItems: ProvenEvidenceItem[];
}

export function buildClaimProvenRows(
  claimFile: ClaimFile,
  report: ReportFile
): ClaimProvenRow[] {
  const byId = new Map<CheckId, CheckResult>(
    report.checks.map((c) => [c.id, c])
  );

  return claimFile.claims.map((claim) => {
    const provenItems: ProvenEvidenceItem[] = [];

    if (claim.kind === "metric") {
      const claimedText = `${claim.value} ${claim.name}`;
      const c6 = byId.get("C6");
      if (c6 && c6.status !== "skipped") {
        const recomputed = c6.details.recomputed;
        const correct = c6.details.correct;
        const total = c6.details.total;
        const valueStr =
          typeof recomputed === "number"
            ? typeof correct === "number" && typeof total === "number"
              ? `${recomputed} (${correct}/${total} on locked set)`
              : `${recomputed}`
            : c6.actual;
        provenItems.push({
          value: valueStr,
          checkId: "C6",
          status: c6.status,
        });
      }
      const c7 = byId.get("C7");
      if (c7 && c7.status !== "skipped") {
        const fileVal = c7.details.file_value;
        const valueStr =
          typeof fileVal === "number"
            ? `${fileVal} in metrics file`
            : c7.actual;
        provenItems.push({
          value: valueStr,
          checkId: "C7",
          status: c7.status,
        });
      }
      if (provenItems.length === 0) {
        const c8 = byId.get("C8");
        if (c8) {
          provenItems.push({
            value: c8.actual || c8.title,
            checkId: "C8",
            status: c8.status,
          });
        }
      }
      return { claimedText, provenItems };
    }

    const claimedText =
      claim.value === "all"
        ? "All tests pass"
        : `${claim.value} tests pass`;
    const c4 = byId.get("C4");
    if (c4 && c4.status !== "skipped") {
      const passed = c4.details.passed;
      const total = c4.details.total;
      const skipped = c4.details.skipped;
      let valueStr = c4.actual;
      if (typeof passed === "number" && typeof total === "number") {
        valueStr =
          typeof skipped === "number" && skipped > 0
            ? `${passed}/${total} passed (${skipped} skipped)`
            : `${passed}/${total} passed`;
      }
      provenItems.push({
        value: valueStr,
        checkId: "C4",
        status: c4.status,
      });
    }
    if (provenItems.length === 0) {
      const c8 = byId.get("C8");
      if (c8) {
        provenItems.push({
          value: c8.actual || c8.title,
          checkId: "C8",
          status: c8.status,
        });
      }
    }
    return { claimedText, provenItems };
  });
}
