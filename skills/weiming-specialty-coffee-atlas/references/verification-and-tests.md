# Verification records and tests

## Separate successful verification from attempts

Key the last successful verification by stable café ID. Store the actual city-local date (`yyyy-MM-dd`) and nonempty source types. Keep the branch, dated evidence links and what each establishes in the permitted audit record. Keep restricted platform values and signed URLs out of tracked notes.

| Outcome | Verification ledger | Dated audit |
| --- | --- | --- |
| Current service confirmed at the listed address | Update date and sources together | Record the evidence and any unconfirmed details |
| Only an account, photo, pin or schedule checked | Preserve the last successful verification | Record exactly what was checked |
| Failed, inconclusive or temporarily closed | Preserve the last successful verification, even if stale | Record the attempt, result and next check |
| New candidate without confirmed service | Keep out of the active ledger | Track as pending |
| Confirmed retirement | Remove the active record | Retain the evidence and retired ID |

A check that cannot confirm service must leave stale content visible to the freshness test. Avoid resetting dates in bulk.

## Enforce shrinking exception lists

Use these checks only where city policy forbids new exceptions. An optional contact field may have a separate informational backlog. For Coffee Planet, run the [Git comparison](coffee-planet.md#check-channel-exceptions) alongside the city tests.

1. Derive the actual gaps from active records using the city's accepted channels. Compare that set with the current declared exceptions. Equality catches missing, removed and resolved entries.
2. Independently compare declared IDs with the **previous approved** exception set from the review base or a trusted snapshot. Require a subset. Comparing counts misses equal-size substitutions. Rebuilding the baseline from the proposed changes defeats the check.
3. Keep the approved set empty once all gaps are resolved. After each accepted reduction, use the reduced set for the next review so resolved gaps cannot return. Treat a missing baseline as an unresolved check.

In Swift Testing, supply three independently obtained sets of café IDs.

```swift
#expect(declaredGaps == actualGaps)
#expect(declaredGaps.isSubset(of: approvedGaps))
```

With approved IDs `{a, b}`, accept `{b}` when only that gap remains. Reject `{b, c}` even when the declared list matches the data. After approving `{b}`, reject a return of `a`.

## Other regression cases

| Check | Reject |
| --- | --- |
| Freshness | Invalid or future dates, missing sources, missing or orphaned records, age outside 0 through the local limit (usually 180 days) |
| Identity | Duplicate IDs, retired ID reuse, or dangling recent IDs, walk stops, quiz links and suggestions |
| Eligibility | Locally excluded chains, excess branches or duplicate brand picks |
| Photos | Wrong-branch or rejected matches, missing required coverage, orphan mappings, stale exceptions and invalid cover indices |
| Editorial | Missing languages, mismatched facts, hours repeated in prose, or unsubstantiated claims |
| Hours | Implausible daily totals, mishandled overnight intervals, exceptions or daylight saving, or treating unknown hours as open |
| Pins | An unverified coordinate system or an unexplained duplicate address and pin. Allow verified co-located shops. |

Use deterministic dates in unit tests for the boundary day and the day after. Also check the real catalog against today's city-local date to surface stale evidence.
