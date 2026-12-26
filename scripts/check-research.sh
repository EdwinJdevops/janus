#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
files=(
  README.md
  docs/hypotheses.md
  docs/experiment-protocol.md
  docs/source-audit.md
  docs/audits/kubernetes-v1.37-admission.md
  docs/audits/flux-v1.10.1-retry.md
  docs/operator-validation.md
  docs/experiment-readiness.md
  docs/decisions/0001-validation-before-implementation.md
  docs/findings/0001-admission-vs-apf.md
  docs/findings/0002-gitops-reconciliation.md
  docs/findings/0003-release-baseline.md
  docs/findings/0005-real-admission-contract.md
  docs/findings/0006-flux-native-controls.md
  docs/findings/0007-bounded-backend-interruption.md
  docs/findings/0009-causal-recovery-controls.md
  docs/findings/0010-intermittent-backend-availability.md
  docs/launch-gates.md
  docs/experiments/0010-intermittent-backend-protocol.md
  experiments/admission-contract/backend_fault.py
  experiments/admission-contract/run-pulse-matrix.py
  experiments/admission-contract/verify_pulse_evidence.py
  CONTRIBUTING.md
  SECURITY.md
  experiments/admission-contract/FLUX.md
  experiments/admission-contract/evidence/2026-11-22/native-comparison.json
  experiments/admission-contract/evidence/2026-11-22/backend-comparison.json
  experiments/admission-contract/evidence/2026-12-18/local-comparison.json
  experiments/admission-contract/evidence/2026-12-18/hosted-comparison.json
  experiments/admission-contract/evidence/2026-12-18/retained-verification.json
  experiments/admission-contract/evidence/2026-12-21/hosted-comparison.json
  experiments/admission-contract/evidence/2026-12-21/hosted-verification.json
  experiments/admission-contract/evidence/2026-12-21/calibration-verification.json
)
for file in "${files[@]}"; do
  if [[ ! -s "$file" ]]; then
    printf 'Missing or empty: %s\n' "$file" >&2
    exit 1
  fi
done
printf 'Research document presence check passed (%s files).\n' "${#files[@]}"
