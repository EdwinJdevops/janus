# Retained causal comparison

These files analyze experiments recorded on December 1, 2026. Analysis and independent retained-file assertions were refreshed December 18. The accompanying report was written December 20. They are historical measurements from scenario SHA256 `9259c436b8b58569b2d32943d321d87173071f4fcf22097e92c4f63563281a44`, before later lifecycle hardening.

- `local-comparison.json` contains three fixed-order repetitions of fault-only/default/tuned.
- `hosted-comparison.json` contains the separate repetition from GitHub Actions run 46673522263.
- `retained-verification.json` verifies all twelve cases against saved raw snapshots, timelines, critical-client observations and authority checks.

See [finding 0009](../../../../../docs/findings/0009-causal-recovery-controls.md) for phase accounting, snapshot-readiness limits and interpretation. `workload_convergence_seconds` is an observed upper bound through polling and the critical-client recovery check. Successful critical cycles grouped by start time during the fault may finish after resume. No successful cycle began and finished entirely during the backend pause.

These compact files cannot recreate raw audit events. Retained raw evidence is preserved separately in the originating workspace; hosted artifacts originally had seven-day retention. Fresh execution is available through the pinned preparation scripts and manual integration workflow.
