import ast
import json
import re
import subprocess
import tomllib
import unittest

import yaml
from scripts.bundle import ROOT, files

SKILLS = ROOT / "skills"
SOURCES = json.loads((ROOT / "sources.json").read_text())
NAMES = set(SOURCES) | {"weiming-stack"}


class BundleTests(unittest.TestCase):
    def test_catalog(self) -> None:
        self.assertEqual({p.name for p in SKILLS.iterdir() if p.is_dir()}, NAMES)
        entry = (SKILLS / "weiming-stack/SKILL.md").read_text()
        for name, source in SOURCES.items():
            if source["repository"] == "gilzero/weiming-stack":
                self.assertEqual(source["path"], f"skills/{name}")
            else:
                self.assertRegex(source["revision"], "^[0-9a-f]{40}$")
            self.assertTrue(source["repository"].startswith("gilzero/"))
            self.assertIn(f"(../{name}/SKILL.md)", entry)
            self.assertIn(f"(skills/{name}/SKILL.md)", (ROOT / "README.md").read_text())
        plugin = json.loads((ROOT / "plugin.json").read_text())
        claude = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())
        self.assertEqual(claude, {key: plugin[key] for key in claude})
        project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
        for key in ("name", "version"):
            self.assertEqual(plugin[key], project[key])

    def test_skill_contracts(self) -> None:
        for name in NAMES:
            with self.subTest(skill=name):
                folder = SKILLS / name
                start, metadata, body = (folder / "SKILL.md").read_text().split("---", 2)
                self.assertFalse(start)
                self.assertTrue(body.strip())
                header = yaml.safe_load(metadata)
                self.assertEqual(header["name"], name)
                self.assertTrue(1 <= len(header["description"]) <= 1024)
                self.assertLessEqual(
                    header.keys(), {"name", "description", "license", "metadata", "allowed-tools"}
                )
                interface = yaml.safe_load((folder / "agents/openai.yaml").read_text())["interface"]
                self.assertIn(f"${name}", interface["default_prompt"])
                self.assertTrue(25 <= len(interface["short_description"]) <= 64)
                if header.get("license"):
                    self.assertTrue((folder / "LICENSE").is_file())

    def test_document_links(self) -> None:
        for md in (path for path in files(ROOT) if path.suffix == ".md"):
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
        for path in files(ROOT):
            self.assertTrue(path.is_file())
            if path.suffix == ".py":
                ast.parse(path.read_text(), filename=str(path))
            if path.suffix == ".sh":
                subprocess.run(["bash", "-n", path], check=True)
        for script in ("contrast.py", "hig_page.py"):
            self.assertEqual(
                (SKILLS / "apple-hig-web/scripts" / script).read_bytes(),
                (SKILLS / "apple-hig-native/scripts" / script).read_bytes(),
            )

    def test_starter_imports(self) -> None:
        starter = SKILLS / "weixin-game/assets/starter"
        for script in starter.rglob("*.js"):
            for path in re.findall(r"""require\(['"](\..+?)['"]\)""", script.read_text()):
                self.assertTrue((script.parent / path).with_suffix(".js").is_file(), path)
