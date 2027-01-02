# Coordinate systems, freshness and catalog verification

## 1. WGS-84 vs. GCJ-02 vs. BD-09 pin reconciliation

- **WGS-84** is the global GPS and OpenStreetMap standard. Store canonical pins in WGS-84 unless a project explicitly documents a single regional datum.
- **GCJ-02** (used by Amap/Gaode, Tencent Maps, Apple Maps China tiles) applies a non-linear offset of roughly **50–700 meters** across mainland China (outside Hong Kong, Macau and Taiwan). Copying a GCJ-02 pin straight into a WGS-84 dataset silently drops readers several blocks from the entrance.
- **BD-09** (Baidu Maps) applies an additional offset on top of GCJ-02.
- **Entrance target:** Aim within **50 m** of the actual pedestrian entrance (not the geometric centroid of a large temple complex or park). When a site spans multiple gates, document which gate the pin targets.

## 2. Catalog JSON shape supported by `check_place_pins.py`

Pass either a JSON array of place objects or `{ "places": [ ... ] }`:

```json
{
  "places": [
    {
      "id": "west-lake-temple",
      "name": "West Lake Pavilion",
      "lat": 30.2512,
      "lng": 120.1489,
      "referenceLat": 30.2513,
      "referenceLng": 120.1490,
      "verifiedAt": "2026-12-10",
      "photoUrl": "https://example.org/photos/gate.jpg",
      "photoCredit": "Photographer Name",
      "photoLicense": "CC-BY-4.0"
    }
  ]
}
```

- `lat` + `lng` (or `lon`), and optional `referenceLat` + `referenceLng` (or `referenceLon`): an independent benchmark pin (e.g. from an open dataset or field GPS reading). The checker flags drift **> 50 m** and automatically tests whether a mainland China discrepancy matches a WGS-84 ↔ GCJ-02 or WGS-84 ↔ BD-09 datum mismatch.
- `verifiedAt` (optional, `YYYY-MM-DD`): checked against `--max-age-days` (default 180 days) for active listings; future dates fail as errors, and retired/permanently closed entries (`status` in `closed`, `permanently_closed`, `retired`) skip staleness warnings.
- `photoUrl` (optional): if external (`http://` or `https://`), requires non-empty `photoCredit` and `photoLicense` (or `photoRights`).

## 3. Closure and retirement checklist

Before retiring a site from an active guide:
1. Confirm the exact site identity (address + gate/unit + operator), ruling out a renovation or nearby relocation.
2. Verify closure with at least one dated first-party/municipal notice or two independent current local sources.
3. Update dependent walks, district summaries, map clusters, counts and localized drafts.
4. Keep the retired ID in the project's rejection/retirement ledger so future discovery passes do not re-add the closed entry.
