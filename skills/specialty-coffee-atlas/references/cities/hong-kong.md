# Hong Kong · 香港咖啡圖鑑

Use `apps/hk` and `CoffeeHK` in the [project workflow](../coffee-planet.md). Read `docs/content-strategy.md`, especially the ownership decisions in section 8, and `CoffeeHK/City/ChainContent.swift`.

Use the [Xiaohongshu workflow](../xiaohongshu.md) for discovery. Start with a neighbourhood such as `香港 深水埗`. Refine to `香港 深水埗 手沖咖啡` if needed. Compare floor and building numbers. Confirm a website or Instagram before adding a branch.

- Write Traditional Chinese with Hong Kong vocabulary and English. Evaluate schedules in `Asia/Hong_Kong`, including next-day closes. Give MTR exits, tram stops, Light Rail or ferry piers where useful.
- Specialty craft determines eligibility. NOC, Fineprint, Elephant Grounds, The Coffee Academïcs, % Arabica, Omotesando Koffee and Café Kitsuné may qualify with no arbitrary scale or branch cap. Avoid “indie” framing. Apply local exclusions including Blue Bottle, Pacific Coffee, Grid Coffee and mass commercial chains.
- For new listings confirm the operator's website or Instagram and the exact branch on the current brand list. Update `HKCatalogVerification` only on successful verification within the 180-day window. Its existing `missingOfficialChannel` exceptions can only shrink. Picks need a verified channel and photo.
- For closures require two independent signals. Resolve conflicts between the website and recent social activity. Recheck temporary closures at the next release and remove if still closed. Useful corroboration includes mall directories, dated OpenRice, HK01, SCMP and Time Out Hong Kong.
- Use the Hong Kong Government Address Lookup Service (ALS). Check the building number and a score of at least 60. For a correction, require an open-data match within 120 m of the map cross-check. Industrial buildings and shared entrances need unit-level review.
- For a report without writes, run `bun scripts/content/geocode_pins.ts --city hk --google --only=<id>` from the root. The app's `bun run content:pins` includes `--apply` and can edit the catalog.
- Each active café needs both a verified Place ID and a hosted photo with credit. Preserve source links and rights records. Remove both mappings on retirement.
