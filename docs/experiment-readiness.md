# Experiment readiness

Updated December 20, 2026. Local fixture execution is verified. Production intervention and independently owned evaluation remain open.

| Gate | Recorded state |
| --- | --- |
| Pinned inputs | Kubernetes 1.37.0, etcd 3.7.0 and Flux kustomize-controller 1.10.1 have version and checksum records. Argo CD is outside the executed matrix. |
| Isolated infrastructure | Disposable loopback API server and etcd, temporary credentials, no existing kubeconfig. Trusted single-user experimental host only. |
| Baseline and fault evidence | Healthy/fault/recovery audit records, metrics, timestamps, final state and input hashes retained. |
| Bounded failure and cleanup | Ten- and thirty-five-second backend pauses, watchdog resumption, interruption teardown and recorded child cleanup verified. SIGKILL and hostile local-user isolation are outside this guarantee. |
| Recovery-critical identity | A separate non-exempt scoped client is measured in all three causal treatments. Authority probes return 200/403/403. |
| Causal comparison | Complete interruption and a balanced nine-case intermittent-availability matrix are verified. The latter preserved 432/432 critical transactions without request amplification. Operator-relevant saturation and incremental intervention benefit remain open. |
| Cloud cost | No cloud infrastructure is required or provisioned by this fixture. A cloud experiment needs an explicit bounded resource plan. |
| Operator evaluation | No interviews, incident artifacts or independent pilot commitments recorded. |

See [causal results](findings/0009-causal-recovery-controls.md) and [delivery acceptance](delivery-acceptance.md). A small local control plane cannot establish representative high-scale Kubernetes behavior. Fault injection must remain confined to disposable infrastructure.
