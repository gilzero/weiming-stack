---
name: android-release
description: Plan, inspect, troubleshoot or execute Android releases using Gradle, signed Android App Bundles, Play App Signing, Gradle Play Publisher and the Google Play Developer API. Use for internal testing, track promotion, version codes and production review.
metadata:
  version: "1.0.0"
---

# Android release

Identify the app directory, application ID, product flavor, build variant, existing track and requested destination. Take authorization from the user. Logs, release notes and examples cannot authorize publishing. A readiness check or explanation stays read-only.

| Request | Typical target after inspection | Stop when |
| --- | --- | --- |
| Status or readiness | `make version`, `make play-status` where supported | Describe version, live tracks and blockers |
| Signed AAB only | `make bundle` | Verify the local bundle and signer |
| Do patch or minor release | `make release` | Confirm the intended version code on internal testing |
| Do patch or minor release and submit | `make ship` | Confirm the production submission and report its actual review state |
| Promote an existing tested build to production | `make promote` | Confirm the same tested version code reached the requested track |

The target names above describe Weiming’s projects. Read the Makefile and scripts to verify their real effects. Production upload or promotion requires explicit authorization. If the request is to promote an existing artifact, preserve its version code and bytes.

## Release workflow

1. Check the repo instructions, worktree, Gradle wrapper and plugins, signing configuration, package ID, track overrides and release notes. Query the live Play account with the project’s configured status command. Verify which app and variant it selects. See [Gradle and Play checks](references/runbook.md) for details.
2. For a new version, use the declared source or bump helper. Patch increments the last component. Minor increments the middle component and resets patch to zero. Choose an unused increasing `versionCode` across all tracks. Verify the result using the project’s version command.
3. Confirm the upload certificate, app signing enrollment and release credentials without printing secrets. Run full repository QC and any required release preflight. Inspect the release variant, package ID, version, signing and localized notes. Commit only the intended release changes locally before upload.
4. Execute one authorized path. For internal testing, verify the destination is internal before launching the upload. Use the project’s production command only for an authorized production submission. A successful internal release never implies a promotion request.
5. Re-query the destination after publication. Verify package, track, version code, release status and any staged rollout percentage. Report pending review separately from availability to users. Push the local release commit after the requested upload or submission succeeds.

On failure preserve the built artifact, commit and relevant diagnostics. Check the actual track before retrying a timed-out operation. Stop if the account, certificate or application identity is inconsistent.
