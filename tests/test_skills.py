import ast
import json
import re
import shutil
import subprocess
import tomllib
import unittest
from pathlib import Path

import yaml
from scripts.bundle import ROOT, iter_bundle_files, parse_skill_frontmatter
from scripts.checksums import CLAUDE_MANIFEST_KEYS, PAIRED_RUNTIME_FILES

SKILLS = ROOT / "skills"
SOURCES = json.loads((ROOT / "sources.json").read_text())
NAMES = set(SOURCES) | {"weiming-stack"}


class BundleTests(unittest.TestCase):
    def test_catalog(self) -> None:
        self.assertEqual({p.name for p in SKILLS.iterdir() if p.is_dir()}, NAMES)
        entry = (SKILLS / "weiming-stack/SKILL.md").read_text()
        readme = (ROOT / "README.md").read_text()
        self.assertIn(f"all {len(NAMES)} entries", readme)
        for name, source in SOURCES.items():
            if source["repository"] == "gilzero/weiming-stack":
                self.assertEqual(source["path"], f"skills/{name}")
            else:
                self.assertRegex(source["revision"], "^[0-9a-f]{40}$")
            self.assertTrue(source["repository"].startswith("gilzero/"))
            self.assertIn(f"(../{name}/SKILL.md)", entry)
            self.assertIn(f"(skills/{name}/SKILL.md)", readme)
        plugin = json.loads((ROOT / "plugin.json").read_text())
        claude = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())
        self.assertEqual(claude, {key: plugin[key] for key in CLAUDE_MANIFEST_KEYS})
        project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
        for key in ("name", "version"):
            self.assertEqual(plugin[key], project[key])

    def test_skill_contracts(self) -> None:
        for name in NAMES:
            with self.subTest(skill=name):
                folder = SKILLS / name
                header, body = parse_skill_frontmatter((folder / "SKILL.md").read_text())
                self.assertTrue(body.strip())
                self.assertEqual(header["name"], name)
                self.assertTrue(1 <= len(header["description"]) <= 1024)
                self.assertLessEqual(
                    header.keys(), {"name", "description", "license", "metadata", "allowed-tools"}
                )
                interface = yaml.safe_load((folder / "agents/openai.yaml").read_text())["interface"]
                self.assertIn(f"${name}", interface["default_prompt"])
                self.assertTrue(25 <= len(interface["short_description"]) <= 64)
                license_file = folder / "LICENSE"
                if header.get("license"):
                    self.assertTrue(license_file.is_file())
                is_mit_file = license_file.is_file() and license_file.read_text().startswith(
                    "MIT License"
                )
                self.assertEqual(header.get("license") == "MIT", is_mit_file)

    def test_ssot_invariants(self) -> None:
        for primary_rel, replica_rel in PAIRED_RUNTIME_FILES:
            with self.subTest(pair=(primary_rel, replica_rel)):
                self.assertEqual(
                    (ROOT / primary_rel).read_bytes(),
                    (ROOT / replica_rel).read_bytes(),
                )
        mr_target = (
            (SKILLS / "weiming-apple-mr/scripts/typecheck.sh")
            .read_text()
            .split("version=", 1)[1]
            .splitlines()[0]
        )
        self.assertIn(f"visionOS {mr_target}", (SKILLS / "weiming-apple-mr/SKILL.md").read_text())
        assets_ts = (SKILLS / "weiming-apple-product-page-assets/scripts/assets.ts").read_text()
        preview_sh = (SKILLS / "weiming-apple-product-page-assets/scripts/preview.sh").read_text()
        bounds = re.search(
            r"PREVIEW_DURATION_RANGE_SECONDS = \{ min: (\d+), max: (\d+) \}", assets_ts
        )
        self.assertIsNotNone(bounds)
        assert bounds is not None
        min_sec, max_sec = bounds.groups()
        self.assertIn(f"t >= {min_sec} && t <= {max_sec}", preview_sh)

    def test_document_links(self) -> None:
        for md in (path for path in iter_bundle_files(ROOT) if path.suffix == ".md"):
            for raw in re.findall(r"\]\(([^ )]+)", md.read_text()):
                if raw.startswith(("http:", "https:", "mailto:")):
                    continue
                filename, _, anchor = raw.partition("#")
                target = (md.parent / filename).resolve() if filename else md
                with self.subTest(document=md, link=raw):
                    self.assertTrue(target.is_file())
                    self.assertTrue(target.is_relative_to(ROOT))
                    if md.is_relative_to(SKILLS) and md.parent.name != "weiming-stack":
                        self.assertTrue(
                            target.is_relative_to(SKILLS / md.relative_to(SKILLS).parts[0])
                        )
                    if anchor:
                        titles = re.findall("^#+ (.*)$", target.read_text(), re.MULTILINE)
                        self.assertIn(
                            anchor,
                            [re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in titles],
                        )

    def test_executable_resources(self) -> None:
        system_python = Path("/usr/bin/python3")
        has_swiftc = shutil.which("xcrun") is not None and (
            subprocess.run(
                ["xcrun", "--find", "swiftc"], capture_output=True, check=False
            ).returncode
            == 0
        )
        for path in iter_bundle_files(ROOT):
            self.assertTrue(path.is_file())
            if path.suffix == ".py":
                ast.parse(path.read_text(), filename=str(path), feature_version=(3, 9))
                if system_python.exists():
                    subprocess.run([system_python, "-m", "py_compile", path], check=True)
            if path.suffix == ".sh":
                subprocess.run(["bash", "-n", path], check=True)
            if path.suffix == ".swift" and has_swiftc:
                extra = ["-parse-as-library"] if "@main" in path.read_text() else []
                subprocess.run(["xcrun", "swiftc", "-typecheck", *extra, path], check=True)

    def test_starter_imports(self) -> None:
        starter = SKILLS / "weiming-wechat-minigame/assets/starter"
        for script in starter.rglob("*.js"):
            for path in re.findall(r"""require\(['"](\..+?)['"]\)""", script.read_text()):
                self.assertTrue((script.parent / path).with_suffix(".js").is_file(), path)
