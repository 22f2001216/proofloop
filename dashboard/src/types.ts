export type Verdict = "VERIFIED" | "WARNING" | "EVIDENCE MISMATCH";
export type RunKind = "ml" | "tests";
export type CheckStatus = "pass" | "warn" | "fail" | "skipped";
export type CheckId = "C1" | "C2" | "C3" | "C4" | "C5" | "C6" | "C7" | "C8";
export type LockedFileRole = "test" | "eval" | "code" | "other";

export interface VerdictCounts {
  pass: number;
  warn: number;
  fail: number;
  skipped: number;
}

export interface RunIndexEntry {
  run_id: string;
  kind: RunKind;
  created_at: string;
  hypothesis: string;
  verdict: Verdict | null;
  headline_claim: string | null;
  counts: VerdictCounts | null;
}

export interface RunsIndex {
  schema_version: number;
  generated_at: string;
  runs: RunIndexEntry[];
}

export interface SuccessCriterion {
  metric: string;
  op: ">=" | ">" | "<=" | "<" | "==";
  value: number | string;
}

export interface MlLockConfig {
  eval_csv: string;
  id_column: string;
  label_column: string;
  predictions_path: string;
  prediction_column: string;
  metrics_path: string;
  metric: string;
  row_count: number;
  ids_sha256: string;
}

export interface TestsLockConfig {
  paths: string[];
  collected_count: number;
  collected_ids: string[];
  junit_path: string;
}

export interface LockFile {
  schema_version: number;
  run_id: string;
  created_at: string;
  kind: RunKind;
  hypothesis: string;
  success_criteria: SuccessCriterion[];
  locked_files: Record<string, { sha256: string; role: LockedFileRole }>;
  ml: MlLockConfig | null;
  tests: TestsLockConfig | null;
  git_head: string | null;
  ledger_head: string;
}

export interface ClaimItem {
  kind: "metric" | "tests_pass";
  name: string;
  value: number | "all";
  span: [number, number] | null;
  origin: "regex" | "agent";
}

export interface ClaimFile {
  schema_version: number;
  run_id: string;
  submitted_at: string;
  source: string;
  summary: string;
  claims: ClaimItem[];
}

export interface CheckEvidence {
  file: string | null;
  line: number | null;
  ledger_seq: number | null;
  note: string;
}

export interface CheckDetails {
  problems?: string[];
  changed?: string[];
  diff?: string;
  total?: number;
  passed?: number;
  failed?: number;
  skipped?: number;
  locked_count?: number;
  claimed?: number | string;
  dropped_ids?: string[];
  extra_ids?: string[];
  duplicate_ids?: string[];
  recomputed?: number;
  correct?: number;
  missing_counted_wrong?: number;
  file_value?: number;
  unsupported?: unknown[];
  [key: string]: unknown;
}

export interface CheckResult {
  id: CheckId;
  name: string;
  status: CheckStatus;
  title: string;
  expected: string;
  actual: string;
  evidence: CheckEvidence[];
  details: CheckDetails;
}

export interface TimelineEvent {
  seq: number;
  ts: string;
  run_id: string | null;
  source: string;
  event: string;
  payload: Record<string, unknown>;
  hash: string;
}

export interface Narrative {
  text: string;
  author: string;
  annotated_at: string;
  cites: string[];
}

export interface ReportFile {
  schema_version: number;
  run_id: string;
  generated_at: string;
  verdict: Verdict;
  counts: VerdictCounts;
  ledger: {
    ok: boolean;
    length: number;
    first_bad_seq: number | null;
  };
  checks: CheckResult[];
  timeline: TimelineEvent[];
  narrative: Narrative | null;
}

export interface RunDetailData {
  report: ReportFile;
  claim: ClaimFile;
  lock: LockFile;
}
