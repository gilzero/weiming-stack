# @file: check_examples.py
# @desc: compile Swift samples in references
"""Compile Swift blocks. Untagged blocks in a listed file form one visionOS file; a
`<!-- check: xros|ios|macosx|shared -->` line makes the next block stand alone."""

import pathlib
import re
import subprocess
import sys
import tempfile

SKILL = pathlib.Path(__file__).resolve().parents[2] / "skills/weiming-apple-mr"
CONCATENATED = {
    "scenes",
    "spatial-ui",
    "realitykit",
    "arkit-visionos",
    "blending",
    "shared-experiences",
}
PLATFORMS = {"xros": "visionos", "ios": "ios", "macosx": "macos", "shared": "shared"}
BLOCK = re.compile(
    r"^(?:<!-- check: (\w+) -->\s*)?```swift[ \t]*\n(.*?)^```[ \t]*$", re.DOTALL | re.MULTILINE
)


def compile_swift(label: str, platform: str, source: str) -> bool:
    with tempfile.TemporaryDirectory() as folder:
        path = pathlib.Path(folder) / "Sample.swift"
        path.write_text(source)
        run = subprocess.run(
            [str(SKILL / "scripts/typecheck.sh"), "--platform", platform, str(path)],
            check=False,
            capture_output=True,
            text=True,
        )
    success = run.returncode == 0 and not re.search(r"\bwarning:", run.stderr)
    print(f"{'ok  ' if success else 'FAIL'} {label} ({platform})", flush=True)
    if not success:
        print(run.stderr or run.stdout, file=sys.stderr)
    return success


def main() -> int:
    passed = True
    compiled = 0
    for path in sorted((SKILL / "references").glob("*.md")):
        together = []
        text = path.read_text()
        blocks = BLOCK.findall(text)
        if len(blocks) != len(re.findall(r"^\s*```swift\b", text, re.MULTILINE)):
            print(f"FAIL {path.name} has a malformed Swift fence", file=sys.stderr)
            passed = False
        for number, (tag, code) in enumerate(blocks, 1):
            if tag in PLATFORMS:
                passed &= compile_swift(f"{path.name} block {number}", PLATFORMS[tag], code)
                compiled += 1
            elif not tag and path.stem in CONCATENATED:
                together.append(code)
            else:
                print(f"FAIL {path.name} block {number} needs a valid check tag", file=sys.stderr)
                passed = False
        if together:
            passed &= compile_swift(path.name, "visionos", "\n".join(together))
            compiled += len(together)
    print(f"Checked {compiled} Swift blocks")
    return 0 if passed and compiled else 1


if __name__ == "__main__":
    sys.exit(main())
