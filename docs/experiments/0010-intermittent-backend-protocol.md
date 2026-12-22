# Intermittent backend availability protocol

Preregistered December 21, 2026, before collecting this profile's measurements.

## Question and limits

Does a bounded intermittent etcd suspension leave recovery-client operations serviceable, and how do native default and tuned Flux controls affect the observed transactions, request overlap, queues and convergence? This is intermittent backend availability on one disposable process. It does not simulate a particular disk, network or CPU fault and does not implement a JANUS intervention.

Use the existing pinned Kubernetes 1.37.0, etcd 3.7.0 and Flux kustomize-controller 1.10.1 assets. Keep eight Kustomizations, 32 ConfigMaps and the same bundled native tuning. Use a fresh backend and output directory for every case. Record host conditions, source hashes and all unsuccessful attempts. Use disk-backed temporary storage with at least 1GiB free; do not run Go builds concurrently with the measured matrix.

## Treatments and scheduling

The three treatments are fault-only, default Flux and tuned native controls. Fault-only stops Flux after healthy revision 2. Other treatments retain Flux. The fault begins before publishing revision 3, so publication is itself exposed to the fault. Record successful publication and verify its timestamp falls inside the fault window. Fault-only retains revision 2; active treatments require revision 3.

Inject a 35-second schedule of 250ms SIGSTOP periods, one per nominal second, followed by runnable time. Signal only the owned etcd child. A separate deadline watchdog stops future pauses and resumes the child independently of the main experiment thread. Stop state must be checked under the same lock used to deliver SIGSTOP. Record separate pulse pause/resume events, actual wall/monotonic timestamps and schedule slip. Those timestamps measure signal issuance rather than exact kernel scheduling state. Pulse events are distinct from the whole fault window.

The scoped critical client uses a 0.73-second minimum serial cycle spacing in every treatment of this profile, with the existing two-second per-request timeout. This avoids equal one-second probe/fault periods; it remains a serial transaction probe whose throughput decreases when calls take longer. Preserve timestamps and report how many cycles overlap a pause. The webhook continues allowing writes.

For the measured local matrix use three repetitions with a seeded shuffle of treatments followed by shuffled cyclic rotations, seed 20261221. Every treatment occupies each position once. Save the schedule before execution. Do not reorder or change fault severity after seeing results. This is exploratory and too small to establish general performance guarantees.

Pre-matrix amendment, December 21: the initial local calibration had invalid injection fidelity (41% observed pause fraction and pauses above one second), so it is excluded from treatment comparisons. Logging was on the suspension path; a bounded queue now separates signal scheduling from record I/O, with a slow-recorder regression check. Keep its failed raw evidence and producer hash. A fresh calibration uses the unchanged 250ms/one-second settings and unchanged acceptance bounds. To reduce interference from unrelated local jobs, the planned nine-case measured matrix may execute as three hosted blocks, each running its three treatments on the same fresh runner in the saved balanced order. Host/block effects remain a limitation; do not pool this matrix with local calibration timings. Capture the exact commit and block identity.

## Measurements and acceptance

Retain the existing audit, object, authority and cleanup evidence. Sample selected API-server/etcd metrics approximately every five seconds during the fault, plus bracketing samples. Include CPU counters, resident memory, APF current queue/executing gauges, pending proposals and backend-commit histogram sum/count. Retain scrape start/end times and errors. Sampling can miss transient queue peaks and creates its own small administrative workload. Counter deltas use actual sample times, not an assumed exact 35-second interval.

The same five-second loop also polls the expected workload state in every treatment. Record the first observation of active revision 3 during the fault separately from the post-fault recovery check. This is polling resolution, not the exact moment of convergence. Fault-only polls revision 2 and makes no revision-3 convergence claim.

Functional calibration requires at least 20 critical cycles both started and finished within the fault window, at least 80% successful among those completed cycles, and no gap longer than five seconds between successful completions including fault-window edges. Report incomplete/cross-boundary cycles separately. Also require a successful newly started cycle within fifteen seconds after the whole fault ends, exact expected workload state, authority probes and complete teardown. These bounds are fixture calibration criteria, not operator SLOs or evidence of product benefit.

Measure pulse count, aggregate pause duration, effective pause fraction and slip. Reject a case as an invalid injection if any pause exceeds one second, total pause fraction is outside 20–35%, or source publication is outside the fault window. Report the reason without removing its evidence. Test interruption during a paused phase and during a runnable phase.

Report successful/all-cycle latency, success rate, attempts, longest success gap, Flux request starts/overlap and observed convergence separately. Compare healthy and fault-phase latency before claiming the stimulus produced degradation. A harmless stimulus or absence of incremental native-control differences is a valid negative result. Do not increase severity within the preregistered matrix to manufacture a difference.
