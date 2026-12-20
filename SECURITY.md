# Security policy

JANUS is an experimental local testing toolkit. No release is certified for production control-plane intervention. Review the current README and findings for the exact tested scope. The historical source scan does not cover every subsequent change or upstream runtime dependency.

## Report a vulnerability

Use [GitHub private vulnerability reporting](https://github.com/EdwinJdevops/janus/security/advisories/new) for suspected vulnerabilities. Do not open a public issue with exploit details, credentials or sensitive incident evidence. Include the affected commit, expected trust boundary, a minimal reproduction on disposable infrastructure, impact and any proposed fix. Do not test against another person's infrastructure.

Reports are assessed against the current development branch; older research previews may receive a fix through a newer release. This small project provides no guaranteed response time or commercial security-support period. Coordinate disclosure through the private report before publishing sensitive details.

## Experimental trust boundary

Run the fixtures on a trusted isolated host. The fixture starts loopback-only components, creates temporary credentials and uses its own disposable child processes. Its controller has broad authority inside the disposable API server. Local etcd is unauthenticated, and hostile local-user isolation is outside the tested boundary. Do not expose fixture ports, inject production credentials, point the harness at production infrastructure or infer production safety from passing fixture checks.

## Review and release evidence

Record the reviewed commit/snapshot, reviewer or scanner, included paths, exclusions and unresolved concerns. Keep upstream image signatures, source attestations, image provenance and vulnerability scans as separate claims. A signature verification or a scan with no findings cannot guarantee absence of vulnerabilities.
