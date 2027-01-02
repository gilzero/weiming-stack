#!/usr/bin/env python3
# @file: check_place_pins.py
# @desc: verify place coordinates datum and credits
"""Offline QA for place atlas JSON catalogs: pins, datum offsets, freshness and photo rights.

Usage:
    python3 check_place_pins.py <places.json> [--max-age-days 180] [--as-of YYYY-MM-DD] [--json]

Standard library only, Python 3.9+, read-only. Checks duplicate IDs, coordinate bounds,
Haversine drift against reference pins (>50 m), likely WGS-84/GCJ-02 and WGS-84/BD-09
datum mix-ups in mainland China, stale or future verification dates, and third-party
photo credits.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
from pathlib import Path

EARTH_RADIUS_M = 6_371_000.0
PIN_DRIFT_LIMIT_M = 50.0
GCJ_A = 6_378_245.0
GCJ_EE = 0.00669342162296594323
BD_X_PI = math.pi * 3000.0 / 180.0
INACTIVE_STATUSES = {"closed", "permanently_closed", "retired"}


def is_finite_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


def in_mainland_china_bounds(lat: float, lng: float) -> bool:
    if not (18.0 <= lat <= 54.0 and 73.0 <= lng <= 135.5):
        return False
    # Exclude Taiwan, Hong Kong and Macau where GCJ-02 offset does not apply.
    if 21.8 <= lat <= 25.4 and 119.8 <= lng <= 122.1:
        return False
    if 22.14 <= lat <= 22.56 and 113.82 <= lng <= 114.45:
        return False
    return not (22.10 <= lat <= 22.22 and 113.52 <= lng <= 113.60)


def wgs84_to_gcj02(lat: float, lng: float) -> tuple[float, float]:
    if not in_mainland_china_bounds(lat, lng):
        return lat, lng
    x = lng - 105.0
    y = lat - 35.0
    dlat = (
        -100.0
        + 2.0 * x
        + 3.0 * y
        + 0.2 * y * y
        + 0.1 * x * y
        + 0.2 * math.sqrt(abs(x))
        + (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
        + (20.0 * math.sin(y * math.pi) + 40.0 * math.sin(y / 3.0 * math.pi)) * 2.0 / 3.0
        + (160.0 * math.sin(y / 12.0 * math.pi) + 320.0 * math.sin(y * math.pi / 30.0)) * 2.0 / 3.0
    )
    dlng = (
        300.0
        + x
        + 2.0 * y
        + 0.1 * x * x
        + 0.1 * x * y
        + 0.1 * math.sqrt(abs(x))
        + (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
        + (20.0 * math.sin(x * math.pi) + 40.0 * math.sin(x / 3.0 * math.pi)) * 2.0 / 3.0
        + (150.0 * math.sin(x / 12.0 * math.pi) + 300.0 * math.sin(x / 30.0 * math.pi)) * 2.0 / 3.0
    )
    rad_lat = math.radians(lat)
    magic = 1.0 - GCJ_EE * math.sin(rad_lat) ** 2
    sqrt_magic = math.sqrt(magic)
    dlat = (dlat * 180.0) / ((GCJ_A * (1.0 - GCJ_EE)) / (magic * sqrt_magic) * math.pi)
    dlng = (dlng * 180.0) / (GCJ_A / sqrt_magic * math.cos(rad_lat) * math.pi)
    return lat + dlat, lng + dlng


def gcj02_to_bd09(lat: float, lng: float) -> tuple[float, float]:
    z = math.sqrt(lng * lng + lat * lat) + 0.00002 * math.sin(lat * BD_X_PI)
    theta = math.atan2(lat, lng) + 0.000003 * math.cos(lng * BD_X_PI)
    return z * math.sin(theta) + 0.006, z * math.cos(theta) + 0.0065


def wgs84_to_bd09(lat: float, lng: float) -> tuple[float, float]:
    if not in_mainland_china_bounds(lat, lng):
        return lat, lng
    gcj_lat, gcj_lng = wgs84_to_gcj02(lat, lng)
    return gcj02_to_bd09(gcj_lat, gcj_lng)


def validate_catalog(
    catalog_path: Path, max_age_days: int = 180, as_of: dt.date | None = None
) -> dict[str, object]:
    today = as_of or dt.date.today()
    raw = json.loads(catalog_path.read_text(encoding="utf-8"))
    entries = raw.get("places", []) if isinstance(raw, dict) else raw
    if not isinstance(entries, list):
        raise TypeError("Catalog JSON must be a list or an object with a 'places' list.")

    issues: list[dict[str, str]] = []
    seen_ids: set[str] = set()

    def add(severity: str, place_id: str, rule: str, message: str) -> None:
        issues.append({"severity": severity, "id": place_id, "rule": rule, "message": message})

    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            add("error", f"#{index}", "invalid-entry", "Entry must be a JSON object.")
            continue
        place_id = str(entry.get("id") or f"#{index}")
        if not entry.get("id"):
            add("error", place_id, "missing-id", "Place entry is missing a stable 'id'.")
        elif place_id in seen_ids:
            add("error", place_id, "duplicate-id", f"Duplicate place id '{place_id}'.")
        else:
            seen_ids.add(place_id)

        lat = entry.get("lat")
        lng = entry.get("lng") if "lng" in entry else entry.get("lon")
        if not is_finite_number(lat) or not is_finite_number(lng):
            add("error", place_id, "missing-coordinates", "Finite numeric 'lat' and 'lng'/'lon' are required.")
        elif not (-90.0 <= float(lat) <= 90.0 and -180.0 <= float(lng) <= 180.0) or (float(lat) == 0.0 and float(lng) == 0.0):
            add("error", place_id, "invalid-coordinates", f"Suspicious coordinates ({lat}, {lng}).")
        else:
            f_lat, f_lng = float(lat), float(lng)
            ref_lat = entry.get("referenceLat")
            ref_lng = entry.get("referenceLng") if "referenceLng" in entry else entry.get("referenceLon")
            if is_finite_number(ref_lat) and is_finite_number(ref_lng):
                f_ref_lat, f_ref_lng = float(ref_lat), float(ref_lng)
                drift = haversine_m(f_lat, f_lng, f_ref_lat, f_ref_lng)
                if drift > PIN_DRIFT_LIMIT_M:
                    gcj_lat, gcj_lng = wgs84_to_gcj02(f_lat, f_lng)
                    rev_gcj_lat, rev_gcj_lng = wgs84_to_gcj02(f_ref_lat, f_ref_lng)
                    gcj_match = min(
                        haversine_m(gcj_lat, gcj_lng, f_ref_lat, f_ref_lng),
                        haversine_m(f_lat, f_lng, rev_gcj_lat, rev_gcj_lng),
                    )
                    bd_lat, bd_lng = wgs84_to_bd09(f_lat, f_lng)
                    rev_bd_lat, rev_bd_lng = wgs84_to_bd09(f_ref_lat, f_ref_lng)
                    bd_match = min(
                        haversine_m(bd_lat, bd_lng, f_ref_lat, f_ref_lng),
                        haversine_m(f_lat, f_lng, rev_bd_lat, rev_bd_lng),
                    )
                    if gcj_match <= PIN_DRIFT_LIMIT_M:
                        add(
                            "error",
                            place_id,
                            "wgs84-gcj02-mismatch",
                            f"Pin differs by {drift:.1f} m from reference and matches a WGS-84/GCJ-02 datum offset ({gcj_match:.1f} m after conversion).",
                        )
                    elif bd_match <= PIN_DRIFT_LIMIT_M:
                        add(
                            "error",
                            place_id,
                            "wgs84-bd09-mismatch",
                            f"Pin differs by {drift:.1f} m from reference and matches a WGS-84/BD-09 datum offset ({bd_match:.1f} m after conversion).",
                        )
                    else:
                        add(
                            "error",
                            place_id,
                            "pin-drift",
                            f"Pin differs by {drift:.1f} m from reference entrance (budget <= {int(PIN_DRIFT_LIMIT_M)} m).",
                        )

        status = str(entry.get("status") or "").strip().lower()
        is_inactive = status in INACTIVE_STATUSES or entry.get("retired") is True
        verified_at = entry.get("verifiedAt")
        if verified_at:
            try:
                verified_date = dt.date.fromisoformat(str(verified_at)[:10])
            except ValueError:
                add("error", place_id, "invalid-date", f"Invalid verifiedAt date {verified_at!r}; use YYYY-MM-DD.")
            else:
                age = (today - verified_date).days
                if age < 0:
                    add("error", place_id, "future-verified-date", f"verifiedAt date {verified_date} is in the future relative to {today}.")
                elif not is_inactive and age > max_age_days:
                    add("warning", place_id, "stale-verification", f"Last verified {age} days ago ({verified_date}); recheck active listings every {max_age_days} days.")
        elif not is_inactive:
            add("warning", place_id, "missing-verified-date", "Missing verifiedAt date.")

        photo_url = str(entry.get("photoUrl") or "")
        if photo_url.startswith(("http://", "https://")):
            has_credit = bool(str(entry.get("photoCredit") or "").strip())
            has_license = bool(str(entry.get("photoLicense") or entry.get("photoRights") or "").strip())
            if not (has_credit and has_license):
                add("error", place_id, "missing-photo-rights", "External photoUrl requires non-empty photoCredit and photoLicense/photoRights.")

    return {
        "catalog": str(catalog_path),
        "entries": len(entries),
        "errors": sum(1 for item in issues if item["severity"] == "error"),
        "warnings": sum(1 for item in issues if item["severity"] == "warning"),
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify place atlas coordinates, freshness and photo credits.")
    parser.add_argument("catalog", type=Path)
    parser.add_argument("--max-age-days", type=int, default=180)
    parser.add_argument("--as-of", type=str, help="Reference date YYYY-MM-DD")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not args.catalog.is_file():
        print(f"Missing catalog file: {args.catalog}", file=sys.stderr)
        return 2
    try:
        as_of = dt.date.fromisoformat(args.as_of) if args.as_of else None
    except ValueError:
        print(f"Invalid --as-of date {args.as_of!r}; expected YYYY-MM-DD.", file=sys.stderr)
        return 2
    try:
        result = validate_catalog(args.catalog, max_age_days=args.max_age_days, as_of=as_of)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, TypeError) as exc:
        print(f"Could not validate catalog {args.catalog}: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(
            f"Checked {result['entries']} place(s): {result['errors']} error(s), {result['warnings']} warning(s)."
        )
        for item in result["issues"]:
            print(f"  [{item['severity'].upper()}] {item['id']} ({item['rule']}): {item['message']}")
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
