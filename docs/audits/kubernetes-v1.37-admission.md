# Kubernetes v1.37 admission source audit

Verified December 26, 2026 against Kubernetes commit `f54c212e3a2f75d674b717a9b29052b20b60aefc`, the pinned v1.37.0 input used by the hosted integration fixture. Source was fetched through GitHub's contents API at this exact commit. No moving-branch source is used below.

## S01 — explicit denial and HTTP 429

The validating dispatcher calls `callHook`, distinguishes call failures from rejections, and passes a rejection's status into its error channel. `callHook` returns normally when the AdmissionReview allows the operation; a denial becomes `ErrWebhookRejection` using `ToStatusErr`.

- [Dispatcher rejection handling, lines 222–227](https://github.com/kubernetes/kubernetes/blob/f54c212e3a2f75d674b717a9b29052b20b60aefc/staging/src/k8s.io/apiserver/pkg/admission/plugin/webhook/validating/dispatcher.go#L222-L227)
- [AdmissionReview result conversion, lines 320–332](https://github.com/kubernetes/kubernetes/blob/f54c212e3a2f75d674b717a9b29052b20b60aefc/staging/src/k8s.io/apiserver/pkg/admission/plugin/webhook/validating/dispatcher.go#L320-L332)
- [Status normalization, lines 28–56](https://github.com/kubernetes/kubernetes/blob/f54c212e3a2f75d674b717a9b29052b20b60aefc/staging/src/k8s.io/apiserver/pkg/admission/plugin/webhook/errors/statuserror.go#L28-L56)
- [Negotiated error response, lines 357–375](https://github.com/kubernetes/kubernetes/blob/f54c212e3a2f75d674b717a9b29052b20b60aefc/staging/src/k8s.io/apiserver/pkg/endpoints/handlers/responsewriters/writers.go#L357-L375)

`ToStatusErr` raises codes below 400 to 400; it preserves the supplied 429. `ErrorNegotiated` derives the response code from the converted status and writes the negotiated response using that code. The complete CREATE handler stack was not independently traced in this bounded audit; the real client-side integration closes the observed end-to-end behavior for the tested operation.

## S02 — Ignore applies to call errors, not explicit rejection

The dispatcher computes its Ignore flag from the webhook failure policy at line 170. For `ErrCallingWebhook`, Ignore returns from that webhook invocation without enqueuing rejection; Fail enqueues an internal error. Explicit `ErrWebhookRejection` follows a separate branch outside the Ignore condition and retains the denial status.

- [Policy selection and call, lines 170–172](https://github.com/kubernetes/kubernetes/blob/f54c212e3a2f75d674b717a9b29052b20b60aefc/staging/src/k8s.io/apiserver/pkg/admission/plugin/webhook/validating/dispatcher.go#L170-L172)
- [Failure-open/closed split, lines 199–220](https://github.com/kubernetes/kubernetes/blob/f54c212e3a2f75d674b717a9b29052b20b60aefc/staging/src/k8s.io/apiserver/pkg/admission/plugin/webhook/validating/dispatcher.go#L199-L220)

This supports the distinction between an unreachable webhook and a successful webhook call that explicitly denies admission. It does not imply that Ignore bypasses all admission errors.

## Executable evidence and boundary

Hosted [integration run 50746156843](https://github.com/EdwinJdevops/janus/actions/runs/50746156843), block 1, executes the seven-case real API-server contract in `experiments/admission-contract/run.py`. Retained `admission/results.json` records baseline CREATE 201/present; denial under Ignore and Fail 429/absent; each outside-namespace CREATE 201/present; unreachable webhook Ignore 201/present and Fail 500/absent. The parent retained and verified these downloaded results. The release's curated pulse evidence preserves the admission results separately from the matrix cases.

S01 and S02 are supported for these CREATE and connection-refusal cases on the pinned runtime. UPDATE, PATCH, DELETE, subresources, malformed responses, webhook timeouts, Retry-After behavior and arbitrary competing webhook chains are not certified by these seven cases. No conclusion about overload reduction, controller retry behavior or production safety follows from this protocol audit.
