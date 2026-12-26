# Source audit register

Status, December 26, 2026: scoped Kubernetes admission and Flux controller scheduling audits are verified below. Remaining operation, APF, transitive scheduling and Argo CD coverage stays open.

Findings 0005–0010 provide execution evidence and runtime hashes. The [Kubernetes v1.37 admission audit](audits/kubernetes-v1.37-admission.md) connects inspected dispatcher/status-response branches to the seven real client cases. The [Flux v1.10.1 retry audit](audits/flux-v1.10.1-retry.md) verifies apply-failure scheduling and corrects the jitter claim. Neither is an exhaustive transitive call-graph or production-safety review. Argo CD is outside the executed matrix. APF saturation and attributable retry amplification remain unverified.

## Audit requirements

For each claim record: project, exact release tag and commit SHA, file path and lines, execution path, evidence excerpt, behavior under failure, and an executable test or trace. A documentation reference alone is insufficient for a retry-path claim.

| ID | Project | Claim to test | Required evidence | Status |
| --- | --- | --- | --- | --- |
| S01 | Kubernetes API server | Validating admission denial with Status.Code=429 propagates to client as expected | Pinned dispatcher/status response branches plus seven real API cases | VERIFIED within tested CREATE scope; full handler stack and broader operations remain open |
| S02 | Kubernetes API server | failurePolicy Ignore treats call failure separately from explicit denial | Pinned error/rejection branches plus Ignore/Fail integration cases | VERIFIED within tested connection-refusal and CREATE-denial scope |
| S03 | Kubernetes APF | FlowSchema matching can isolate GitOps controller service accounts | Version-pinned configuration, metrics and request traces | OPEN |
| S04 | Argo CD | Specific apply failure produces retry/backoff rather than tight loop | Controller call graph and observed timings | OPEN |
| S05 | Flux | Generic apply failure returns the selected retry interval with nil error; success invokes the jitter helper | Pinned apply-to-result path, API interval selection and admission-denial runs | CORRECTED; controller branch verified, transitive scheduling and jitter distribution remain open |
| S06 | Kubernetes admission | Admission does not intercept every write operation | API-server operation matrix and test | OPEN |
| S07 | Kubernetes metrics | Selected etcd and inflight metrics exist with expected labels and semantics | Metric exposition from pinned versions | OPEN |

## Evidence rules

- Do not infer client-visible HTTP status from AdmissionReview JSON alone.
- Do not infer a global API-server load reduction from webhook rejection counts.
- Record separate results for CREATE, UPDATE, PATCH, DELETE and subresources.
- Capture client identity, response status, APF priority level, retries, and convergence.
- Preserve counterexamples and failed hypotheses.
