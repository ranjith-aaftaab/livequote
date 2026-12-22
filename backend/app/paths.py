"""Repository paths shared by loaders and report writers."""

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SEED_DIR = REPO_ROOT / "data" / "seed"
INTAKE_DIR = REPO_ROOT / "data" / "intake"
REPORTS_DIR = REPO_ROOT / "reports"
FIXTURES_DIR = REPO_ROOT / "fixtures"


def demo_mode() -> bool:
    return os.environ.get("DEMO_MODE", "true").lower() == "true"
