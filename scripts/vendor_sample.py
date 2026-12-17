"""Copy the bugtime capture library into the sample app so `sam build` can package it.

(bugtime is not on PyPI yet. In your own app you can do the same, or publish the
package to a private index / CodeArtifact and list it in requirements.txt.)
"""

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "bugtime"
DEST = ROOT / "examples" / "sample-app" / "src" / "bugtime"

if DEST.exists():
    shutil.rmtree(DEST)
shutil.copytree(SRC, DEST, ignore=shutil.ignore_patterns("__pycache__", "cli", "indexer"))
print(f"Vendored {SRC} -> {DEST}")
