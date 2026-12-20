# Contributing

JANUS is an experimental Kubernetes/GitOps testing toolkit. Read the README, docs/delivery-acceptance.md and relevant findings before proposing a mechanism or claiming effectiveness.

Open a GitHub issue for a reproducible bug or a proposed experiment. Include input versions, expected/observed behavior and redacted evidence. Use the private channel in SECURITY.md for vulnerabilities. Never attach credentials, kubeconfigs, private incident data or unredacted production logs.

Keep changes focused. Submit a pull request describing the problem, resulting behavior, validation and remaining limitations. Preserve failed experiments and original evidence; do not overwrite a completed run directory. Separate measurements from interpretations, include hashes and treatment order, and describe source changes between runs.

Run the repository checks on Linux or WSL:

```bash
go test -race -count=1 ./...
python3 -m unittest discover -s experiments/admission-contract -p 'test_*.py'
python3 -m py_compile experiments/admission-contract/*.py
bash -n scripts/check-research.sh experiments/admission-contract/*.sh
bash scripts/check-research.sh
```

Runtime fixture changes also need the applicable real integration profile and interruption teardown check. Use disposable infrastructure only. Record versions, runtime inputs, failed attempts and cleanup status. Follow the asset preparation and experiment instructions under experiments/admission-contract.

By submitting work, contributors agree to license their contributions under the repository's Apache-2.0 license and must have the right to contribute them. Maintainers review changes through GitHub pull requests. No response-time or support SLA is promised for this research preview.
