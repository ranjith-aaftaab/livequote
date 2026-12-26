"""Repository paths shared by loaders and report writers."""

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SEED_DIR = REPO_ROOT / "data" / "seed"
INTAKE_DIR = REPO_ROOT / "data" / "intake"
REPORTS_DIR = REPO_ROOT / "reports"
FIXTURES_DIR = REPO_ROOT / "fixtures"


def demo_mode() -> bool:
    """Replay recorded LLM/STT fixtures. Defaults to on only in demo workspaces (v3)."""
    default = "true" if os.environ.get("APP_ENV", "demo").lower() == "demo" else "false"
    return os.environ.get("DEMO_MODE", default).lower() == "true"
