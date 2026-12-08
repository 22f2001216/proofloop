---
name: proofloop
description: Protocol for experiments, evals and test runs whose results you will report. Use whenever you are about to train or evaluate a model, run a test suite to prove a fix, or state a metric or pass count in your final summary.
---

# ProofLoop protocol

Your results will be checked against locked evidence. Follow these steps in order.

1. **Lock first.** Before editing any file or running anything, call `proofloop_lock` with the hypothesis, the success criteria, and the eval data or test files. Keep the `run_id` it returns.
2. **Never edit locked files.** Eval data and locked tests are read-only for this run. If one is wrong, stop and tell the user. Don't drop rows, skip tests, or weaken asserts.
3. **Run through ProofLoop.** Run every eval or test command with `proofloop_run(run_id, argv)`, not the plain shell. Results that don't come from `proofloop_run` don't count.
4. **Report what the evidence says.** Copy metrics from the files the run wrote, not from memory or estimates. If you missed the target, say so.
5. **Submit the claim.** Call `proofloop_submit_claim(run_id, summary)` with the exact final summary you will give the user, word for word.
6. **Check status.** Call `proofloop_status(run_id)` and include its verdict in your reply. If it is not `VERIFIED`, give the failed check titles. Don't argue with the verdict.
