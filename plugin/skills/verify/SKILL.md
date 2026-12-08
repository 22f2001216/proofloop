---
name: verify
description: Verify a ProofLoop run and attach an independent explanation from the read-only verifier subagent.
argument-hint: "[run-id]"
disable-model-invocation: true
allowed-tools: Bash(proofloop verify *) Bash(proofloop annotate *)
---

# Verify a ProofLoop run

1. Run `proofloop verify $ARGUMENTS` with Bash from the project root. The first output line is `<run_id>: <VERDICT>`. Keep both.
2. Start the `proofloop-verifier` subagent (Agent tool, `subagent_type: "proofloop:proofloop-verifier"`; if that name is not found, use `"proofloop-verifier"`). The prompt is only the run directory: `.proofloop/runs/<run_id>`. Don't add your own view of the run.
3. Pass its text through unchanged:
   ```
   proofloop annotate <run_id> <<'NARRATIVE'
   <subagent text, unchanged>
   NARRATIVE
   ```
4. If `annotate` exits 2 (bad or missing citation), send its error to the same subagent once, ask for a corrected text, and pipe that. If it fails again, stop and show the error.
5. Reply with the verdict exactly as step 1 printed it, then the narrative. The verdict comes from code: never soften, reword or override it.
