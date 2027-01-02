# @file: support.py
# @desc: load repository scripts for tests
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills/weiming-apple-ar/scripts"
sys.path[:0] = [str(SCRIPTS)]
