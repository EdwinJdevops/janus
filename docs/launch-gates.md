# Launch and CNCF gates

Updated December 26, 2026. A public engineering preview, production effectiveness and CNCF admission have separate acceptance criteria.

## Public engineering preview

Implemented software includes a disposable real Kubernetes admission fixture, pinned Flux experiments, fault-only/default/tuned treatments, scoped recovery client, phase analyzer, retained-evidence verifier and manual hosted integration workflow. The repository is public and Apache-2.0 licensed. Findings document passing checks, failed attempts and scope limits.

The December 1 causal matrix contains nine local cases and three hosted cases. Retained-file verification passed all twelve. The lifecycle-hardened source subsequently passed three local cases, interruption teardown and hosted run [50686641666](https://github.com/EdwinJdevops/janus/actions/runs/50686641666). The hosted run includes seven admission cases, three causal cases and interruption teardown; downloaded causal evidence passed independent assertions on December 21. A local tuned attempt failed with etcd ENOSPC, was preserved and was retried successfully using disk-backed temporary storage. Historical measurements retain their original scenario hash. Publishing a preview does not assert production recovery protection or incremental benefit.

## Production acceptance

The [balanced intermittent-backend matrix](findings/0010-intermittent-backend-availability.md), verified December 21, preserved 432/432 critical transactions while increasing latency. It demonstrated no request amplification at the tested load. This closes a fixture-calibration step and keeps the attributable-overload gate open.

| Open gate | Required evidence |
| --- | --- |
| Attributable degradation | Intermittent backend availability is now tested with balanced ordering and serviceable recovery traffic. An operator-backed workload/failure scenario that establishes attributable overload remains open. |
| Native alternatives | Default/tuned comparisons include complete and intermittent interruption. Scoped admission and Flux scheduling source audits are recorded in the source register. Transitive scheduling, APF saturation and operator-relevant operational burden remain open. |
| JANUS mechanism | A demonstrated gap followed by a deployable, reversible component with minimum authority and an explicit decision/configuration model. No production intervention is implemented today. |
| Correctness and recovery | Concurrent edits, ownership conflicts, restarts, stale/missing telemetry, partial updates, rollback, termination and version compatibility. |
| Security and supply chain | Review of the final production surface, dependency/image vulnerability assessment, release verification and resolved provenance scope. Verified Flux image signature and source attestation do not establish image SLSA provenance or absence of vulnerabilities. |
| Operator validation | Firsthand attributable incident evidence, agreed recovery objectives and an independently owned nonproduction pilot. No interviews or pilot commitments are recorded. |

Acceptance details live in [delivery acceptance](delivery-acceptance.md). Evidence that native tuning is sufficient is a valid outcome and must change the roadmap.

## CNCF Sandbox submission

The [official submission guide](https://contribute.cncf.io/projects/submit-project/) identifies Sandbox as the primary entry route. The [current application form](https://github.com/cncf/sandbox/blob/4fdca68962be25017426d88f47b6f66392c7e490/.github/ISSUE_TEMPLATE/application.yml), rechecked December 26 against its unchanged October 29 revision, lists these gates. Recheck the live form before submission.

| Requirement | JANUS state |
| --- | --- |
| Six months of repository history with active development | Repository API reports creation November 15, 2026. Six-month anniversary is May 15, 2027. Not eligible on the checked date. Waiting alone does not demonstrate active development. |
| Reusable open-source project | Toolkit is runnable outside this checkout with supplied pinned assets. Broad independent reuse and differentiation still need evidence. The form excludes reference architectures and company-specific demonstrations. |
| Apache-2.0 | LICENSE exists. Dependency-license inventory remains to be verified. |
| Maintainers file | Owner identity is publicly visible, but accepted maintainer responsibilities and employer/organization details need owner confirmation. The form requires a direct file link with name, GitHub ID and company/organization columns. |
| Community policies | Contributing and security guidance can be shipped with the preview. Maintainer-approved governance, code of conduct and a working conduct-reporting channel remain to be established. |
| Roadmap and alternatives | This document and delivery acceptance describe gates. CNCF application must accurately explain overlap with native APF and GitOps controls and the implemented toolkit. |
| Owner/signatory decisions | Contact emails, legal signatory information, project-name/trademark review, and explicit agreement to applicable IP/account/trademark terms remain owner decisions. No agreement has been signed. |
| Review and acceptance | No application, TAG review, TOC vote or foundation acceptance is recorded. Do not describe JANUS as a CNCF project. |

Production adopters and organizational diversity appear as recommendations in the checked form, rather than substitutes for the mandatory application fields. The project's own production-effectiveness gate still requires operator validation.
