# Shanghai · 上海咖啡图鉴

Use `apps/shanghai` and `CoffeeSH` in the [project workflow](../coffee-planet.md). Read `AGENTS.md`, `docs/research/README.md`, `docs/city-profile.md` and `docs/content-strategy.md` before research.

Use the [Xiaohongshu workflow](../xiaohongshu.md) for discovery. Start with a district such as `上海 长宁`. Refine to `上海 长宁 手冲咖啡` if needed. Use the existing wave register. Separate the business profile and branch post from visitor discoveries.

## Search and verify

- **Limit every external search to geography and optional coffee categories**, including closure checks, maps and exclusions. Never query shop, brand, parent company or venue names or aliases. Follow discovered public links directly. Compare names and IDs locally with the lead register and existing listings.
- Avoid `places:match` and online Amap audits because they send café names. Use `bun run content:audit --offline` for static and direct-link checks. Inspect address queries with `bun run content:pins --dry-run` and use only permitted geographic terms.
- Inspect Xiaohongshu manually in a signed-in browser, one search at a time. Save unsigned public profile and post links without query strings. Inspect credited images in memory. Keep `photoStoryURL` separate from official contacts.
- Accept a verified website, Instagram, official WeChat channel or shop-run Xiaohongshu account. For `xiaohongshuHandle`, confirm the business profile and a first-party post naming the address. Store both links and dated service evidence in the audit. Record successful checks in `SHCatalogVerification` within 180 days.
- Use Simplified Chinese and English, `Asia/Shanghai` time and China-local coffee vocabulary. Judge specialty flagships such as Grid Coffee, Blue Bottle or % Arabica by craft and branch quality. Apply the local chain guard. Avoid “indie” wording.
- Verify the precise unit and OpenStreetMap WGS-84 pin. Account for GCJ-02 in comparisons. Keep a relocated café's ID. Require two independent closure signals or verified omission from a complete current brand list. Record pedestrian routes in itinerary order.
- If service is proven but regular hours are unknown, use the supported unconfirmed schedule with an HTTPS evidence URL. Exclude these cafés from walks and Editor’s Picks. Never infer hours from the host building.
- Each branch requires a verified Place ID. For every unhosted café, review and credit the live gallery frame and keep its zero-based index (0–9) in `workers/photos/cities/shanghai/index.ts` under `liveCoverIndices`. Remove that entry when hosting or retiring the café.

## Requested research waves

Run `bun run wave status` and `bun run wave list` before intake. Follow the research guide for `wave intake`, `wave stage`, `wave preview` and `wave apply`. For `red`, use the displayed 小红书号, with the business profile in `proof.operator` and its dated branch note in `proof.service`. Preview before applying. Only verified permanent additions count toward the 20-location wave target. Defer unresolved leads. Apply already advances the catalog revision.

For a pending branch, use the address correction procedure in the Coffee Planet repository at `apps/shanghai/docs/research/README.md` under “Correct an address” with the original ID and evidence. A deferred branch needs a fresh URL and a verified channel or photo to reopen. Keep failure counts cumulative. Review staged and retired matches before intake.

Run `bun run wave:test` and the city's documented completion checks. Follow the [project workflow](../coffee-planet.md#redeploy-changed-workers) for affected Workers. Begin another wave only when the active goal calls for it.
