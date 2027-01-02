# @file: test_new_skills_scripts.py
# @desc: unit tests for bundled skill scripts
from __future__ import annotations

import json
import plistlib
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"


def make_png(
    width: int,
    height: int,
    *,
    alpha: bool = False,
    extra_chunks: list[tuple[bytes, bytes]] | None = None,
) -> bytes:
    color_type = 6 if alpha else 2
    ihdr_data = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    chunks = [b"IHDR", ihdr_data]
    out = bytearray(b"\x89PNG\r\n\x1a\n")
    out.extend(struct.pack(">I", len(ihdr_data)) + chunks[0] + chunks[1] + b"\x00\x00\x00\x00")
    for ctype, payload in extra_chunks or []:
        out.extend(struct.pack(">I", len(payload)) + ctype + payload + b"\x00\x00\x00\x00")
    out.extend(struct.pack(">I", 0) + b"IDAT" + b"\x00\x00\x00\x00")
    out.extend(struct.pack(">I", 0) + b"IEND" + b"\x00\x00\x00\x00")
    return bytes(out)


def run_script(rel_script: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SKILLS / rel_script), *args],
        capture_output=True,
        text=True,
        check=False,
    )


class NewSkillsScriptsTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_android_store_assets_validator(self) -> None:
        play = self.tmp / "play"
        (play / "default-language.txt").parent.mkdir(parents=True, exist_ok=True)
        (play / "default-language.txt").write_text("en-US\n")
        locale = play / "listings" / "en-US"
        (locale / "graphics/feature-graphic").mkdir(parents=True)
        (locale / "graphics/icon").mkdir(parents=True)
        (locale / "graphics/phone-screenshots").mkdir(parents=True)
        (locale / "graphics/tablet-screenshots").mkdir(parents=True)
        (locale / "title.txt").write_text("Focus Note")
        (locale / "short-description.txt").write_text("Fast local notes for daily work.")
        (locale / "graphics/feature-graphic/banner.png").write_bytes(make_png(1024, 500))
        (locale / "graphics/icon/icon.png").write_bytes(make_png(512, 512, alpha=True))
        (locale / "graphics/phone-screenshots/01.png").write_bytes(make_png(1080, 1920))
        (locale / "graphics/phone-screenshots/02.png").write_bytes(make_png(1080, 1920))
        for idx in range(1, 3):
            (locale / f"graphics/tablet-screenshots/0{idx}.png").write_bytes(make_png(1600, 2560))

        # Secondary locale with text only should inherit graphics with warnings, not errors.
        zh = play / "listings" / "zh-CN"
        zh.mkdir(parents=True)
        (zh / "title.txt").write_text("专注笔记")

        ok = run_script(
            "weiming-android-store-assets/scripts/check_play_assets.py", str(play), "--json"
        )
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertEqual(json.loads(ok.stdout)["errors"], 0)

        # --strict-tablet must require >= 4 tablet screenshots.
        strict_fail = run_script(
            "weiming-android-store-assets/scripts/check_play_assets.py",
            str(play),
            "--strict-tablet",
            "--json",
        )
        self.assertEqual(strict_fail.returncode, 1)
        self.assertIn("at least 4 tablet", strict_fail.stdout)
        for idx in range(3, 5):
            (locale / f"graphics/tablet-screenshots/0{idx}.png").write_bytes(make_png(1600, 2560))
        strict_ok = run_script(
            "weiming-android-store-assets/scripts/check_play_assets.py",
            str(play),
            "--strict-tablet",
            "--json",
        )
        self.assertEqual(strict_ok.returncode, 0, strict_ok.stdout)

        # Detect tRNS after a large (>4 KB) iCCP chunk AND #1 prohibited copy.
        trns_png = make_png(
            1024, 500, extra_chunks=[(b"iCCP", b"x" * 5000), (b"tRNS", b"\x00\x00")]
        )
        (locale / "graphics/feature-graphic/banner.png").write_bytes(trns_png)
        (locale / "title.txt").write_text("A" * 35)
        (locale / "short-description.txt").write_text("The #1 note app")
        bad = run_script(
            "weiming-android-store-assets/scripts/check_play_assets.py", str(play), "--json"
        )
        self.assertEqual(bad.returncode, 1)
        payload = json.loads(bad.stdout)
        messages = " ".join(i["message"] for i in payload["issues"])
        self.assertIn("alpha channel", messages)
        self.assertIn("limit 30", messages)
        self.assertIn("promotional phrase", messages)

    def test_apple_on_device_ai_inspector(self) -> None:
        app = self.tmp / "ai-app"
        (app / "Classifier.mlpackage").mkdir(parents=True)
        (app / "Classifier.mlpackage" / "weights.bin").write_bytes(b"\x00" * 1024)
        (app / "Summary.swift").write_text(
            "import FoundationModels\nimport Speech\n"
            "func run() async {\n"
            "    let s = LanguageModelSession()\n"
            "    _ = SpeechTranscriber.self\n"
            '    _ = try? await self.s.streamResponse(to: "hi")\n'
            "}\n"
        )
        bad = run_script(
            "weiming-apple-on-device-ai/scripts/inspect_ml_assets.py", str(app), "--json"
        )
        self.assertEqual(bad.returncode, 1, bad.stdout + bad.stderr)
        payload = json.loads(bad.stdout)
        self.assertEqual(len(payload["models"]), 1)
        rules = {f["rule"] for f in payload["findings"]}
        self.assertIn("foundation-models-no-availability", rules)
        self.assertIn("missing-speech-usage-string", rules)
        self.assertIn("swallowed-ai-error", rules)

        # Modern Xcode pbxproj INFOPLIST_KEY_* + availability check should pass with exit 0.
        (app / "App.xcodeproj").mkdir()
        (app / "App.xcodeproj/project.pbxproj").write_text(
            'INFOPLIST_KEY_NSSpeechRecognitionUsageDescription = "Transcribe notes";\n'
        )
        (app / "Summary.swift").write_text(
            "import FoundationModels\nimport Speech\n"
            "func run() async throws {\n"
            "    guard case .available = SystemLanguageModel.default.availability else { return }\n"
            "    let s = LanguageModelSession()\n"
            "    _ = SpeechTranscriber.self\n"
            '    _ = try await s.respond(to: "hi")\n'
            "}\n"
        )
        ok = run_script(
            "weiming-apple-on-device-ai/scripts/inspect_ml_assets.py", str(app), "--json"
        )
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertEqual(json.loads(ok.stdout)["high"], 0)

    def test_wechat_release_preflight(self) -> None:
        # Mini Program with miniprogramRoot and packOptions.ignore
        mp = self.tmp / "mini"
        (mp / "miniprogram/pages/home").mkdir(parents=True)
        (mp / "project.config.json").write_text(
            json.dumps(
                {
                    "appid": "wx1234567890abcdef",
                    "miniprogramRoot": "miniprogram/",
                    "packOptions": {"ignore": [{"type": "suffix", "value": ".tmpbin"}]},
                }
            )
        )
        (mp / "miniprogram/app.json").write_text(json.dumps({"pages": ["pages/home/index"]}))
        (mp / "miniprogram/pages/home/index.js").write_text("Page({ onLoad() {} })\n")
        (mp / "miniprogram/ignored.tmpbin").write_bytes(b"\x00" * (3 * 1024 * 1024))
        ok = run_script("weiming-wechat-release/scripts/preflight_wechat.py", str(mp), "--json")
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)

        # Mini Game with 6 MB asset subpackage (valid since Mini Games only cap main 4 MB / total 30 MB)
        mg = self.tmp / "minigame"
        (mg / "subassets").mkdir(parents=True)
        (mg / "project.config.json").write_text(json.dumps({"appid": "wx1234567890abcdef"}))
        (mg / "game.json").write_text(
            json.dumps({"subpackages": [{"name": "a", "root": "subassets"}]})
        )
        (mg / "game.js").write_text("console.log('game');\n")
        (mg / "subassets/pack.bin").write_bytes(b"\x00" * (6 * 1024 * 1024))
        mg_ok = run_script("weiming-wechat-release/scripts/preflight_wechat.py", str(mg), "--json")
        self.assertEqual(mg_ok.returncode, 0, mg_ok.stdout + mg_ok.stderr)

        # Failure cases: placeholder appid, leaked key, WXML privacy button, http:// request
        (mp / "project.config.json").write_text(
            json.dumps({"appid": "touristappid", "miniprogramRoot": "miniprogram/"})
        )
        (mp / "private.wx123.key").write_text("SECRET")
        (mp / "miniprogram/pages/home/index.wxml").write_text(
            '<button open-type="getPhoneNumber">Sign in</button>\n'
        )
        (mp / "miniprogram/pages/home/index.js").write_text(
            'wx.request({ url: "http://localhost:3000/api" })\n'
        )
        bad = run_script("weiming-wechat-release/scripts/preflight_wechat.py", str(mp), "--json")
        self.assertEqual(bad.returncode, 1)
        rules = {i["rule"] for i in json.loads(bad.stdout)["issues"]}
        self.assertIn("placeholder-appid", rules)
        self.assertIn("upload-key-in-repo", rules)
        self.assertIn("privacy-authorize-missing", rules)
        self.assertIn("insecure-request-url", rules)

    def test_sveltekit_cloudflare_auditor(self) -> None:
        web = self.tmp / "worker-app"
        (web / "src").mkdir(parents=True)
        (web / "wrangler.jsonc").write_text(
            '{\n  // Worker config\n  "name": "demo",\n  "observability": true,\n}\n'
        )
        (web / "package.json").write_text(
            json.dumps({"scripts": {"deploy": "bun run wrangler deploy"}, "dependencies": {}})
        )
        (web / "tsconfig.json").write_text(
            json.dumps(
                {
                    "compilerOptions": {
                        "strict": True,
                        "noUncheckedIndexedAccess": True,
                        "noImplicitReturns": True,
                    }
                }
            )
        )
        (web / ".gitignore").write_text(".env*\n")
        (web / "src/Page.svelte").write_text(
            "<script lang='ts'>\n// Note: any comment here is fine\nexport const ok = true;\n</script>\n"
            "<p>Status: any pending items</p>\n"
        )
        ok = run_script(
            "weiming-sveltekit-cloudflare/scripts/check_worker_project.py", str(web), "--json"
        )
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertEqual(json.loads(ok.stdout)["issues"], [])

        (web / "package.json").write_text(
            json.dumps({"scripts": {"db:push": "drizzle-kit push"}, "dependencies": {"next": "15"}})
        )
        (web / "src/Page.svelte").write_text(
            "<script lang='ts'>\nconst x = 1 as any;\ntry {\n  run();\n} catch {\n}\n</script>\n"
        )
        bad = run_script(
            "weiming-sveltekit-cloudflare/scripts/check_worker_project.py", str(web), "--json"
        )
        self.assertEqual(bad.returncode, 1)
        rules = {i["rule"] for i in json.loads(bad.stdout)["issues"]}
        self.assertIn("drizzle-push-script", rules)
        self.assertIn("nextjs-forbidden", rules)
        self.assertIn("ts-any", rules)
        self.assertIn("silent-catch", rules)

    def test_apple_cli_bootstrap_privacy_auditor(self) -> None:
        ios = self.tmp / "ios-app"
        (ios / "App.xcodeproj").mkdir(parents=True)
        # Ordinary model property `note.creationDate` must NOT trigger FileTimestamp false positive.
        (ios / "App.swift").write_text(
            "struct Note { let creationDate: Date }\n"
            "let d = note.creationDate\n"
            'let v = UserDefaults.standard.bool(forKey: "ok")\n'
        )
        (ios / "App.xcodeproj/project.pbxproj").write_text(
            "INFOPLIST_KEY_ITSAppUsesNonExemptEncryption = NO;\n"
        )
        # Empty NSPrivacyAccessedAPITypeReasons must fail.
        empty_manifest = {
            "NSPrivacyAccessedAPITypes": [
                {
                    "NSPrivacyAccessedAPIType": "NSPrivacyAccessedAPICategoryUserDefaults",
                    "NSPrivacyAccessedAPITypeReasons": [],
                }
            ]
        }
        (ios / "PrivacyInfo.xcprivacy").write_bytes(plistlib.dumps(empty_manifest))
        (ios / "AuthKey_TEST.p8").write_text("PRIVATE KEY")
        bad = run_script(
            "weiming-apple-cli-bootstrap/scripts/audit_privacy_manifest.py", str(ios), "--json"
        )
        self.assertEqual(bad.returncode, 1)
        bad_payload = json.loads(bad.stdout)
        rules = {i["rule"] for i in bad_payload["issues"]}
        self.assertIn("empty-privacy-reasons", rules)
        self.assertIn("signing-secret-in-repo", rules)
        self.assertNotIn(
            "NSPrivacyAccessedAPICategoryFileTimestamp", bad_payload["used_categories"]
        )

        (ios / "AuthKey_TEST.p8").unlink()
        valid_manifest = {
            "NSPrivacyAccessedAPITypes": [
                {
                    "NSPrivacyAccessedAPIType": "NSPrivacyAccessedAPICategoryUserDefaults",
                    "NSPrivacyAccessedAPITypeReasons": ["CA92.1"],
                }
            ]
        }
        (ios / "PrivacyInfo.xcprivacy").write_bytes(plistlib.dumps(valid_manifest))
        ok = run_script(
            "weiming-apple-cli-bootstrap/scripts/audit_privacy_manifest.py", str(ios), "--json"
        )
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertEqual(json.loads(ok.stdout)["issues"], [])

    def test_mobile_iap_auditor(self) -> None:
        iap = self.tmp / "iap-app"
        (iap / "gradle").mkdir(parents=True)
        (iap / "Products.storekit").write_text(
            json.dumps(
                {
                    "products": [
                        {"productID": "pro.once", "localizations": [{"locale": "en_US"}]},
                        {"productID": "pro.once", "localizations": [{"locale": "en_US"}]},
                    ],
                    "subscriptionGroups": [
                        {
                            "name": "Pro",
                            "subscriptions": [
                                {"productID": "pro.monthly", "recurringSubscriptionPeriod": "P1M"}
                            ],
                        }
                    ],
                }
            )
        )
        # Declarative SubscriptionStoreView still needs launch-time Transaction.updates.
        (iap / "Paywall.swift").write_text(
            'import StoreKit\nvar body: some View { SubscriptionStoreView(groupID: "Pro") }\n'
        )
        (iap / "gradle/libs.versions.toml").write_text(
            '[versions]\nbilling = "7.1.1"\n[libraries]\n'
            'play-billing = { group = "com.android.billingclient", name = "billing-ktx", version.ref = "billing" }\n'
        )
        bad = run_script("weiming-mobile-iap/scripts/check_billing_setup.py", str(iap), "--json")
        self.assertEqual(bad.returncode, 1)
        rules = {i["rule"] for i in json.loads(bad.stdout)["issues"]}
        self.assertIn("duplicate-product-id", rules)
        self.assertIn("missing-localization", rules)
        self.assertIn("missing-transaction-updates", rules)
        self.assertIn("outdated-play-billing-library", rules)

    def test_apple_system_surfaces_auditor(self) -> None:
        surf = self.tmp / "surfaces"
        surf.mkdir()
        # Live Activity-only target must NOT trigger missing-widget-container-background.
        (surf / "LiveActivity.swift").write_text(
            "import WidgetKit\nimport ActivityKit\n"
            "struct Live: ActivityAttributes {}\n"
            'let defaults = UserDefaults(suiteName: "group.com.example.typo")\n'
            "func bad(u: URL) { _ = try? Data(contentsOf: u) }\n"
        )
        (surf / "Info.plist").write_bytes(plistlib.dumps({"NSSupportsLiveActivities": False}))
        (surf / "App.entitlements").write_bytes(
            plistlib.dumps({"com.apple.security.application-groups": ["group.com.example.a"]})
        )
        # Empty widget entitlements must still be flagged as mismatched-app-groups.
        (surf / "Ext.entitlements").write_bytes(
            plistlib.dumps({"com.apple.security.application-groups": []})
        )
        bad = run_script(
            "weiming-apple-system-surfaces/scripts/audit_surfaces.py", str(surf), "--json"
        )
        self.assertEqual(bad.returncode, 1)
        rules = {i["rule"] for i in json.loads(bad.stdout)["issues"]}
        self.assertIn("missing-live-activities-plist-key", rules)
        self.assertIn("mismatched-app-groups", rules)
        self.assertIn("undeclared-app-group", rules)
        self.assertIn("sync-fetch-in-widget", rules)
        self.assertNotIn("missing-widget-container-background", rules)

    def test_china_app_compliance_auditor(self) -> None:
        cn = self.tmp / "cn-app"
        (cn / "miniprogram").mkdir(parents=True)
        (cn / "project.config.json").write_text(json.dumps({"miniprogramRoot": "miniprogram/"}))
        (cn / "miniprogram/app.json").write_text("{}")
        # README.md mentioning privacy policy must NOT suppress missing-privacy-policy-cue.
        (cn / "README.md").write_text("See privacy policy in app.\n")
        (cn / "miniprogram/auth.ts").write_text(
            "export function signIn() { fetch('https://api.deepseek.com/chat/completions') }\n"
        )
        bad = run_script(
            "weiming-china-app-compliance/scripts/audit_china_compliance.py", str(cn), "--json"
        )
        self.assertEqual(bad.returncode, 1)
        bad_payload = json.loads(bad.stdout)
        self.assertTrue(bad_payload["is_wechat"])
        rules = {i["rule"] for i in bad_payload["issues"]}
        self.assertIn("missing-privacy-policy-cue", rules)
        self.assertIn("missing-account-deletion", rules)
        self.assertIn("aigc-declaration-required", rules)
        self.assertIn("wechat-ugc-moderation-missing", rules)

        # Localized strings (.xcstrings / strings.xml) with 10-digit -1X ICP must be detected.
        (cn / "Localizable.xcstrings").write_text(
            json.dumps({"strings": {"icp": {"value": "粤ICP备2026000001号-1X 隐私政策 注销账号"}}})
        )
        (cn / "miniprogram/compliance.ts").write_text(
            "wx.requirePrivacyAuthorize({}); msgSecCheck();\n"
        )
        ok = run_script(
            "weiming-china-app-compliance/scripts/audit_china_compliance.py", str(cn), "--json"
        )
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        ok_payload = json.loads(ok.stdout)
        self.assertEqual(ok_payload["icp_numbers_found"], ["粤ICP备2026000001号-1X"])

    def test_place_atlas_pin_and_datum_checker(self) -> None:
        catalog = self.tmp / "places.json"
        # Shanghai WGS-84 (31.2304, 121.4737):
        # GCJ-02 ≈ (31.22848, 121.47824), BD-09 ≈ (31.23453, 121.48473)
        catalog.write_text(
            json.dumps(
                {
                    "places": [
                        {
                            "id": "good-site",
                            "lat": 31.2304,
                            "lon": 121.4737,
                            "referenceLat": 31.23045,
                            "referenceLon": 121.47375,
                            "verifiedAt": "2026-12-20",
                            "photoUrl": "https://example.org/a.jpg",
                            "photoCredit": "Jane",
                            "photoLicense": "CC-BY-4.0",
                        },
                        {
                            "id": "retired-site",
                            "status": "permanently_closed",
                            "lat": 31.2304,
                            "lng": 121.4737,
                            "verifiedAt": "2024-01-01",
                        },
                        {
                            "id": "datum-gcj",
                            "lat": 31.2304,
                            "lng": 121.4737,
                            "referenceLat": 31.22848,
                            "referenceLng": 121.47824,
                            "verifiedAt": "2025-01-01",
                            "photoUrl": "https://example.org/b.jpg",
                        },
                        {
                            "id": "datum-bd09",
                            "lat": 31.2304,
                            "lng": 121.4737,
                            "referenceLat": 31.23453,
                            "referenceLng": 121.48473,
                            "verifiedAt": "2028-05-01",
                        },
                        {
                            "id": "bool-coords",
                            "lat": True,
                            "lng": False,
                            "verifiedAt": "2026-12-20",
                        },
                    ]
                }
            )
        )
        res = run_script(
            "weiming-place-atlas-curation/scripts/check_place_pins.py",
            str(catalog),
            "--as-of",
            "2027-01-02",
            "--json",
        )
        self.assertEqual(res.returncode, 1)
        issues = json.loads(res.stdout)["issues"]
        rules = {i["rule"] for i in issues}
        self.assertIn("wgs84-gcj02-mismatch", rules)
        self.assertIn("wgs84-bd09-mismatch", rules)
        self.assertIn("stale-verification", rules)
        self.assertIn("future-verified-date", rules)
        self.assertIn("missing-photo-rights", rules)
        self.assertIn("missing-coordinates", rules)
        self.assertFalse(any(i["id"] == "retired-site" for i in issues))

        # Invalid --as-of returns clean exit code 2 without traceback.
        bad_date = run_script(
            "weiming-place-atlas-curation/scripts/check_place_pins.py",
            str(catalog),
            "--as-of",
            "not-a-date",
        )
        self.assertEqual(bad_date.returncode, 2)
        self.assertNotIn("Traceback", bad_date.stderr)

    def test_pre_ship_sweep_orchestrator(self) -> None:
        repo = self.tmp / "combo-repo"
        (repo / "src").mkdir(parents=True)
        (repo / "wrangler.jsonc").write_text(
            '{\n  "name": "combo",\n  "observability": { "enabled": true }\n}\n'
        )
        (repo / "package.json").write_text(
            json.dumps({"scripts": {"deploy": "bun run wrangler deploy"}, "dependencies": {}})
        )
        (repo / "tsconfig.json").write_text(
            json.dumps(
                {
                    "compilerOptions": {
                        "strict": True,
                        "noUncheckedIndexedAccess": True,
                        "noImplicitReturns": True,
                    }
                }
            )
        )
        (repo / ".gitignore").write_text(".env\n.env.*\n")
        (repo / "src/index.ts").write_text("export const ok = true;\n")

        # Clean Cloudflare Worker repo -> SHIP verdict (exit 0)
        clean = run_script("weiming-pre-ship-sweep/scripts/sweep_repo.py", str(repo), "--json")
        self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)
        clean_payload = json.loads(clean.stdout)
        self.assertEqual(clean_payload["verdict"], "SHIP")
        self.assertEqual(clean_payload["lanes_run"], ["worker"])
        self.assertEqual(clean_payload["blockers"], 0)

        # Add an iOS StoreKit file missing Transaction.updates and PrivacyInfo -> NOT YET (exit 1)
        (repo / "Paywall.swift").write_text(
            'import StoreKit\nvar body: some View { SubscriptionStoreView(groupID: "Pro") }\n'
        )
        blocked = run_script(
            "weiming-pre-ship-sweep/scripts/sweep_repo.py", str(repo), "--china", "--json"
        )
        self.assertEqual(blocked.returncode, 1, blocked.stdout + blocked.stderr)
        blocked_payload = json.loads(blocked.stdout)
        self.assertEqual(blocked_payload["verdict"], "NOT YET")
        self.assertIn("apple-bootstrap", blocked_payload["lanes_run"])
        self.assertIn("iap", blocked_payload["lanes_run"])
        self.assertIn("worker", blocked_payload["lanes_run"])
        self.assertIn("china", blocked_payload["lanes_run"])
        self.assertGreaterEqual(blocked_payload["blockers"], 2)


if __name__ == "__main__":
    unittest.main()
