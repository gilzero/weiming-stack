# Greater Taipei · 台北咖啡圖鑑

Use `apps/taipei` and `CoffeeTaipei` in the [project workflow](../coffee-planet.md). Read `docs/city-profile.md`, `docs/content-strategy.md` and `CoffeeTaipei/City/ChainContent.swift`.

Use the [Xiaohongshu workflow](../xiaohongshu.md) for discovery. Start with a district such as `台北 大安區`. Refine to `台北 大安區 手沖咖啡` if needed. Check the lane, floor and brand cap. Verify a website or Instagram independently.

- Cover Taipei and New Taipei. Use Taiwan Traditional Chinese first (捷運, 巷弄, 拿鐵, 手沖, 公休) and US English. Evaluate hours in `Asia/Taipei`. Check monthly closure rules, dated exceptions and late-night intervals.
- Require independent, locally owned or founder-run specialty venues. Limit each brand to two distinct flagship neighbourhoods and one Editor’s Pick. Exclude Blue Bottle, % Arabica, Louisa, cama, 85°C and other local chain-guard matches.
- Verify a café-owned website or browser-confirmed Instagram. Verify shop-operated order portals against their official links. Check current branch lists. Taipei 101, Huashan 1914 and Songshan Cultural and Creative Park directories can corroborate a unit. Record successful checks in `TPCatalogVerification` within 180 days.
- Require two independent closure signals or a confirmed omission from the brand's complete current list. Check for relocation before retiring a branch.
- Run `bun run content:pins` for OpenStreetMap Nominatim with country code `tw`. Check Taipei or New Taipei open address data and TGOS where appropriate. Confirm lane, alley, number and floor. Preserve real co-located pins.
- Each café requires a unique operational Place ID and a credited hosted photo. Check the branch manually before accepting a match. Never reuse a Place ID for a second café.
