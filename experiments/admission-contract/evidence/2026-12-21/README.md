# Intermittent backend evidence

Measurements were collected December 21, 2026. `hosted-comparison.json` and `hosted-verification.json` summarize all nine cases from run 50746156843. `schedule.json` preserves the complete seeded balanced plan; each hosted block selects its own repetition from that plan.

`calibration-verification.json` intentionally has aggregate `passed=false`: it contains both the invalid original local injection and the corrected passing calibration. Preserve both. The original is excluded from treatment comparisons because it violated the preregistered injection bounds. Local calibration timings are not pooled with hosted measurements.

All three producer hashes matter. The scenario file did not change when the pulse driver was corrected; the driver hash distinguishes those attempts. See [finding 0010](../../../../docs/findings/0010-intermittent-backend-availability.md) for the measured negative result, exact identities and limitations.

The separately published curated raw ZIP has SHA256 `f71e90e441991b93ab171cb428d7eb543351f8bb48202810c3dbd068a83c4dd2`. It includes raw inputs, per-file hashes and a README. Process logs, credentials and binaries are excluded. Extracted hashes, analysis and nine-case verification were independently checked.
