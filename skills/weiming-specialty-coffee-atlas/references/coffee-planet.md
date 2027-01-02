# Coffee Planet project workflow

Use this guide inside the monorepo. Resolve `<city>`, `<App>`, `photoDomain` and `landingDomain` from the **same** entry in root `cities.json`. The Wrangler environment is the city ID. Read the root and app `AGENTS.md`, `packages/CoffeeAtlasApp/README.md`, the app’s `docs/content-strategy.md`, and its `docs/city-profile.md` and research guide where present. Consult the current code and tests for paths and invariants when older guides still describe Swift catalogs or separate Workers.

## Before edits

- For every proposed addition, [verify two specialty indicators](../SKILL.md#check-specialty-coffee) before pin, cover and translation work. [Recheck the coffee evidence](../SKILL.md#recheck-before-admission) before staging or catalog entry. Keep both decisions in the existing research notes or dated audit. The offline tools check record structure and cannot judge the coffee offering.
- Run city commands in `apps/<city>`. For a local audit use `bun run content:audit --offline --skip-links`. Omitting `--skip-links` still contacts linked pages. Inspect search restrictions before enabling any provider. Some matchers write manifests and some pin commands apply edits.
- Identify the last approved Git revision before editing a shrinking channel exception list. The [channel check](#check-channel-exceptions) reads that revision independently of the worktree.
- For a new city use the root `bun run city:new --id <city> --app <App> --name "<display name>"` with a fresh identity. Complete the generated onboarding checklist and [profile](city-profile-template.md) before registration. A new deployment is separate from redeploying existing services.

## Screen Xiaohongshu leads

Use the [branch record and evidence rules](xiaohongshu.md#2-capture-one-record-per-physical-branch). Keep working JSON arrays under `apps/<city>/tmp/`. Include only rows with at least one Xiaohongshu source in this check. Other leads follow the normal city workflow. Run from the repository root with the corresponding city ID and file.

```bash
bun run xhs:check --city shanghai --file apps/shanghai/tmp/xhs-leads.json
```

This local command makes no network requests or writes. It checks the lead format and public Xiaohongshu links, rejects duplicate rows, and reports catalog matches by ID, name or address in either language. It flags retired IDs from each city’s reject list. Shanghai also checks pending leads and staged branches in `ready.json`. Review every match for moves, duplicate branches and co-located counters. Missing matches do not prove uniqueness or eligibility.

- For Shanghai, include `wave` and follow the [Shanghai workflow](cities/shanghai.md#requested-research-waves). Pass the same checked file to `bun run wave intake tmp/xhs-leads.json` from `apps/shanghai` for requested additions. Check staged and retired IDs before approval.
- For Fuzhou, use verified local evidence and licensed hosted images. Omit Google Place IDs and cover indices.
- For Hong Kong, Melbourne and Taipei, use posts for discovery and corroboration. Confirm the official website or Instagram independently.
- When an eligible operator channel comes from Xiaohongshu, put its clean profile URL in `channel` and both the profile and first-party note in `sources`. Confirm authorship, date and exact branch manually. Keep the displayed account ID separate for the final catalog.

Only Shanghai uses the wave importer. For other cities, follow their normal catalog and audit procedures after verification.

## Files to keep together

| Area | Source and checks |
| --- | --- |
| Listings and walks | Edit `apps/<city>/<App>/Data/Catalog.json`. Maintain `cafes`, `walks` and ordered `recentlyAdded` IDs. Preserve IDs on moves and increment `revision` for content edits. If a tool already advanced it, verify the result. Leave `schemaVersion` alone for routine edits. |
| Verification and editorial | Use the city’s Swift verification ledger and related batch files in `Data/`. Check Swift quizzes, guides, badges, chain alternatives and wording in `Data/` and `City/`. Review `ContentStandardsTests`, `CatalogIntegrityTests`, fixtures and city audit notes. |
| Photos | In `workers/photos/cities/<city>/`, reconcile `hosted-photos.json` under `photos`, `place-ids.json` and any reviewed live cover in `index.ts`. Check the profile's coverage rules and `scripts/content/check_catalogs.ts` for exceptions. Keep incorrect matches in the app’s `.scripts/places-rejected.json`. |
| Visible counts | Recount from the resulting catalog. Update affected tests, city docs, localized `.appstore/` drafts and landing content. Keep historical audit counts intact. |

When retiring a listing, follow the [closure checklist](closure-checklist.md). Reserve the retired ID in `.scripts/places-rejected.json`, retaining rejected gallery IDs or using an empty array if none exist. Only keys absent from the active catalog count as retired. Confirm the retired ID has no active mapping.

## Check channel exceptions

From the root, run the [read-only comparison](../scripts/check-channel-gaps.ts) for the affected ledgers. Set `SKILL_DIR` to the absolute directory of the loaded `specialty-coffee-atlas/SKILL.md`. This example checks all four fixed sets in Bash or Zsh. Use `HEAD` only for uncommitted edits against an approved checkout. Otherwise substitute the reviewed base commit.

```bash
bun "$SKILL_DIR/scripts/check-channel-gaps.ts" HEAD \
  apps/{hk,melbourne,shanghai,taipei}/Coffee*/Data/*CatalogVerification.swift
```

The script accepts a single complete literal set. It rejects computed continuations and added IDs even when the count stays flat. Run it alongside the city tests, which check the ledger against the current catalog. Fuzhou computes an optional contact backlog and has no fixed exception list.

## Validate locally

1. From the root run `bun run qc:catalogs`. Resolve missing coverage, orphan mappings and stale exemptions. [Check channel exceptions](#check-channel-exceptions) for cities with a fixed list. For a schema change, update both the TypeScript contract and Swift decoder.
2. Run `bun run scripts/content/sync_landing.ts --check`. If counts or copy changed, regenerate with `bun run scripts/content/sync_landing.ts` and check again. The generator visits **every city**. Preserve unrelated work and review only the intended outputs for deployment.
3. Run the app’s relevant audit, research and photo checks from its folder, including `bun run photos:test` for manifest or coverage changes. Run root `bun run qc:full` for catalog changes. Write a dated audit with source links, changes and outstanding items. Keep credentials and commercial provider values out of tracked files.

## Redeploy changed Workers

Coffee Planet permits redeploying the affected city's existing photo and landing Workers after the requested changes pass QC. No additional prompt is needed. Honor local-only instructions. Skip deployments for research, documentation or skill changes alone. An explicit redeploy request can target an unchanged service.

1. Review the target city's inputs, including any shared Worker changes and ignored landing assets. Use the app folder for deploy commands. **Root deploy scripts publish all cities.**
2. For photo manifest, Place ID, cover or delivery changes, run `bun run photos:deploy` in `apps/<city>`. Check `https://<photoDomain>/health` for the expected matched and hosted counts. Check `/v1/manifest` for hosted entries and `/v1/cafes/<id>/photos` for affected branches. A removed ID should return an empty photo list.
3. For changed landing assets or a catalog update intended for publication, refresh the ignored snapshot from the root with `bun run catalog:stage --city <city>` before the landing deploy. Check the staged city and revision in `workers/landing/sites/<city>/catalog/v1.json`. Then run `bun run landing:deploy` from `apps/<city>`. Verify the changed page at `https://<landingDomain>/` and the served city and revision at `/catalog/v1.json`.
4. If both services change, verify photos before publishing the dependent catalog. If a deploy or check fails, diagnose that target before proceeding. Report the verified city, service and outcome, including any partial deployment.

Run `bun run landing:deploy --check` from the app folder for a read-only preflight. The deployment command repeats the comparison against production. Only HTTP 404 allows a missing live catalog. If the check finds an older local revision or conflicting content, reconcile with the published data before incrementing the revision. Direct Wrangler commands bypass the comparison.

Only apps configured with `AtlasCatalogUpdateURL` can consume remote catalogs. New Swift enums, verification records and guide content still require an app update. TestFlight, App Review, creation of new services and unrelated environments remain outside this redeployment permission.
