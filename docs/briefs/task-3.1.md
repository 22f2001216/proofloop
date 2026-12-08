# Task 3.1 brief: dashboard design pass

Read first: `docs/design.md`, `docs/schema.md` sections 5 (report.json) and 6 (index.json), `docs/plan.md` Phase 3, everything in `dashboard/` except node_modules, and the fixtures in `dashboard/public/runs/` (3 real demo runs plus index.json; don't edit them).

The goal is to settle the look and build the three screens as a working static mock fed by the fixtures, so Task 3.2 can add behaviour on top instead of starting over. This is not throwaway work.

## Rules
- Touch only `dashboard/` (except `public/runs/`) and create `docs/dashboard-design.md`. Python code, plugin files and tests are off limits.
- Before adding any npm package, look up its exact name and current version on npmjs.com; don't guess. Allowed additions: self-hosted font packages (e.g. `@fontsource/...`) only. No UI kits, no icon packs, no chart libraries.
- `npm run build` must succeed. LF line endings.

## Design direction (decided; follow it)
Concept: chain of custody on a lightbox. The page is an evidence table, not a marketing page. One bold element, the claim on trial (below); everything else quiet and disciplined.

Colour tokens (Tailwind v4 `@theme` in `src/index.css`, named by role):
| token | hex | use |
|---|---|---|
| `bg` | `#10171A` | page |
| `panel` | `#18221F` | raised areas (timeline rail, check rows on hover/open) |
| `rule` | `#2A3734` | 1px borders and dividers |
| `ink` | `#DCE3E0` | body text |
| `muted` | `#8A9893` | secondary text |
| `verified` | `#3DBE84` | VERIFIED, pass |
| `warning` | `#E3A73D` | WARNING, warn |
| `mismatch` | `#E5484D` | EVIDENCE MISMATCH, fail |
`skipped` uses `muted`. The three verdict colours are reserved for verdicts and statuses: never use them for decoration, links or buttons. Check every text/background pair against WCAG AA (4.5:1 for body) and adjust a hex slightly if needed, noting the change in the design doc.

Type: **Atkinson Hyperlegible Next** for all interface text, **IBM Plex Mono** only for evidence (hashes, run ids, file:line, diffs, CSV ids, ledger seq numbers, raw values). Both self-hosted (fontsource or equivalent; verify the package names). A clear modular scale (about 1.25), 4 or 5 steps. Sentence case everywhere. No all-caps labels, no tracked-out eyebrows, no ` · ` meta strings, no `→` on links.

Shape: 1px `rule` borders; radius 4px on interactive controls only, 0 on tables and panels. No shadows, no gradients, no glows, no glassmorphism. Motion: only in response to actions (expanding a check, opening evidence) and respecting `prefers-reduced-motion`.

## The three screens
Use the fixture data throughout. All copy is plain and written for an engineer reviewing an agent's work. Include these exact strings where relevant: "Explanation (cannot change the verdict)", "Claimed", "Proven".

1. **Runs list** (`#/`): a dense table with one row per run, newest first: verdict status (colour plus text, never colour alone), kind, the headline claim in quotes, hypothesis (truncated), created time, and pass/warn/fail counts. The whole row is the link to the detail view. The empty state says what to run: `proofloop demo all`.

2. **Run detail** (`#/run/<id>`), top to bottom:
   - **The claim on trial (the bold element):** the agent's full summary quoted large in the interface face. The substring at each claim's `span` gets a 2px underline in the claim's outcome colour. Next to it is the verdict, large, in its colour, with a one-line reason: the title of the first failed (or warned) check. Run id and hypothesis go below in small muted text, the run id in mono.
   - **Claimed vs Proven:** a two-column table with one row per claim. Claimed holds the agent's value; Proven holds the value recomputed from evidence (C6 `recomputed`, C4 `passed`/`total`, C7 `file_value`) and the check id that proves it.
   - **Body, two columns on desktop (one on mobile):**
     - Left, about 40%: the **custody timeline** from `report.timeline`, a vertical rail numbered by ledger `seq` (a real sequence, so numbers are fine). Each event gets a plain-language label: run.locked "Files locked", file.changed "File edited (by hook)", exec.completed "Command ran", claim.submitted "Claim submitted", report.written "Report written". Hook-sourced edits to locked files after the lock are marked in `mismatch`.
     - Right, about 60%: the **check list** C1 to C8. Each row shows status, title, expected vs actual, and expands to evidence: file:line in mono, the note, and the ledger seq. A C3 row with `details.diff` expands to a **diff viewer** with mono text and added/removed lines tinted (use the verdict hues at about 12% alpha as a flat background, not gradients). Skipped checks are collapsed into one muted line at the bottom: "Not applicable to this run: C5, C6, C7".
   - **Narrative panel**, titled "Explanation (cannot change the verdict)". It shows `narrative.text` with each `[C#...]` citation rendered as a mono chip that scrolls to and opens that check. When the narrative is null: "No explanation attached. Run /proofloop:verify in Claude Code to add one."

3. **Exported report:** the same run detail without the app nav. Design for it now: a printable layout where every check is expanded and the interface still reads in print (`@media print`: white background, keep the verdict colours as text colour, no dark fills). Task 3.3 will produce the actual export.

Data: `fetch('runs/index.json')` and `fetch('runs/<id>/report.json')` / `claim.json` / `lock.json` (relative URLs). Use hash routing, with no router library: `#/` and `#/run/<id>`. Type the JSON shapes in a `src/types.ts` from schema.md, and check them against the real fixture files where the two differ.

## Deliverables
1. `docs/dashboard-design.md`: the token table (with any contrast adjustments), type scale, an ASCII wireframe of each screen, copy rules, and component inventory. Keep it under 150 lines.
2. `dashboard/src/index.css` with the `@theme` tokens and font imports. `src/types.ts`, and components under `src/` for the list, detail, timeline, check row, diff viewer and narrative. Keep them small and readable.
3. Screenshots if you can produce them: build, run `npx vite preview`, then capture the runs list, the ml_sabotage detail and the test_tamper detail (with the C3 diff open) at 1440 wide, plus the ml_sabotage detail at 390 wide. Save them to `docs/design/*.png`. If you have no browser or screenshot tool, say so; don't fake them.

## Done means
`npm run build` passes, and opening the preview shows all three runs in the list. The sabotage detail shows the 0.94 underlined in red with Proven 0.765, the tamper detail shows the C3 diff, and the honest detail is green. Report which fonts and package versions you used and any contrast adjustments.
