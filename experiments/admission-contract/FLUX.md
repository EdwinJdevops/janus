# Flux native-control comparison

Runs the actual Flux kustomize-controller v1.10.1 binary against the disposable API-server fixture. A local HTTP server supplies deterministic, versioned source archives through a synthetic GitRepository status. The source-controller and a Git hosting service are outside this experiment.

Eight Kustomizations each manage four ConfigMaps. Every run performs an initial convergence, a revision update during a 35-second healthy observation, and another equivalent revision update during a 35-second admission-denial window. The webhook rejects only ConfigMap CREATE/UPDATE admission in `janus-workload`. After rejection ends, all ConfigMap data and applied revisions must match the final revision. Each Kustomization must have been observed Ready at that revision. Periodic reconciliation may transiently change conditions afterward.

| Setting | Native defaults treatment | Native tuned treatment |
| --- | --- | --- |
| Kustomization interval, chosen for this experiment | 10s | 10s |
| Retry interval | Inherits 10s interval | Explicit 30s |
| Concurrent reconciliations | 4, controller default | 1 |
| Concurrent server-side apply | 4, controller default | 4, controller default |
| APF | Bootstrap defaults | Dedicated service-account FlowSchema, Limited level, five nominal shares, zero lending, 16 queues, hand size four, queue length 16 |

The defaults treatment uses native controller defaults with an experiment-selected workload interval. It does not represent every Flux installation's configuration. The tuned treatment bundles several changes, so the experiment cannot isolate their individual effects. The original admission comparison had no competing API workload. The causal profile adds a low-rate recovery client; APF saturation and protection under partial degradation remain untested.

## Assets

On Linux amd64 with an accessible Docker daemon, prepare all pinned assets with `bash experiments/admission-contract/prepare-assets.sh /absolute/path/to/assets`. This downloads public inputs and extracts the controller from a temporary container without starting it. The command requires curl, tar, sha256sum and Docker. It does not start the Docker service or change existing containers. Use `/absolute/path/to/assets/envtest/controller-tools/envtest` and `/absolute/path/to/assets/flux` as the two runner asset arguments.

Use Kubernetes 1.37.0 envtest assets for this Flux comparison. Flux's documented support window begins at Kubernetes 1.35. The existing Kubernetes 1.34 admission-contract tests remain valid for that protocol experiment. Exploratory Flux runs against 1.34 are excluded from the supported baseline comparison.

Download `envtest-v1.37.0-linux-amd64.tar.gz` from the `kubernetes-sigs/controller-tools` GitHub release `envtest-v1.37.0`. Verify archive SHA256 `f03faedfc68d2a78cee5cb02618bb44e7f67044f4c5fc957f72d3307fda61a9c` before extraction. Prepare a separate Flux asset directory containing the controller executable and the five CRD files below.

The executed controller image is pinned as `ghcr.io/fluxcd/kustomize-controller@sha256:37db29b25dae35b881a5e064acedb0cc954442da453a39eaa0eab7a90dbecc4e`. Extract `/usr/local/bin/kustomize-controller` with `docker create`, `docker cp`, and `docker rm` using a new temporary container. No image process needs to run. Docker must already be available to the caller. The executable is a Linux binary.

The Kustomization CRD comes from kustomize-controller source commit `746d9d2d360bbc7a5ee75ab79dadcf05e48ab927` in `fluxcd/kustomize-controller`, at `config/crd/bases/kustomize.toolkit.fluxcd.io_kustomizations.yaml`. Save it as `kustomizations.yaml`.

The four source CRDs come from `fluxcd/source-controller` commit `701d9a9d24763b668d6ef0634cc5f88f5bfbb861`, at `config/crd/bases/source.toolkit.fluxcd.io_<name>.yaml`. This is source-controller v1.10.0, matching the API dependency recorded in kustomize-controller v1.10.1's go.mod. Save each under the corresponding short filename.

| Local filename | SHA256 |
| --- | --- |
| buckets.yaml | 86c81cb80ed002322f27a4a4042422fc04d58b418863711d09ccf85e7faf304e |
| externalartifacts.yaml | f78536e2c0c6719221adff02da257bf3d2dc20dcd9636ce304656fa3f320c102 |
| gitrepositories.yaml | ae4d504172dd9504b38d4e770842fcc086168e83707308dd56cba708f3c1daa0 |
| kustomizations.yaml | dec77e391bff9307e47898d2d7448c5083a49b85700f6f870c7849449e11aad0 |
| ocirepositories.yaml | dcb7198a1c747ad96b8ca5218d2780896800306098497159fa77ecd7aba9a886 |

The image digest and executable hash identify the tested inputs. Cosign verified the pinned image signature and a separate source-release attestation. Container-image SLSA provenance remains unresolved. Failed attempts, exact identities and verification scope are recorded in [finding 0008](../../docs/findings/0008-security-and-provenance.md).

## Execute

```bash
python3 experiments/admission-contract/run.py \
  --assets /absolute/path/to/envtest \
  --flux-assets /absolute/path/to/flux-assets \
  --treatment default \
  --output /absolute/path/to/fresh-run-directory
```

Repeat with `--treatment tuned`. Use identical assets and a new output directory for every run. For repeated local experiments, copying binaries to a Linux-native temporary directory avoids measuring Windows shared-filesystem binary loading overhead. Keep treatment order and host conditions in the evidence.

Check free disk space and whether the temporary directory is memory-backed before copying large runtime assets or starting etcd. On WSL, a small `/tmp` tmpfs can fill even when the host disk has free space. Use a fresh directory on a Linux disk filesystem and set `TMPDIR` there for the runner when needed. Preserve failed attempts rather than reusing their output directories. A December 20 local tuned attempt failed with etcd ENOSPC on a 1.5GiB `/tmp` tmpfs; its cleanup record reports all children stopped. The retry uses a separate output directory and disk-backed temporary storage.

The harness captures metadata-level API audit events, controller logs, controller/API-server/etcd metric snapshots, manifests, final object/status snapshots, fault timestamps, binary and CRD hashes, and child-process cleanup status. Audit records attribute the controller to `system:serviceaccount:flux-system:controller`, which has a disposable cluster-admin binding and passes through APF. The harness administrator uses a separate exempt identity. Admission events are buffered in memory and persisted after fixture shutdown to keep disk writes off the response path.

```bash
python3 experiments/admission-contract/analyze_flux.py \
  /path/to/run-default /path/to/run-tuned --output /path/to/comparison.json
```

The analyzer excludes watches and attributes completed API requests by their request-received timestamp. Counts include server-side dry runs. Separate overlap fields include requests already in flight when a phase begins and sum their time within that phase. That waiting time is distinct from CPU or storage work. Latency percentiles use the empirical nearest-rank method. Admission decisions received by the fixture can exceed client-visible 429 responses because sibling requests may be cancelled.

This experiment measures controller behavior under admission rejection. It does not inject etcd latency or API-server resource exhaustion and cannot establish the original degradation-amplification hypothesis or production safety.

## Bounded backend interruption

Pass `--fault-mode etcd-pause` to replace admission denial with a ten-second suspension of the fixture's own etcd child process. The webhook continues allowing requests. The driver publishes the final source revision immediately before pausing etcd, records the transition, and schedules an independent timer to resume that child. Normal completion and interruption also resume it before teardown. The fixture never looks up or signals an existing system etcd process.

The paired treatments have identical initial manifests, assets and pause duration. Progress before the pause can differ between treatments. This models a complete short backend interruption. Disk latency, network degradation, sustained API-server saturation and production-scale behavior require additional experiments.

The interruption regression check terminates the runner during an active backend pause and verifies exactly one resumption and complete child-process teardown. Run `python3 experiments/admission-contract/check_interruption.py` with the same `--assets`, `--flux-assets` and fresh `--output` arguments. Run analysis unit checks with `python3 -m unittest discover -s experiments/admission-contract -p 'test_*.py'`.

## Fault-only and recovery-critical comparison

Use `--fault-mode etcd-pause --pause-seconds 35` with `--treatment fault-only`, `default`, and `tuned` for matched comparisons. Pause duration defaults to ten seconds and accepts one through sixty seconds. The 35-second profile extends beyond the workload's 15-second reconciliation timeout and the default ten-second retry interval.

Run the complete nine-run local matrix with `bash experiments/admission-contract/run-causal-matrix.sh /path/to/envtest /path/to/flux /path/to/fresh-output-root`. It runs three repetitions in fixed fault-only/default/tuned order. Each run uses a fresh backend. The manual integration workflow's `causal` profile runs one cross-host repetition plus the admission and interruption checks within its twelve-minute timeout.

Every treatment first establishes the same 32-object workload and healthy revision. The fault-only control then stops the Flux process before publishing the next source revision and injecting the fault. The source revision remains pending in that control. Its expected workload state remains revision 2, and its workload-convergence metric is explicitly inapplicable. Default and tuned treatments must converge to revision 3. Recovery-critical availability is compared across all three treatments.

A separate generated identity, `system:serviceaccount:janus-critical:recovery`, reads and updates only `ConfigMap/janus-critical/recovery-probe`. A namespace Role grants get and update on that resource name. Startup checks verify that the identity can read the probe and receives 403 for workload listing and webhook-configuration listing. The identity has no masters membership and uses the bootstrap service-account APF classification. The webhook's namespace selector excludes this probe.

The probe makes a GET/update cycle at most once per second, with a two-second timeout per HTTP request. Timeouts reduce the actual rate. Raw cycle timestamps, statuses and errors are retained in `critical-client.jsonl`. After backend resumption, a cycle started after the fault must successfully finish within fifteen seconds. This is a fixture acceptance bound, with production SLOs to be defined by an evaluating operator. All treatments retain at least fifteen seconds of post-fault probe observation.

Analysis reports critical-client attempts, successful updates, status distribution, cycle latency and first post-fault success separately from GitOps convergence. Requests are grouped by cycle start time. A successful cycle grouped into the fault phase may finish after resumption; it does not prove availability during the pause. The critical-client recovery window is fixed at fifteen seconds, while the controller recovery phase ends at the recorded recovery event. That event follows convergence polling and the successful critical-client check, so its convergence duration is an observed upper bound. A hard backend pause tests complete unavailability and recovery. Partial degradation, resource saturation, randomized ordering and independently owned pilots remain separate validation work.

## Intermittent backend availability

The preregistered [pulse protocol](../../docs/experiments/0010-intermittent-backend-protocol.md) uses `--fault-mode etcd-pulse --pause-seconds 35`: 250ms suspensions each nominal second, a separate deadline watchdog, a 0.73-second serial critical-client cadence and sampled resource metrics. Source revision 3 is published after fault entry. This represents intermittent process availability, without claiming a specific disk/network failure or saturated APF.

Use disk-backed `TMPDIR` with at least 1GiB free. Run a balanced nine-case matrix with `python3 experiments/admission-contract/run-pulse-matrix.py --assets /path/to/envtest --flux-assets /path/to/flux --output /path/to/fresh-matrix`. It persists seed/order before running, keeps failed attempts and forwards interruption to the owned process group. Verify complete run directories with `verify_pulse_evidence.py` and use `analyze_flux.py` for separate in-fault serviceability, pulse fidelity, resource observations and convergence accounting. The hosted `pulse` workflow profile runs a separate functional repetition and interruption checks for both backend states.

The hosted `pulse-matrix` profile runs three balanced blocks on separate runners. The local matrix driver bounds each case to 360 seconds before terminating the owned group. The interruption checker bounds target acquisition to 180 seconds. Hosted jobs have an additional twelve-minute deadline. These are orderly-execution bounds; SIGKILL, host failure and hostile local-user isolation remain outside the cleanup guarantee.
