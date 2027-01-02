# Adding cafés from Xiaohongshu (小红书)

Use Xiaohongshu to find overlooked branches, then verify each one under its city's rules. A popular note can identify a street worth exploring. Only evidence tied to the exact operator and location can qualify a café.

## 1. Choose a search area

Read the city profile and respect the requested area and target. For additions, record the starting active count. Use catalog coverage by area to choose where to look. Keep follow-ups on existing leads separate from fresh discovery so familiar shops do not steer the search.

Search manually in the signed-in browser, one query at a time.

1. **Start with geography alone.** Try `<city> <district>`, `<city> <business district>商圈`, `<city> <neighbourhood>` or `<city> <street>附近`. Use local place names. A commercial area can include many businesses. Avoid using a single mall, building or venue as the area.
2. **Refine only when useful.** If results are too broad, narrow the area or append one neutral coffee term from the table. If results repeat, try another street or a nearby neighbourhood within scope.
3. **Screen after discovery.** Keep shop, brand, parent company and venue names and aliases out of prompts, query templates and filters, including exclusions. Compare the names you find locally against the catalog, recent additions, pending leads and prior exclusions. Follow discovered public links directly.

| Search pass | Example category terms | Look for |
| --- | --- | --- |
| Find counters | 精品咖啡, 社区咖啡, 巷弄咖啡 | A sign, unit number or nearby street missing from the catalog |
| Establish craft | 手冲咖啡, 手沖咖啡, 自烘咖啡, 单品咖啡, SOE | A named coffee, roaster, current menu or brew method |
| Check recent activity | 咖啡新店, 咖啡试营业, 咖啡新開幕 | An opening date, relocation or evidence that a trial became regular service |

Adapt the city examples to the coverage gap and local writing system. Prioritize recent posts, usually within 90 days. Read the original note and its date, including the year. A repost, roundup, sponsorship or old visit republished today needs corroboration. Stop at the requested scope and report any shortfall.

Keep the session read-only. Never scrape, automate scrolling, contact users or interact with posts. If blocked by login, a challenge or a rate limit, stop that search. Continue with permitted sources and record the gap. An access failure says nothing about a shop's status.

## 2. Capture one record per physical branch

For each promising note, check the caption, location, sign, entrance and counter together. Split multi-stop guides into individual branches. Merge repeat sightings under one ID, preserving distinct source links. Compare names in both languages, previous addresses, units, floors and nearby pins. Route moves and corrections to the existing ID. Separate temporary events from permanent additions.

Use only unsigned public links in these forms, with the actual 24-character lowercase hexadecimal ID seen in the browser.

- `https://www.xiaohongshu.com/explore/<note-id>`
- `https://www.xiaohongshu.com/user/profile/<profile-id>`

Follow short links in the browser to identify the original page. Verify the clean link points to the intended public source before recording it. Never save short links, query strings, tokens, cookies, screenshots, downloaded photos or a visitor's personal contact information. Paraphrase observations in your own words.

Use the existing city register where available. Otherwise keep candidates in the city's ignored research folder and put durable findings in the dated audit. This fictional example shows the shared lead format. Replace the sample values and URLs before use.

```json
[
  {
    "id": "paper-kite-east",
    "name": "纸鸢咖啡东馆",
    "address": "示例路8号一楼",
    "status": "candidate",
    "attempts": 0,
    "sources": ["https://www.xiaohongshu.com/explore/0123456789abcdef11111111"],
    "note": "Checked 2026-12-10 via 示例市 示例路附近. Visitor post dated 2026-12-03 shows a filter menu. Check the branch menu for the beans served and who roasts them."
  }
]
```

Choose a stable lowercase `brand-area` ID. In `note`, record the exact search terms or how the link was supplied, date checked, post date or “unknown”, author role, observed facts and next check. Use `sources` for URLs. Include the active integer `wave` for Shanghai. Run the [offline lead check](coffee-planet.md#screen-xiaohongshu-leads) before intake. Reviews and research-only tasks stop before catalog changes.

| Status | Meaning and next action |
| --- | --- |
| `discovered` | A plausible location needs a precise address or identity. Keep partial details honest. |
| `candidate` | A distinct branch has a promising coffee offering. Run the specialty coffee check below. |
| `channel-verified` or `photo-verified` | Record the completed check and retain evidence for the other. Neither status alone qualifies a branch. |
| `deferred` | Give the missing evidence and a concrete reason to revisit. After two failed branch checks, move on until fresh evidence appears. |
| `rejected` | Record the exclusion, such as a mass chain, confirmed closure or event-only counter. Keep the reason to prevent repeat work. |

### Check specialty coffee before Step 3

Apply the [two-indicator check](../SKILL.md#check-specialty-coffee) to the exact counter, including leads with a verified account or photo. Record **PASS**, **DEFER** or **REJECT** in `note` with the date, what the branch serves and which entries in `sources` support each finding. Keep the existing status values. Only a **PASS** proceeds to Step 3. For the other outcomes use `deferred` with the missing evidence or `rejected` with the confirmed exclusion.

For example, a bakery's dated branch menu offering a named farm's lot on its regular V60 menu supports traceability and filter service. A visitor's picture of a dripper beside a cake needs more evidence. A confirmed dessert counter serving only instant coffee is excluded.

## 3. Verify each claim

| Evidence | What it can support |
| --- | --- |
| Visitor or editorial note | A lead, visual detail or dated visit. Independently verify service, prices, hours and any operator identity. |
| Operator profile and its own dated note | Follow the note's author link back to the same business profile. Match the street, unit, branch and current coffee service. Check whether later posts announce a move, break or closure. |
| Other first-party channel or venue directory | Confirm the exact location and permanent operation. Resolve conflicts with the latest branch-specific evidence. |
| Menu and counter photos | Identify an actual coffee or preparation. A photo of a bag alone cannot establish roasting on site. Verify regular hours independently of an event, host venue or trial period. |

Where the city accepts Xiaohongshu as an official channel, record the displayed **小红书号** as text, preserving leading zeroes. Never infer it from the nickname, profile URL ID, note ID or a visitor account. Keep the business profile and first-party branch post together with the observation date and what ties them to the branch. Omit the handle if uncertain. A verified website or other approved channel can satisfy the city's contact requirement. The coffee check still applies.

Confirm the pin from the city's approved open data. A geotag is a clue. Verify the photo separately under the city's rights and coverage rules. A public post or author credit alone grants no reuse rights. Keep external stories separate from official contacts and approved covers.

## 4. Admit and report

After the city's eligibility, service, channel, menu, location and photo checks pass, [recheck the coffee evidence](../SKILL.md#recheck-before-admission). Would a specialty coffee enthusiast deliberately visit this shop for its coffee alone? Record the specific order and both supporting indicators. Defer if the answer is unclear, even if the branch passed earlier.

Only then write original bilingual copy and add the permanent branch. Preserve the previous verification date on unresolved checks. Follow the city's intake or editing procedure, then [validate the change](coffee-planet.md#validate-locally). A research pass alone never triggers deployment.

Use this handoff at the end of a pass. Count each branch once, even when several posts or queries surfaced it.

| Record | Include |
| --- | --- |
| Coverage | Check date, area, exact searches including any refinements, unique branches reviewed |
| Outcomes | Already listed, updates, permanent additions, pending, deferred and rejected with reasons |
| Catalog | Starting count + permanent additions − retirements = ending count. Staged entries stay pending. |
| Follow-up | Unresolved branch ID, missing evidence, next check or area to try |
| Delivery | Audit path, checks run and any affected services verified live |
