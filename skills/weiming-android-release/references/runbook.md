# Gradle and Play checks

## Locate the release controls

Work from the Android directory containing the Gradle wrapper. Read the Makefile, build scripts and release helpers before invoking any target. Never dump Gradle properties, the service account JSON or the signing environment.

```sh
git status --short --branch
./gradlew --version
./gradlew tasks --all
```

For a status-only request, favor a verified read-only wrapper. Even task discovery can configure project plugins. Inspect the wrapper before calling a preflight that might open a Play edit. Check current version codes on every relevant track and compare the resolved application ID, including any flavor suffix, to the approved Play app.

For repositories following the shared template, `make bump-patch` and `make bump-minor` update the version, and `make qc` runs the project checks. Inspect `app/src/main/play/release-notes/en-US/default.txt` and any locale or variant overrides. Verify the final release bundle, including its version code and signing certificate, before publishing.

## Signing and authentication

- Resolve app-specific signing properties from the user's Gradle configuration first, then a gitignored keystore properties file or the project’s documented environment fallback. Fail closed if a signed release lacks required values.
- Verify that the signing certificate matches Play’s registered upload certificate. Play App Signing holds the distribution key. Keep keystores and private credentials outside Git. Use the existing Play service account with access to this specific application and track.
- Confirm the current Gradle wrapper, Android Gradle Plugin and Gradle Play Publisher are compatible before changing dependencies. Preserve the project’s working versions during a release.

## Read the actual target

| Intended operation | Expected Gradle Play Publisher operation |
| --- | --- |
| Local signed bundle | `./gradlew bundleRelease` |
| Internal testing | `./gradlew publishReleaseBundle --track internal` |
| New production submission | `./gradlew publishReleaseBundle --track production` |
| Promote the tested internal build | `./gradlew promoteReleaseArtifact --from-track internal --promote-track production` |

Use these as a cross-check when reading the project wrapper. Preserve its preflight, track selection, variant names, rollout controls and review settings. Check the exact source version code before promotion. An internal track containing several releases requires an unambiguous selection. Do not increase an existing rollout fraction without user direction.

## Recover without duplicate uploads

- **Version code already used.** Inspect all tracks and the current edit history. If the requested build already reached the destination, verify it. For a different binary, allocate a higher code and repeat the required checks.
- **Wrong certificate.** Compare public fingerprints. Locate the original upload key from secure storage. An upload key reset is a separate account action requiring authorization and Google approval.
- **Access denied or edit expired.** Check package identity, service account grants and live track state before creating a new edit. Keep permission changes separate from a release.
- **Publication timed out.** Verify the committed track state first. Distinguish draft, staged, halted and completed releases from review and managed publishing status. Report unknowns when the API cannot verify user availability.

Consult [Android signing guidance](https://developer.android.com/studio/publish/app-signing), [Play tracks](https://developers.google.com/android-publisher/tracks) and [Gradle Play Publisher](https://github.com/Triple-T/gradle-play-publisher) when behavior varies by tool version.
