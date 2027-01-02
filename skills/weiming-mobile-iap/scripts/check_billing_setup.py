#!/usr/bin/env python3
# @file: check_billing_setup.py
# @desc: audit StoreKit and Play Billing setups
"""Offline audit of .storekit configurations, StoreKit 2 and Play Billing code.

Usage:
    python3 check_billing_setup.py <project-dir> [--json]

Standard library only, Python 3.9+, read-only. Validates .storekit JSON product
definitions and scans Swift/Kotlin/Gradle/Version-Catalog files for legacy billing
APIs, missing Transaction.updates/finish() or acknowledgePurchase() handling, and
outdated Google Play Billing dependencies.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

SKIP_DIRS = {".git", ".build", "build", "DerivedData", "Pods", "Carthage", "node_modules", ".gradle", ".venv"}
BACKEND_SUFFIXES = {".ts", ".js", ".py", ".go", ".rs", ".rb"}
SERVER_PLAY_ACK = re.compile(r"purchases\.(?:subscriptions|products)\.acknowledge")


def audit_storekit_file(path: Path, rel: str, issues: list[dict[str, str]]) -> None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        issues.append({"severity": "high", "rule": "invalid-storekit-json", "path": rel, "message": f"Invalid .storekit JSON: {exc}"})
        return
    if not isinstance(data, dict):
        issues.append({"severity": "high", "rule": "invalid-storekit-json", "path": rel, "message": "Expected top-level JSON object in .storekit file."})
        return

    seen_ids: set[str] = set()
    for product in data.get("products", []):
        if not isinstance(product, dict):
            continue
        pid = product.get("productID")
        if not pid:
            issues.append({"severity": "high", "rule": "missing-product-id", "path": rel, "message": "Product entry missing productID."})
            continue
        if pid in seen_ids:
            issues.append({"severity": "high", "rule": "duplicate-product-id", "path": rel, "message": f"Duplicate productID '{pid}'."})
        seen_ids.add(pid)
        if not product.get("localizations"):
            issues.append({"severity": "medium", "rule": "missing-localization", "path": rel, "message": f"Product '{pid}' has no localizations."})

    for group in data.get("subscriptionGroups", []):
        if not isinstance(group, dict):
            continue
        subs = group.get("subscriptions", [])
        if not subs:
            issues.append({"severity": "medium", "rule": "empty-subscription-group", "path": rel, "message": f"Subscription group '{group.get('name', '?')}' has no subscriptions."})
        for sub in subs:
            if not isinstance(sub, dict):
                continue
            pid = sub.get("productID")
            if not pid:
                issues.append({"severity": "high", "rule": "missing-product-id", "path": rel, "message": "Subscription entry missing productID."})
                continue
            if pid in seen_ids:
                issues.append({"severity": "high", "rule": "duplicate-product-id", "path": rel, "message": f"Duplicate productID '{pid}'."})
            seen_ids.add(pid)
            if not sub.get("recurringSubscriptionPeriod"):
                issues.append({"severity": "high", "rule": "missing-subscription-period", "path": rel, "message": f"Subscription '{pid}' is missing recurringSubscriptionPeriod."})
            if not sub.get("localizations"):
                issues.append({"severity": "medium", "rule": "missing-localization", "path": rel, "message": f"Subscription '{pid}' has no localizations."})


def find_outdated_play_billing_versions(rel: str, text: str) -> list[str]:
    found: list[str] = []
    for match in re.finditer(r"com\.android\.billingclient:billing(?:-ktx)?\s*[:=]\s*['\"]?([0-7])\.", text):
        found.append(match.group(1))

    if rel.endswith(".toml"):
        versions: dict[str, str] = {}
        in_versions = False
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("["):
                in_versions = stripped == "[versions]"
                continue
            if in_versions:
                m = re.match(r"""^([A-Za-z0-9_.-]+)\s*=\s*['"]([^'"]+)['"]""", stripped)
                if m:
                    versions[m.group(1)] = m.group(2)

        for line in text.splitlines():
            if "com.android.billingclient" not in line:
                continue
            inline_ver = re.search(r"""\bversion\s*=\s*['"]([0-7])\.[^'"]*['"]""", line)
            if inline_ver:
                found.append(inline_ver.group(1))
                continue
            ref_match = re.search(r"""\bversion\.ref\s*=\s*['"]([^'"]+)['"]""", line)
            if ref_match:
                resolved = versions.get(ref_match.group(1), "")
                major = re.match(r"^([0-7])\.", resolved)
                if major:
                    found.append(major.group(1))

    return sorted(set(found))


def audit_project(project_dir: Path) -> dict[str, object]:
    issues: list[dict[str, str]] = []
    swift_texts: list[tuple[str, str]] = []
    android_texts: list[tuple[str, str]] = []
    gradle_texts: list[tuple[str, str]] = []
    backend_texts: list[str] = []
    storekit_count = 0

    for base, dirs, files in os.walk(project_dir):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        base_path = Path(base)
        for name in sorted(files):
            full = base_path / name
            rel = full.relative_to(project_dir).as_posix()
            if full.suffix == ".storekit":
                storekit_count += 1
                audit_storekit_file(full, rel, issues)
            elif full.suffix == ".swift":
                swift_texts.append((rel, full.read_text(encoding="utf-8", errors="replace")))
            elif full.suffix in (".kt", ".java"):
                android_texts.append((rel, full.read_text(encoding="utf-8", errors="replace")))
            elif name in ("build.gradle", "build.gradle.kts") or name.endswith(".versions.toml"):
                gradle_texts.append((rel, full.read_text(encoding="utf-8", errors="replace")))
            elif full.suffix in BACKEND_SUFFIXES:
                backend_texts.append(full.read_text(encoding="utf-8", errors="replace"))

    combined_swift = "\n".join(text for _, text in swift_texts)
    if "import StoreKit" in combined_swift:
        if re.search(r"\bSKPaymentQueue\b|\bappStoreReceiptURL\b", combined_swift):
            issues.append({"severity": "medium", "rule": "legacy-storekit-1", "path": str(project_dir), "message": "Uses legacy StoreKit 1 APIs (SKPaymentQueue/appStoreReceiptURL); prefer StoreKit 2."})
        uses_manual_sk2 = bool(re.search(r"\bProduct\.products\(|\.purchase\(", combined_swift))
        uses_sk2_views = bool(re.search(r"\b(?:SubscriptionStoreView|StoreView|ProductView)\b", combined_swift))
        if uses_manual_sk2 or uses_sk2_views:
            if "Transaction.updates" not in combined_swift:
                issues.append({"severity": "high", "rule": "missing-transaction-updates", "path": str(project_dir), "message": "StoreKit 2 purchase surface found without a launch-time Transaction.updates listener."})
            if (uses_manual_sk2 or "Transaction.updates" in combined_swift) and ".finish()" not in combined_swift:
                issues.append({"severity": "high", "rule": "missing-transaction-finish", "path": str(project_dir), "message": "StoreKit 2 purchases/updates found without calling transaction.finish() after entitlement delivery."})
            if uses_manual_sk2 and "AppStore.sync()" not in combined_swift and not uses_sk2_views:
                issues.append({"severity": "medium", "rule": "missing-restore-purchases", "path": str(project_dir), "message": "No AppStore.sync() restore flow found; App Review expects a visible Restore Purchases control."})

    combined_android = "\n".join(text for _, text in android_texts)
    combined_backend = "\n".join(backend_texts)
    has_server_play_ack = bool(SERVER_PLAY_ACK.search(combined_backend) or SERVER_PLAY_ACK.search(combined_android))
    if "BillingClient" in combined_android:
        if re.search(r"\bSkuDetails\b|\bquerySkuDetailsAsync\b", combined_android):
            issues.append({"severity": "high", "rule": "removed-sku-details", "path": str(project_dir), "message": "Uses removed SkuDetails API; migrate to ProductDetails and queryProductDetailsAsync."})
        if "launchBillingFlow" in combined_android:
            if not has_server_play_ack and not re.search(r"\b(?:acknowledgePurchase|consumeAsync|consumePurchase)\b", combined_android):
                issues.append({"severity": "high", "rule": "missing-play-acknowledgement", "path": str(project_dir), "message": "Play Billing purchase flow found without acknowledgePurchase/consumeAsync (or server-side purchases.*.acknowledge); Play auto-refunds unacknowledged purchases after 3 days."})
            if "queryPurchasesAsync" not in combined_android:
                issues.append({"severity": "medium", "rule": "missing-query-purchases", "path": str(project_dir), "message": "Play Billing purchase flow found without queryPurchasesAsync to reconcile pending purchases and restores on resume."})

    for rel, text in gradle_texts:
        for major in find_outdated_play_billing_versions(rel, text):
            issues.append({"severity": "high", "rule": "outdated-play-billing-library", "path": rel, "message": f"Google Play Billing Library {major}.x is past EOL; upgrade to Billing Library 8+."})

    return {
        "project": str(project_dir),
        "storekit_files": storekit_count,
        "high": sum(1 for item in issues if item["severity"] == "high"),
        "medium": sum(1 for item in issues if item["severity"] == "medium"),
        "low": sum(1 for item in issues if item["severity"] == "low"),
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit StoreKit 2 and Google Play Billing 8+ code and configs.")
    parser.add_argument("project_dir", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not args.project_dir.is_dir():
        print(f"Missing project directory: {args.project_dir}", file=sys.stderr)
        return 2
    result = audit_project(args.project_dir)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(
            f"Audited {result['storekit_files']} .storekit file(s): "
            f"{result['high']} high, {result['medium']} medium, {result['low']} low."
        )
        for item in result["issues"]:
            print(f"  [{item['severity'].upper()}] {item['path']} ({item['rule']}): {item['message']}")
    return 1 if result["high"] else 0


if __name__ == "__main__":
    sys.exit(main())
