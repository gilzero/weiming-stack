---
name: weiming-specialty-coffee-atlas
description: Curate and verify specialty coffee atlases. Use for discovery and additions via Xiaohongshu (小红书, 小紅書, XHS, REDnote), café moves and closures, branch eligibility, hours, pins, official accounts, photo rights and matching, walks, quizzes, awards, Editor’s Picks, catalog audits and new city guides.
---

# Specialty coffee atlas curation

Help readers find specialty coffee at the right branch. Verify current service, describe it consistently in every language and show only images that readers can trust.

## Choose the rules before researching

1. Identify the city and the requested outcome. A question or audit calls for findings. Edit only when the task calls for changes.
2. Read the project and city instructions, local profile, content strategy and applicable research guide. Apply the [specialty coffee check](#check-specialty-coffee) to every proposed addition in every city. For other decisions, explicit local policy overrides these defaults. Check the current catalog and tests for implementation details. If evidence or policy conflicts remain, flag the affected decision and continue independent work.
3. Read just the relevant profile from [Hong Kong](references/cities/hong-kong.md), [Melbourne](references/cities/melbourne.md), [Shanghai](references/cities/shanghai.md), [Taipei](references/cities/taipei.md) or [Fuzhou](references/cities/fuzhou.md). For a new city, fill in the [city profile template](references/city-profile-template.md) in the project before curating.
4. In the Coffee Planet monorepo, use the [project workflow](references/coffee-planet.md) for file locations, checks and scoped Worker redeployment. Read [audit lessons](references/lessons.md) before a large pass.

## Find new cafés

For catalog expansion, use the [Xiaohongshu discovery workflow](references/xiaohongshu.md) by default where available. **Start with a place.** Search a region, business district, neighbourhood or street near a gap in coverage. Add a generic coffee term if needed. Keep shop and brand names out of discovery prompts, queries and filters so familiar cafés do not bias the results.

Track each physical branch once. Use names locally to spot duplicates. Treat a user-supplied café or link as a separate verification task. For every lead, verify the operator, ongoing service, specialty offering, location and eligible photo before adding it. Respect the city's permitted channels and the user's source preferences.

## Decide whether a branch qualifies

- **Branch identity.** Confirm the exact street, unit, floor and operator. Apply the city's chain exclusions, ownership criteria and branch caps. For multi-venue brands check their current location list and recent first-party material. Distinguish a relocation from a second branch, a temporary pop-up or a new tenant.
- **Specialty coffee.** [Check this counter](#check-specialty-coffee) before spending time on pins, cover photos or translation. A brand's reputation cannot establish what a particular branch serves.
- **Channels.** Use the city's accepted evidence and contact types. Open every proposed account or site and verify the operator and address. Leave unknown handles absent. Separate visitor stories and photographers from official contacts.
- **Editorial choices.** Use local counting and pricing rules. If a policy is undecided, present the evidence and leave the listing unchanged. Default to at most one Editor’s Pick per brand and 15% of active cafés. Require a verified branch photo and official channel for picks unless the city specifies a different standard.

### Check specialty coffee

Identify what a walk-in customer can regularly order at this branch. Verify **at least two distinct indicators** from the table using current, branch-specific evidence accepted by the city.

| Indicator | What to verify |
| --- | --- |
| Traceable beans | A coffee on offer identifies a farm, producer, washing station or specific lot. |
| Specialty roasting | The branch serves beans from a named specialty roaster or demonstrably roasts its own coffee. |
| Filter coffee | A dedicated brew menu offers coffees by V60, Kalita, Origami, siphon or another documented method. |
| Specialty espresso | The counter serves single-origin espresso, offers a choice of beans or rotates espresso lots. |
| Seasonal selection | Dated menus or releases show the branch changes its bean selection with the season. |
| Professional credentials | A published competition result identifies a barista or roaster currently responsible for this branch's coffee. |

Count each row once. One current menu can show both a named farm and a dedicated pour-over selection. Two brew methods count once. Reposts add no evidence. A bag on a shelf, décor, popularity, novelty drinks and labels such as 精品咖啡 carry no weight. A bakery, dessert shop or brunch venue can qualify on its coffee alone.

Record the decision, dated observations and supporting sources in the existing research notes or audit. Keep URLs in the designated evidence fields.

- **REJECT** when reliable evidence confirms only ordinary coffee, an unrelated venue or an excluded chain. Record the reason to avoid repeated research.
- **PASS** when the branch clears local exclusions and regular coffee service and at least two distinct indicators are verified. Continue the remaining city checks.
- **DEFER** all other cases, including a single verified indicator or conflicting sources. Record what would resolve the uncertainty. A missing menu alone cannot establish poor quality.

## Verify current service

Follow local search restrictions across browsers, maps, scripts and batch work. Prefer direct public links, then permitted location and category searches. Use signed-in social accounts read-only. Never follow, like, post or message. Leave permission outreach to the owner.

Use the city's evidence order. Start with a current operator listing or a first-party post within 90 days, then check venue directories, business status and dated local reporting. Exclude press older than one year as proof of current service. Two copies of one announcement count as one source. A customer report warrants investigation.

| Finding | Action |
| --- | --- |
| Service confirmed at this address | Record the actual verification date in city time and supporting sources. Check regular hours separately. |
| Access blocked, evidence stale or conflicting, or only a photo, pin or link checked | Preserve the previous successful date and sources. Log the attempted check, uncertainty and next step in the audit. Keep unverified additions pending. |
| Temporary closure | Record the announcement and recheck date. Apply the city's retention rule. Do not renew open status. |
| Possible move or permanent closure | Resolve identity and follow the [closure checklist](references/closure-checklist.md) before changing or removing the record. |

Recheck active listings at least every 180 days unless the city specifies another interval. To answer “open now”, also check local time, the day's schedule, exceptions, overnight intervals and recent notices. Report uncertainty if hours cannot be confirmed.

## Protect location and photo quality

- Use commercial maps to flag discrepancies. Store only permitted identifiers such as Place IDs. Source catalog hours, addresses and URLs independently. Keep restricted provider values out of tracked notes and use ignored scratch reports only where allowed.
- Use an approved open dataset for stored pins. Aim for the entrance within 50 m and resolve discrepancies before moving a pin. Reconcile coordinate systems before measuring drift. Preserve real shared pins for co-located cafés.
- Prefer original or licensed branch photos. Record written permission, permitted use, photographer, source and credit before rehosting third-party images. Where live provider photos are allowed, preserve attribution and use memory-only caching. Use the city's approved fallback or defer the listing if required coverage is missing.
- Inspect the sign, room and unit. Reject distant or ambiguous matches, verify the address and record incorrect matches in the reject list to prevent relinking. Never generate a realistic image of a named café.

## Recheck before admission

Reopen the evidence immediately before staging or adding a branch. Set aside the initial verdict, décor, food, location and popularity. **Would a specialty coffee enthusiast deliberately visit this shop for its coffee alone?** Name the coffee they could order and explain why, citing both [indicators](#check-specialty-coffee) for this counter. Record the answer in the existing notes. If the case is unclear, defer the branch even when a numerical target is unmet.

## Edit and verify

1. Preserve stable IDs and update affected walks, guides, suggestions, quizzes and photos. Follow the [verification and tests guide](references/verification-and-tests.md) for evidence, freshness and exception checks.
2. Keep hours in structured fields. Compare names, facts, drinks, units and claims across languages. Date rankings, awards and festivals and cite published results in the change record. Remove unsupported personal claims and recheck every dependent quiz premise for one defensible answer.
3. Reconcile counts in tests, documentation, landing pages and applicable localized drafts. Keep store text plain and emoji-free. Run relevant project checks before redeploying affected services under the project's authorization. A Worker redeployment gives no permission to release an app.
4. Record a dated audit with evidence, changes, unresolved findings and follow-up dates. Report what passed, what was redeployed and verified, and what remains pending. Distinguish local edits from live changes.
