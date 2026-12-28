# appship and Xcode runbook

## Identify the target

Work in the app directory containing the release configuration. Inspect commands before running them. A Make target can chain uploads and review submissions. Check platform arrays in `.appship.json` because uploads and review can cover different sets.

```sh
git status --short --branch
xcodebuild -version
command -v appship
appship version
appship status
```

Run the appship commands only in a configured checkout. Prefer a project status wrapper such as `make asc-status` when present. For a read-only audit inspect the wrapper first for regeneration or account writes. Compare the live account team with the project’s organization, automatic signing settings and local signing identities. Keep key material in the configured credential store. Never print key contents or copy profiles into the repository.

Use the project’s XcodeGen spec when present. Update `MARKETING_VERSION` and `CURRENT_PROJECT_VERSION` there, run `xcodegen generate` and inspect generated changes. If the project uses Apple Generic Versioning, its existing build-number tooling takes precedence. A patch from 1.2.3 becomes 1.2.4 and a minor becomes 1.3.0. Use an unused build number even for a retry that needs a new binary. A closed train needs a new marketing version.

## Select one delivery route

| Stage | Typical wrapper | appship equivalent |
| --- | --- | --- |
| TestFlight upload | `make release` | `appship release` |
| Submit the selected uploaded build | `make submit` | `appship submit` |
| Combined upload and submission | `make ship` | `appship ship` |
| Inspect live state | `make asc-status` | `appship status` |

When targeting just iOS, check the configured scheme and use `appship release --platform ios` if the wrapper would also upload another platform. Check the installed CLI before relying on a flag. With the standard project configuration appship reads credentials outside the checkout, archives with automatic signing and exports using a runtime copy of the checked-in plist. Preserve the original export options. Do not use Xcode UI, manual provisioning, Fastlane or browser automation.

If the repository calls xcodebuild directly, inspect the export plist before export. Method `app-store-connect` and destination `upload` send the archive during export. Stop before that step for local-only work. Never follow that export with a second upload. Use the existing App Store Connect REST client for submission.

## Recover by stage

- **Signing fails.** Verify the paid team, keychain access, provisioning capabilities, scheme and every extension’s bundle ID. A local development identity can belong to a different team. Use managed signing and existing credential helpers.
- **Upload is interrupted.** Inspect `build/appship/` and query the exact build before retrying. Continue monitoring if Apple already has the binary. If it is invalid, capture the processing error and prepare a corrected build with a new number.
- **Processing or compliance is pending.** Confirm encryption and SDK behavior before answering any compliance question. Check build eligibility and the intended internal group’s automatic distribution setting. Report tester availability only when verified.
- **A prior version is waiting for review.** On an authorized submission, use the configured replacement flow. If direct replacement is blocked, verify the existing submission belongs to the requested app and platform before withdrawing it. Reuse the editable version where possible. Confirm the selected build, localized release notes, review information and intended release mode before resubmission.
- **Submission times out.** Query existing review submissions and their items. Reuse a matching draft or report the accepted submission. Do not create duplicate review items or repeat a successful upload.

Confirm current behavior in [Apple’s build upload guide](https://developer.apple.com/help/app-store-connect/manage-builds/upload-builds/), [internal tester guide](https://developer.apple.com/help/app-store-connect/test-a-beta-version/add-internal-testers/) and [App Review submission guide](https://developer.apple.com/help/app-store-connect/manage-submissions-to-app-review/submit-an-app/).
