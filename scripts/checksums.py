# @file: checksums.py
# @desc: Record the runtime file inventory
import hashlib
import sys

from scripts.bundle import ROOT, files


def main() -> None:
    output = ROOT / "SHA256SUMS"
    text = "".join(
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.relative_to(ROOT).as_posix()}\n"
        for path in files(ROOT)
        if path != output
    )
    if sys.argv[1:] == ["--write"]:
        output.write_text(text)
    elif output.read_text() != text:
        raise SystemExit("Runtime files changed. Run make lock after reviewing them.")


if __name__ == "__main__":
    main()
