# Intermittent backend availability

Measured and verified December 21, 2026. The [preregistered protocol](../experiments/0010-intermittent-backend-protocol.md) defines the fault, balanced ordering, acceptance bounds and pre-matrix amendment.

## Result

All nine hosted cases passed injection fidelity, critical-client serviceability, expected workload state, authority, telemetry coverage and recorded cleanup assertions. Every case completed 48 successful critical transactions entirely inside the 35-second fault window, for 432/432 across the matrix. Critical successful-cycle p95 rose from 8.0–13.8ms in the healthy window to 196.4–225.5ms during intermittent suspension. The stimulus measurably increased transaction latency while preserving the tested operations.

Default and tuned Flux each issued 584 completed non-watch API requests starting inside the fault in every case. Each also issued 584 in its healthy observation. The fault-only control issued none during the fault because Flux was stopped. No retry amplification is demonstrated by these counts. Sampled APF in-queue gauges were zero; five-second samples cannot rule out transient queues or establish a saturation threshold. This profile supplies no evidence of incremental benefit from a new JANUS intervention.

## Execution and identity

Hosted run [50746156843](https://github.com/EdwinJdevops/janus/actions/runs/50746156843) executed commit `9e93ac9267e459a3417a9c7b8a12218eb0e10ae1`. Three fresh runner blocks each executed three treatments in the saved seeded schedule. Default/tuned/control occupied each position once across the blocks. Downloaded raw artifacts were independently analyzed and verified rather than relying solely on workflow status.

All nine cases used Kubernetes 1.37.0, etcd 3.7.0 and kustomize-controller 1.10.1 with the previously pinned binaries and CRDs. Producer hashes match across cases:

| Input | SHA256 |
| --- | --- |
| Harness scenario | `df138dc5dcf88530b14eca48c990d8d0a9d4bdf52b3d2a088087b7cb81551a95` |
| Runner | `8e23148b451d12dda5a1a471f472a921a91355c2737025fb7aa5b474b1213fe1` |
| Asynchronous pulse driver | `618e6e34fd40a908416a7448f6997333e7cc9776c4ce8ebe2c9ab755bbc9e834` |

The scenario hash alone does not identify the pulse module; keep all three hashes when comparing attempts. Subsequent wrapper bounds add a 360-second per-case timeout and a 180-second interruption-target watchdog. Those changes do not alter these measured producers or parameters.

## Balanced matrix

Latency values are empirical nearest-rank p95 for successful serial GET/update cycles that both started and finished inside the corresponding window. Request counts attribute the Flux identity and include server-side dry runs. They exclude watches and other identities.

| Block / position | Treatment | Critical successes / completed | Healthy p95 ms | Fault p95 ms | Flux fault requests | First revision-3 observation from fault entry, s |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1 / 1 | default | 48 / 48 | 9.6 | 225.5 | 584 | 5.39 |
| 1 / 2 | tuned | 48 / 48 | 13.3 | 202.2 | 584 | 5.37 |
| 1 / 3 | fault-only | 48 / 48 | 9.6 | 205.7 | 0 | N/A |
| 2 / 1 | tuned | 48 / 48 | 8.0 | 201.9 | 584 | 5.33 |
| 2 / 2 | fault-only | 48 / 48 | 8.1 | 204.7 | 0 | N/A |
| 2 / 3 | default | 48 / 48 | 8.1 | 203.4 | 584 | 5.34 |
| 3 / 1 | fault-only | 48 / 48 | 13.8 | 196.4 | 0 | N/A |
| 3 / 2 | default | 48 / 48 | 10.2 | 205.5 | 584 | 5.36 |
| 3 / 3 | tuned | 48 / 48 | 9.3 | 205.5 | 584 | 5.35 |

Source revision 3 was published successfully inside every fault window. Active treatments were observed at revision 3 during the fault, with approximately five-second polling resolution. The later post-fault observer duration is therefore not the time needed to converge the workload. Control workloads intentionally retained revision 2. Final snapshots contain all 32 expected ConfigMaps and eight expected applied Kustomization revisions; readiness follows the cumulative-observation definition in finding 0009.

The issued-signal pause fraction ranged from 25.019% to 25.027%; the longest pause was 250.618ms. The largest gap between successful critical completions, including window edges, was 0.978 seconds. Each case also completed a newly started critical cycle within fifteen seconds after the whole schedule ended. Pulse timestamps observe signal issuance, rather than independently measuring kernel execution state.

## Calibration failure and correction

The first local calibration is retained as an invalid injection. Its pause fraction was 41.03%, its longest pause 2.149 seconds, and only 15 of 22 completed in-fault critical cycles succeeded. The record callback performed file/stdout I/O on the suspension path, allowing logging delays to extend suspension. This attempt is excluded from treatment comparisons because it violated the preregistered injection bounds.

The corrected driver uses a bounded 512-observation queue and a separate recorder thread. The signal worker uses absolute timing and never waits for record I/O before resuming the backend. Slow-recorder, recorder-error, deadline and real-child tests exercise this boundary. The corrected local calibration passed with 44/44 in-fault successes, 25.067% pause fraction and a 254.504ms longest pause. Its 936.970ms critical p95 remains separate from hosted measurements; host interference and different execution conditions are not pooled away.

Local and hosted checks interrupted the fixture after observing its backend paused (state T) and runnable (state S). Each retained paired pulse records and complete child cleanup. The state observation occurs just before signaling the runner and cannot freeze subsequent scheduling. The seven hosted admission cases also passed their expected HTTP/persistence checks.

## Interpretation and remaining work

CPU counter differences span actual bracketing scrape times and include the harness's administrative metrics/state observers. APF gauge maxima are sampled values across labels, not aggregate queue totals or guaranteed peaks. Native tuning remains a bundle of APF, retry interval and concurrency settings. Three blocks cannot isolate those settings or establish general performance guarantees.

This is intermittent availability of a single etcd process, not a model of a particular storage device, network fault or production-scale workload. It establishes a serviceable degradation fixture and a reproducible negative result for retry amplification at this load. A new overload mechanism still requires an attributable workload/failure case that tuned native controls cannot handle, with operator-defined recovery objectives and independent evaluation. Full pinned retry-path/source audits and production-surface security/dependency/provenance work remain open.

Compact analysis, verification and both calibration outcomes are checked into `experiments/admission-contract/evidence/2026-12-21`. The curated raw archive preserves analyzer/verifier inputs, pulse events, telemetry, saved schedules, outcomes and interruption/admission records. No formal source scan of this new profile is represented by the historical security-scan result.
