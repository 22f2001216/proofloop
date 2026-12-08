import type { CheckStatus, Verdict } from "../types";

export function VerdictMark({ verdict }: { verdict: Verdict | null }) {
  if (verdict === "VERIFIED") {
    return (
      <svg
        aria-hidden="true"
        viewBox="0 0 14 14"
        className="h-3.5 w-3.5 shrink-0"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.75"
      >
        <path d="M2.5 7.5 5.5 10.5 11.5 3.5" />
      </svg>
    );
  }
  if (verdict === "WARNING") {
    return (
      <svg
        aria-hidden="true"
        viewBox="0 0 14 14"
        className="h-3.5 w-3.5 shrink-0"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
      >
        <path d="M7 2 12.5 11.5H1.5Z" />
        <path d="M7 5.5v3" />
        <circle cx="7" cy="10" r="0.5" fill="currentColor" stroke="none" />
      </svg>
    );
  }
  if (verdict === "EVIDENCE MISMATCH") {
    return (
      <svg
        aria-hidden="true"
        viewBox="0 0 14 14"
        className="h-3.5 w-3.5 shrink-0"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.75"
      >
        <path d="M3 3 11 11M11 3 3 11" />
      </svg>
    );
  }
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 14 14"
      className="h-3.5 w-3.5 shrink-0"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
    >
      <path d="M3 7h8" />
    </svg>
  );
}

export function CheckStatusMark({ status }: { status: CheckStatus }) {
  if (status === "pass") return <VerdictMark verdict="VERIFIED" />;
  if (status === "warn") return <VerdictMark verdict="WARNING" />;
  if (status === "fail") return <VerdictMark verdict="EVIDENCE MISMATCH" />;
  return <VerdictMark verdict={null} />;
}
