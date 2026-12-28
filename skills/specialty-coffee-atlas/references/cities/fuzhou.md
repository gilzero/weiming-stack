# Fuzhou · 福州咖啡图鉴

Use `apps/fuzhou` and `CoffeeFuzhou` in the [project workflow](../coffee-planet.md). Read `docs/content-strategy.md` and `CoffeeFuzhou/City/ChainContent.swift`.

Use the [Xiaohongshu workflow](../xiaohongshu.md) for discovery. For a street, try `福州 龙庭路附近`. For a business district, try `福州 东街口商圈`. If the street search is too broad, refine it to `福州 龙庭路附近 手冲咖啡`. Cross-check current service with WeChat or other local sources. To store an optional account ID, verify the shop profile and its own post for that address.

- Use Simplified Chinese first and English. Evaluate hours in `Asia/Shanghai`. Confirm the exact lane, building or counter, especially in 三坊七巷, 上下杭 and 烟台山. Describe local ingredients only when verified on the menu.
- Focus on local specialty shops and micro-roasteries. Exclude mass chains including Luckin, Cotti, Manner and M Stand. Avoid “indie” wording.
- Start with current WeChat ordering or official accounts, then shop-run Xiaohongshu posts within 90 days, tenant directories, Amap with recent Dianping activity, and dated local press. Require two independent closure signals. Record successful checks in `FZCatalogVerification` within 180 days.
- Contacts are optional. Store confirmed `wechatChannel`, `xiaohongshuHandle` or website details when available. Never infer an account from a visitor post. The derived `missingOfficialChannel` list tracks pending contacts. Its size does not determine eligibility.
- Store WGS-84 from an approved open source such as OpenStreetMap. Use `bun run content:amap` for a cross-check when configured. Account for GCJ-02 in the comparison. Never paste Amap coordinates into the catalog.
- Keep `place-ids.json` empty and skip Google matching. Serve only original or licensed Cloudflare Images, with accurate `sourceLabel`, authors and optional non-Google source link. Use the neutral missing-photo surface. The catalog check requires hosted coverage except for the existing named exemption in `scripts/content/check_catalogs.ts`. Remove that exemption when the café gains a photo or leaves the catalog.
