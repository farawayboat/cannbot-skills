#!/usr/bin/env python3
"""System health guards for the configuration and import system.

These tests protect against two classes of regression:
1. Hardcoded environment paths creeping back into scripts
2. Import chain breakage when scripts/ modules are modified
"""

import importlib
import os
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


# ---------------------------------------------------------------------------
# Guard 1: No hardcoded environment paths in scripts/
# ---------------------------------------------------------------------------

class TestNoHardcodedPaths:
    """Prevent hardcoded /mnt/workspace paths from being reintroduced.

    Any new script that needs a path must use `from scripts.fusion_ops.config import cfg`.
    """

    @pytest.fixture
    def script_files(self):
        return list((PROJECT_ROOT / "scripts" / "fusion_ops").rglob("*.py"))

    def test_no_mnt_workspace_in_scripts(self, script_files):
        violations = []
        for f in script_files:
            for i, line in enumerate(f.read_text().splitlines(), 1):
                stripped = line.strip()
                if stripped.startswith("#"):
                    continue
                if "/mnt/workspace" in line:
                    violations.append(f"{f.relative_to(PROJECT_ROOT)}:{i}: {stripped}")
        assert violations == [], (
            f"Found {len(violations)} hardcoded /mnt/workspace references "
            f"(use scripts.config.cfg instead):\n" + "\n".join(violations)
        )


# ---------------------------------------------------------------------------
# Guard 2: All script modules importable
# ---------------------------------------------------------------------------

# Every .py under scripts/ that isn't __init__/__main__
_ALL_MODULES = sorted(
    str(p.relative_to(PROJECT_ROOT)).replace("/", ".").removesuffix(".py")
    for p in (PROJECT_ROOT / "scripts" / "fusion_ops").rglob("*.py")
    if not p.name.startswith("__")
)


class TestScriptImports:
    """Smoke-test that every script module can be imported.

    Catches broken import chains, missing dependencies, and
    module-level code that crashes on load.
    """

    @pytest.mark.parametrize("module", _ALL_MODULES)
    def test_importable(self, module):
        importlib.import_module(module)


# ---------------------------------------------------------------------------
# Guard 3: Configuration infrastructure exists
# ---------------------------------------------------------------------------

class TestConfigInfrastructure:
    """Verify config system files are present and consistent."""

    def test_setup_files_exist(self):
        """configure.sh + config.example.yaml must exist for new users."""
        setup_dir = PROJECT_ROOT / "teams" / "ascendc-fusion-ops-team" / "references" / "setup"
        assert (setup_dir / "configure.sh").exists()
        assert os.access(setup_dir / "configure.sh", os.X_OK)
        assert (setup_dir / "config.example.yaml").exists()

    def test_config_yaml_gitignored(self):
        """config.yaml (user-specific) must not be tracked."""
        gitignore = (PROJECT_ROOT / ".gitignore").read_text()
        assert "config.yaml" in gitignore


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
