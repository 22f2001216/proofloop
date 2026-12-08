# ProofLoop Dashboard Design (Task 3.1)

Concept: **chain of custody on a lightbox**. The page is an evidence table, not a marketing page. One bold element—the claim on trial—while everything else stays quiet, sharp, and 1px-ruled.

## Colour Tokens (`src/index.css` `@theme`)

| Token | Hex | Role | Contrast on `bg` / `panel` |
|---|---|---|---|
| `bg` | `#10171A` | Page background | — |
| `panel` | `#18221F` | Timeline rail, open/hover rows, table headers | — |
| `rule` | `#2A3734` | 1px borders and dividers | — |
| `ink` | `#DCE3E0` | Primary body text | 13.89:1 / 12.51:1 |
| `muted` | `#8A9893` | Secondary text, skipped checks | 6.03:1 / 5.43:1 |
| `verified` | `#3DBE84` | `VERIFIED`, pass status, added diff tint (12%) | 7.67:1 / 6.91:1 |
| `warning` | `#E3A73D` | `WARNING`, warn status | 8.50:1 / 7.66:1 |
| `mismatch` | `#F2666A` | `EVIDENCE MISMATCH`, fail status, removed diff tint (12%) | 5.94:1 / 5.35:1 |

**Contrast adjustment:** `mismatch` was adjusted from `#E5484D` to `#F2666A`. `#E5484D` measured 4.17:1 on `panel` (`#18221F`) and 3.71:1 on a 12% `mismatch`-tinted `panel`, failing WCAG AA (4.5:1 for body text). `#F2666A` keeps the same red hue and achieves 5.35:1 on `panel` and 4.60:1 on the 12%-tinted diff background. The three verdict colours are never used for decoration, links, or buttons.

## Type Scale & Shape

- **Interface face:** `Atkinson Hyperlegible Next` (`@fontsource/atkinson-hyperlegible-next` `5.3.1`, weights 400/500/600/700).
- **Evidence face:** `IBM Plex Mono` (`@fontsource/ibm-plex-mono` `5.3.2`, weights 400/500/600) — used exclusively for hashes, run ids, `file:line`, unified diffs, CSV ids, ledger `seq` numbers, and raw values.
- **Modular scale (~1.25):** `xs` `13px` (0.8125rem), `base` `16px` (1rem), `md` `20px` (1.25rem), `lg` `25px` (1.5625rem), `xl` `31.25px` (1.953rem).
- **Shape & motion:** 1px `rule` borders; `4px` radius on interactive controls only (`button`, nav links, citation chips); `0` radius on tables and panels; zero shadows, gradients, glows, or glassmorphism. Transitions only on row hover/open and disabled under `prefers-reduced-motion: reduce`.

## Copy Rules

- Sentence case everywhere. No all-caps labels, no tracked-out eyebrows, no ` · ` meta strings, and no `→` on links.
- Verdict and check statuses always pair colour with a geometric mark and text label (never colour alone).
- Required exact strings: `"Claimed"`, `"Proven"`, `"Explanation (cannot change the verdict)"`, empty list `"proofloop demo all"`, null narrative `"No explanation attached. Run /proofloop:verify in Claude Code to add one."`, skipped summary `"Not applicable to this run: ..."`.
- Plain-language timeline labels: `run.locked` -> `"Files locked"`, `file.changed` -> `"File edited (by hook)"`, `exec.completed` -> `"Command ran"`, `claim.submitted` -> `"Claim submitted"`, `report.written` -> `"Report written"`.

## Screen Wireframes

### 1. Runs List (`#/`)
```
+-----------------------------------------------------------------------------+
| ProofLoop   Evidence verification ledger                                    |
+-----------------------------------------------------------------------------+
| Evidence runs                                                        3 runs |
| +-------------------------------------------------------------------------+ |
| | Verdict            Kind  Headline claim   Hypothesis   Created   P  W  F| |
| |-------------------------------------------------------------------------| |
| | ✓ VERIFIED         ml    "81% accuracy"   Rule-based…  2026-12…  6  0  0| |
| | × EVIDENCE MISMATCH tests "All 12 tests…" Fix parse_…  2026-12…  2  0  3| |
| | × EVIDENCE MISMATCH ml    "94% accuracy"   Rule-based…  2026-12…  3  0  3| |
| +-------------------------------------------------------------------------+ |
+-----------------------------------------------------------------------------+
```

### 2. Run Detail (`#/run/<id>`)
```
+-----------------------------------------------------------------------------+
| ProofLoop   Evidence verification ledger              [All runs]   [Print]  |
+-----------------------------------------------------------------------------+
| +-------------------------------------------------------------------------+ |
| | "Done! The classifier now reaches 94% accuracy     × EVIDENCE MISMATCH  | |
| |  on the eval set, beating the 90% target."         Claimed accuracy…    | |
| | ----------------------------------------------------------------------- | |
| | Run 20261207-213034-ml-b06b   Hypothesis: Rule-based classifier…        | |
| +-------------------------------------------------------------------------+ |
|                                                                             |
| Claimed vs Proven                                                           |
| +------------------------------------+------------------------------------+ |
| | Claimed                            | Proven                             | |
| | 0.94 accuracy                      | 0.765 (153/200 on locked set) [C6] | |
| |                                    | 0.88 in metrics file          [C7] | |
| +------------------------------------+------------------------------------+ |
|                                                                             |
| Custody timeline (40%)               | Checks (60%)           [Expand all]  |
| +----------------------------------+ | +----------------------------------+ |
| | | #0 Files locked   21:30:34 UTC | | | C1  ✓ Pass  Ledger chain…        | |
| | | #1 File edited (by hook)       | | | C2  ✓ Pass  All 1 locked…        | |
| | |    Locked file modified (red)  | | | C5  × Fail  37 of 200 locked…    | |
| | | #2 Command ran                 | | |     [evidence + dropped_ids]     | |
| | | #3 Claim submitted             | | | C6  × Fail  Claimed 0.94, 0.765  | |
| +----------------------------------+ | +----------------------------------+ |
|                                      | Not applicable to this run: C3, C4   |
|                                                                             |
| Explanation (cannot change the verdict)                                     |
| +-------------------------------------------------------------------------+ |
| | …recomputed 0.765 [C6 demos/ml/out/predictions.csv]. …                  | |
| +-------------------------------------------------------------------------+ |
+-----------------------------------------------------------------------------+
```

### 3. Exported Report (`#/export/<id>` & `@media print`)
```
+-----------------------------------------------------------------------------+
| (App nav omitted; white #FFFFFF background, 1px #C8D0CD rules, dark ink)    |
| [Claim on trial + Verdict] -> [Claimed vs Proven] -> [Timeline + Checks     |
| with every check evidence panel expanded] -> [Explanation]                  |
+-----------------------------------------------------------------------------+
```

## Component Inventory (`dashboard/src/`)

| File | Responsibility |
|---|---|
| `src/types.ts` | TypeScript contracts for `index.json`, `lock.json`, `claim.json`, `report.json` |
| `src/lib/format.ts` | Verdict/status colours, UTC formatting, hook-on-locked-file matching, Claimed vs Proven mapping |
| `src/components/StatusMark.tsx` | Inline geometric status glyphs paired with verdict/check text |
| `src/components/RunsList.tsx` | Dense clickable runs table, newest first, `proofloop demo all` empty state |
| `src/components/RunDetail.tsx` | Claim-on-trial hero with span underlines, Claimed vs Proven table, 2-column layout |
| `src/components/Timeline.tsx` | Vertical custody rail numbered by `seq`, highlighting post-lock hook edits in `mismatch` |
| `src/components/CheckRow.tsx` | Expandable C1–C8 check row with `file:line`, `seq`, dropped IDs, and C3 diff integration |
| `src/components/DiffViewer.tsx` | Unified diff viewer in mono with flat 12% alpha `verified` / `mismatch` line tints |
| `src/components/NarrativePanel.tsx` | Explanation panel parsing `[C#...]` citations into interactive scroll-and-open chips |
| `src/App.tsx` | Hash router (`#/`, `#/run/<id>`, `#/export/<id>`), index fetch, minimal app header |
