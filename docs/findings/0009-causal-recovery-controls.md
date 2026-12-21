# Fault-only control and recovery-critical client

Recorded December 20, 2026. Experiments executed December 1, 2026, as recorded by retained timeline timestamps. Analysis and retained-file verification were refreshed December 18. This report does not represent a new December 20 execution.

## Protocol and evidence

Each repetition compares a 35-second etcd process pause under fault-only, default Flux and tuned native controls. Fault-only stops Flux after healthy revision 2, then publishes revision 3 without reconciliation. Active treatments retain Flux and require revision 3 recovery. The separate recovery client performs serial GET/update cycles against one ConfigMap using a scoped service-account identity. It is not APF-exempt. Its recovery measure is the first successful cycle started after backend resume and completed within the fixed 15-second observation window.

Local runs use Kubernetes 1.37.0, etcd 3.7.0 and Flux kustomize-controller 1.10.1. All twelve retained cases record scenario SHA-256 `9259c436b8b58569b2d32943d321d87173071f4fcf22097e92c4f63563281a44` and controller binary SHA-256 `8065052997318646e734597f5c760b436480ff2f5611e1aaeecd7bb4f5769dba`. Runtime and CRD hashes are retained in each run's metadata and treatment records.

Analysis inputs are the nine `causal-matched-*` directories and the three treatment directories downloaded from hosted run [46673522263](https://github.com/EdwinJdevops/janus/actions/runs/46673522263). Local workspace outputs `causal-comparison-2026-12-18.json`, `ci-causal-comparison-2026-12-18.json` and `causal-verification-2026-12-18.json` contain the machine-readable analysis and assertions. Reproduce the assertions with `experiments/admission-contract/verify_causal_evidence.py` against retained run directories.

## Local results

Seconds are rounded to three decimals. Request counts concern completed non-watch API requests attributed to the Flux identity. Started and overlapping counts use distinct phase accounting and must not be added together.

| Repetition | Treatment | Critical first success after resume (s) | Workload convergence after resume (s) | Flux requests started during pause | Flux requests overlapping pause |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | fault-only | 0.862 | N/A | 0 | 0 |
| 1 | default | 2.856 | 16.431 | 4 | 4 |
| 1 | tuned | 0.863 | 32.417 | 0 | 1 |
| 2 | fault-only | 0.417 | N/A | 0 | 0 |
| 2 | default | 0.890 | 14.242 | 7 | 8 |
| 2 | tuned | 0.680 | 3.661 | 1 | 2 |
| 3 | fault-only | 0.143 | N/A | 0 | 0 |
| 3 | default | 1.060 | 15.015 | 6 | 10 |
| 3 | tuned | 0.563 | 4.709 | 2 | 3 |

Median critical recovery is 0.417 seconds for fault-only, 1.060 for default and 0.680 for tuned. Median workload convergence is 15.015 seconds for default and 4.709 for tuned. Tuned convergence ranges from 3.661 to 32.417 seconds. Three repetitions in fixed treatment order cannot establish a dependable speedup or isolate scheduling effects.

## Hosted repetition

The clean hosted runner supplied an independent functional repetition. Its timings are reported separately from the local sample.

| Treatment | Critical first success after resume (s) | Workload convergence after resume (s) | Flux requests started during pause | Flux requests overlapping pause |
| --- | ---: | ---: | ---: | ---: |
| fault-only | 0.981 | N/A | 0 | 0 |
| default | 0.971 | 11.134 | 8 | 8 |
| tuned | 1.001 | 31.220 | 2 | 2 |

Hosted evidence also contains seven admission contract cases with expected HTTP statuses and persistence results, plus an interruption teardown record. The interruption case resumes immediately after fault entry; it tests teardown, not a full fault-duration performance case.

## Authority, correctness and accounting limits

All twelve causal cases retain exactly one backend resume event, an approximately 35-second pause and `processes_stopped=true`. These are recorded cleanup assertions rather than independent observation of historical process liveness. Authority probes return 200 for the named recovery ConfigMap, 403 for listing workload ConfigMaps and 403 for listing validating webhook configurations. These probes demonstrate the tested boundaries, not exhaustive authorization coverage.

Recovered snapshots contain the exact 32 expected workload ConfigMap names at revision 2 for fault-only or revision 3 for active Flux. All eight expected Kustomizations retain the corresponding last-applied revision. Fault-only leaves revision 3 pending by design, so its workload convergence is explicitly inapplicable.

The fixture observes Ready=True for each Kustomization at the expected revision across polling iterations, then checks current last-applied revisions. It does not require simultaneous Ready=True in the final snapshot. Local repetition 1 tuned has seven of eight Ready=True in that snapshot; app-5 is reconciling again with Ready=Unknown and revision 3 already applied. Other final snapshots have eight Ready=True. Snapshot readiness and previously observed readiness must remain separate claims.

No successful critical cycle began and finished entirely inside the backend pause in any of the twelve cases. Analyzer phase success counts group cycles by their start time, so a cycle started during the pause and completed after resume can appear as a fault-phase success. This is not write availability while etcd is stopped. Cycle latency includes GET and update operations and client timeout behavior. Successful-cycle latency and all-cycle latency are separate fields.

API request counts exclude watches and other identities and use retained ResponseComplete audit events. They are not total server load. A zero started count can coexist with an overlapping in-flight request. Neither low counts under complete backend suspension nor this small timing sample establish causal retry amplification or benefit from a JANUS intervention.

## Lifecycle-hardened source verification

The hardened producer has scenario SHA256 `c04e34d1dade5f0d81bd6918e64e6ca3fa071c9fb4ba0b805780fee6e96fda3c`, distinct from the historical measured source above. Hosted run [50686641666](https://github.com/EdwinJdevops/janus/actions/runs/50686641666) on commit `e25643a75fb0aa0b8718f5fa5c56f09c329f8785` passed pinned preparation, all seven admission cases, three causal treatments and interruption teardown. Downloaded artifacts passed the retained-evidence verifier on December 21. Five Python unit tests, syntax checks, shell checks and Go race tests passed through the integrity workflow.

Three additional local functional cases passed, including the tuned retry, and local interruption resumed the backend exactly once with all children stopped. The first local tuned attempt failed with an etcd fatal ENOSPC write and a recovery-start metrics connection refusal. Its cleanup record reports all children stopped. The host's `/tmp` is a 1.5GiB tmpfs; the successful retry used disk-backed `TMPDIR` under `/var/tmp` and a fresh output directory. Other local jobs were active, so these functional checks are not pooled with the historical performance sample. The failed attempt remains retained and is explicitly excluded from performance comparisons.

The release evidence directory `2026-12-20` contains local and hosted functional assertions, interruption checks and the failed-attempt summary. The historical curated raw archive contains twelve cases, per-file checksums and the analyzer/verifier inputs; extraction and reanalysis were verified before publication.

## Remaining causal and delivery gates

1. Exercise controlled partial degradation where the recovery client can remain serviceable, with resource/queue measurements, randomized treatment order and enough repetitions to distinguish noise from effects.
2. Compare default and tuned native controls under an operator-agreed workload and recovery objective. Preserve recovery-critical availability, convergence delay and operational burden as separate outcomes.
3. Test concurrent user edits, ownership conflicts, controller restart and exact desired-state correctness. Current revision/count assertions do not cover those conditions.
4. Require demonstrated incremental benefit before selecting and implementing a JANUS intervention. Then test its deployment, authority, missing/stale telemetry, rollback, restart and compatibility boundaries.
5. Complete current-code security review, resolve container-image provenance separately from verified signatures/source provenance, and obtain an independently owned nonproduction operator evaluation.

The implemented deliverable is a reproducible experimental toolkit. These results support its tested contracts and native-control comparisons. They do not certify a production controller, a production recovery SLO or foundation acceptance.
