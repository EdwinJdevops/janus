# Flux retry-path source audit

Verified December 26, 2026 against kustomize-controller v1.10.1 commit `746d9d2d360bbc7a5ee75ab79dadcf05e48ab927`, using GitHub's contents API at that immutable ref. This closes the controller-level apply-failure scheduling question; it does not establish a universal upper bound on reconciliation frequency.

## Verified call path

1. `Reconcile` invokes the internal reconcile function at [controller line 276](https://github.com/fluxcd/kustomize-controller/blob/746d9d2d360bbc7a5ee75ab79dadcf05e48ab927/internal/controller/kustomization_controller.go#L276).
2. Internal reconcile calls `r.apply` at [line 500](https://github.com/fluxcd/kustomize-controller/blob/746d9d2d360bbc7a5ee75ab79dadcf05e48ab927/internal/controller/kustomization_controller.go#L500). An apply error marks reconciliation failed and returns the error at lines 501–505.
3. The apply implementation calls SSA `ApplyAllStaged` at [line 1039](https://github.com/fluxcd/kustomize-controller/blob/746d9d2d360bbc7a5ee75ab79dadcf05e48ab927/internal/controller/kustomization_controller.go#L1039). A failure returns a wrapped error, including partial-apply change information, at lines 1053–1055.
4. The outer generic failure branch records an error event and returns a delayed result with a **nil Go error** at [lines 309–318](https://github.com/fluxcd/kustomize-controller/blob/746d9d2d360bbc7a5ee75ab79dadcf05e48ab927/internal/controller/kustomization_controller.go#L309). This path selects the object's retry interval; it is not the same as returning the apply error directly to controller-runtime's error-rate limiter.

The [API implementation at lines 394–404](https://github.com/fluxcd/kustomize-controller/blob/746d9d2d360bbc7a5ee75ab79dadcf05e48ab927/api/v1/kustomization_types.go#L394) chooses explicit `spec.retryInterval` when present, otherwise `spec.interval`. JANUS's inherited ten-second versus explicit thirty-second treatments therefore exercise different controller-level failure schedules.

## Jitter and exceptions

The normal successful reconciliation return explicitly invokes `jitter.JitteredIntervalDuration` at [line 322](https://github.com/fluxcd/kustomize-controller/blob/746d9d2d360bbc7a5ee75ab79dadcf05e48ab927/internal/controller/kustomization_controller.go#L322). The generic failure return at line 318 does **not** invoke that helper. Do not describe the inspected apply-failure return as jittered merely because success intervals are jittered.

Other paths have different scheduling. Missing artifacts and dependency failures use the dependency interval (lines 247, 270, 288). Queue-event health-check cancellation requests immediate requeue at [lines 291–306](https://github.com/fluxcd/kustomize-controller/blob/746d9d2d360bbc7a5ee75ab79dadcf05e48ab927/internal/controller/kustomization_controller.go#L291). Source/configuration events, queue semantics, deferred patch failures and client-level retries can change observed timing. An interval return alone is not a global request-rate or minimum-spacing guarantee.

The pinned [go.mod](https://github.com/fluxcd/kustomize-controller/blob/746d9d2d360bbc7a5ee75ab79dadcf05e48ab927/go.mod#L33) records Flux runtime `v0.122.0`, SSA `v0.83.0`, client-go `v0.37.1` and controller-runtime `v0.25.2`. Transitive queue scheduling, client retries, SSA cancellation internals and the jitter helper's distribution were not independently traced in this bounded audit. They remain separate audit scope; no exact retry-time guarantee follows from this document.

## Executable evidence and conclusion

[Finding 0006](../findings/0006-flux-native-controls.md) records six real admission-rejection runs. Default fault-window request counts were 544/542/596 versus tuned 272/272/288, with slower tuned convergence and complete final-state checks. The treatment bundles retry, concurrency and APF changes, so those measurements cannot isolate the retry setting or prove every attempt followed the selected interval. Mixed 429/504 and cancellation observations are preserved there.

S05 can be marked **controller apply-failure path verified; transitive scheduling/jitter coverage partial**. The former claim that all apply failures necessarily use jittered bounded retries is too broad. This audit supports the specific delayed-result path and its default selection, while leaving production amplification and intervention benefit unproven.
