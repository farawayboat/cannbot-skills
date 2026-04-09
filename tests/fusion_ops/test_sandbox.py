#!/usr/bin/env python3
"""Tests for scripts/fusion_ops/experiment/sandbox.py

Covers:
- Sandbox.create() sets up worktrees and strips operator code
- Sandbox.collect() copies generated files from sandbox back to main workspace
- Sandbox.clean_output() removes operator output dir
- Sandbox.cleanup() removes worktrees and sandbox directory
"""

import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.fusion_ops.experiment.sandbox import Sandbox, STRIP_EXTENSIONS, INFRA_NAMES


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_git_repo(path: Path) -> None:
    """Initialize a minimal git repo with at least one commit."""
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init"], cwd=str(path), capture_output=True, check=True)
    subprocess.run(
        ["git", "config", "user.email", "test@test.com"],
        cwd=str(path), capture_output=True, check=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test"],
        cwd=str(path), capture_output=True, check=True,
    )
    subprocess.run(
        ["git", "commit", "--allow-empty", "-m", "init"],
        cwd=str(path), capture_output=True, check=True,
    )


def _add_and_commit(repo: Path) -> None:
    subprocess.run(["git", "add", "-A"], cwd=str(repo), capture_output=True, check=True)
    subprocess.run(
        ["git", "commit", "-m", "add files"],
        cwd=str(repo), capture_output=True, check=True,
    )


def _make_op_repo(repo_dir: Path) -> None:
    """Create a git repo with operator files in category/op_name/ structure."""
    _make_git_repo(repo_dir)

    # Add infra files (should be preserved)
    (repo_dir / "CMakeLists.txt").write_text("# cmake")
    (repo_dir / "build.sh").write_text("#!/bin/bash\n")

    # Add operator files under category/op_name/
    op_dir = repo_dir / "activation" / "leaky_relu"
    op_dir.mkdir(parents=True)
    (op_dir / "kernel.cpp").write_text("// impl")
    (op_dir / "kernel.h").write_text("// header")
    (op_dir / "tiling.py").write_text("# tiling")
    (op_dir / "README.md").write_text("# docs")  # non-stripped ext

    _add_and_commit(repo_dir)


# ---------------------------------------------------------------------------
# STRIP_EXTENSIONS / INFRA_NAMES constants
# ---------------------------------------------------------------------------

class TestConstants:
    def test_strip_extensions_contains_cpp(self):
        assert ".cpp" in STRIP_EXTENSIONS

    def test_strip_extensions_contains_h(self):
        assert ".h" in STRIP_EXTENSIONS

    def test_strip_extensions_contains_py(self):
        assert ".py" in STRIP_EXTENSIONS

    def test_strip_extensions_contains_cuh(self):
        assert ".cuh" in STRIP_EXTENSIONS

    def test_infra_names_contains_cmake(self):
        assert "CMakeLists.txt" in INFRA_NAMES

    def test_infra_names_contains_build_sh(self):
        assert "build.sh" in INFRA_NAMES

    def test_infra_names_contains_git(self):
        assert ".git" in INFRA_NAMES


# ---------------------------------------------------------------------------
# Sandbox.create()
# ---------------------------------------------------------------------------

class TestSandboxCreate:
    def test_creates_sandbox_dir(self, tmp_path):
        repo_dir = tmp_path / "ops-nn"
        _make_op_repo(repo_dir)

        sandbox_path = tmp_path / "sandbox"
        with patch("scripts.fusion_ops.experiment.sandbox.WORKSPACE", tmp_path):
            sb = Sandbox(run_id="test", repos=["ops-nn"], sandbox_root=sandbox_path)
            sb.create()

        assert sandbox_path.is_dir()

    def test_creates_worktree_per_repo(self, tmp_path):
        repo_dir = tmp_path / "ops-nn"
        _make_op_repo(repo_dir)

        sandbox_path = tmp_path / "sandbox"
        with patch("scripts.fusion_ops.experiment.sandbox.WORKSPACE", tmp_path):
            sb = Sandbox(run_id="test", repos=["ops-nn"], sandbox_root=sandbox_path)
            sb.create()

        assert (sandbox_path / "ops-nn").is_dir()

    def test_strips_cpp_files(self, tmp_path):
        repo_dir = tmp_path / "ops-nn"
        _make_op_repo(repo_dir)

        sandbox_path = tmp_path / "sandbox"
        with patch("scripts.fusion_ops.experiment.sandbox.WORKSPACE", tmp_path):
            sb = Sandbox(run_id="test", repos=["ops-nn"], sandbox_root=sandbox_path)
            sb.create()

        cpp_files = list((sandbox_path / "ops-nn" / "activation" / "leaky_relu").rglob("*.cpp"))
        assert len(cpp_files) == 0

    def test_strips_h_files(self, tmp_path):
        repo_dir = tmp_path / "ops-nn"
        _make_op_repo(repo_dir)

        sandbox_path = tmp_path / "sandbox"
        with patch("scripts.fusion_ops.experiment.sandbox.WORKSPACE", tmp_path):
            sb = Sandbox(run_id="test", repos=["ops-nn"], sandbox_root=sandbox_path)
            sb.create()

        h_files = list((sandbox_path / "ops-nn" / "activation" / "leaky_relu").rglob("*.h"))
        assert len(h_files) == 0

    def test_strips_py_files_in_op_dirs(self, tmp_path):
        repo_dir = tmp_path / "ops-nn"
        _make_op_repo(repo_dir)

        sandbox_path = tmp_path / "sandbox"
        with patch("scripts.fusion_ops.experiment.sandbox.WORKSPACE", tmp_path):
            sb = Sandbox(run_id="test", repos=["ops-nn"], sandbox_root=sandbox_path)
            sb.create()

        py_files = list((sandbox_path / "ops-nn" / "activation" / "leaky_relu").rglob("*.py"))
        assert len(py_files) == 0

    def test_preserves_non_stripped_extensions(self, tmp_path):
        repo_dir = tmp_path / "ops-nn"
        _make_op_repo(repo_dir)

        sandbox_path = tmp_path / "sandbox"
        with patch("scripts.fusion_ops.experiment.sandbox.WORKSPACE", tmp_path):
            sb = Sandbox(run_id="test", repos=["ops-nn"], sandbox_root=sandbox_path)
            sb.create()

        md_files = list((sandbox_path / "ops-nn" / "activation" / "leaky_relu").rglob("*.md"))
        assert len(md_files) == 1

    def test_preserves_infra_files_at_repo_root(self, tmp_path):
        repo_dir = tmp_path / "ops-nn"
        _make_op_repo(repo_dir)

        sandbox_path = tmp_path / "sandbox"
        with patch("scripts.fusion_ops.experiment.sandbox.WORKSPACE", tmp_path):
            sb = Sandbox(run_id="test", repos=["ops-nn"], sandbox_root=sandbox_path)
            sb.create()

        assert (sandbox_path / "ops-nn" / "CMakeLists.txt").exists()
        assert (sandbox_path / "ops-nn" / "build.sh").exists()

    def test_multiple_repos(self, tmp_path):
        for repo_name in ["ops-nn", "ops-math"]:
            repo_dir = tmp_path / repo_name
            _make_op_repo(repo_dir)

        sandbox_path = tmp_path / "sandbox"
        with patch("scripts.fusion_ops.experiment.sandbox.WORKSPACE", tmp_path):
            sb = Sandbox(run_id="test", repos=["ops-nn", "ops-math"], sandbox_root=sandbox_path)
            sb.create()

        assert (sandbox_path / "ops-nn").is_dir()
        assert (sandbox_path / "ops-math").is_dir()

    def test_original_repo_unchanged(self, tmp_path):
        repo_dir = tmp_path / "ops-nn"
        _make_op_repo(repo_dir)

        sandbox_path = tmp_path / "sandbox"
        with patch("scripts.fusion_ops.experiment.sandbox.WORKSPACE", tmp_path):
            sb = Sandbox(run_id="test", repos=["ops-nn"], sandbox_root=sandbox_path)
            sb.create()

        # Original repo should still have the implementation files
        assert (repo_dir / "activation" / "leaky_relu" / "kernel.cpp").exists()
        assert (repo_dir / "activation" / "leaky_relu" / "kernel.h").exists()


# ---------------------------------------------------------------------------
# Sandbox.repo_path()
# ---------------------------------------------------------------------------

class TestRepoPath:
    def test_returns_sandbox_subdir(self, tmp_path):
        sandbox_path = tmp_path / "sandbox"
        sb = Sandbox(run_id="test", repos=["ops-nn"], sandbox_root=sandbox_path)
        assert sb.repo_path("ops-nn") == sandbox_path / "ops-nn"

    def test_different_repos(self, tmp_path):
        sandbox_path = tmp_path / "sandbox"
        sb = Sandbox(run_id="test", repos=["ops-nn", "ops-math"], sandbox_root=sandbox_path)
        assert sb.repo_path("ops-math") == sandbox_path / "ops-math"


# ---------------------------------------------------------------------------
# Sandbox.collect()
# ---------------------------------------------------------------------------

class TestSandboxCollect:
    def test_collect_copies_files_back(self, tmp_path):
        repo_dir = tmp_path / "ops-nn"
        _make_op_repo(repo_dir)

        sandbox_path = tmp_path / "sandbox"
        with patch("scripts.fusion_ops.experiment.sandbox.WORKSPACE", tmp_path):
            sb = Sandbox(run_id="test", repos=["ops-nn"], sandbox_root=sandbox_path)
            sb.create()

            # Simulate agent writing new files into sandbox
            gen_op_dir = sandbox_path / "ops-nn" / "activation" / "leaky_relu"
            gen_op_dir.mkdir(parents=True, exist_ok=True)
            (gen_op_dir / "kernel.cpp").write_text("// generated impl")
            (gen_op_dir / "kernel.h").write_text("// generated header")

            sb.collect(op_name="leaky_relu", repo="ops-nn", category="activation")

        # Files should be copied to main workspace
        dst_dir = tmp_path / "ops-nn" / "activation" / "leaky_relu"
        assert (dst_dir / "kernel.cpp").read_text() == "// generated impl"
        assert (dst_dir / "kernel.h").read_text() == "// generated header"

    def test_collect_creates_dst_dir_if_missing(self, tmp_path):
        repo_dir = tmp_path / "ops-nn"
        _make_op_repo(repo_dir)

        sandbox_path = tmp_path / "sandbox"
        with patch("scripts.fusion_ops.experiment.sandbox.WORKSPACE", tmp_path):
            sb = Sandbox(run_id="test", repos=["ops-nn"], sandbox_root=sandbox_path)
            sb.create()

            # New operator not in original repo
            new_op_dir = sandbox_path / "ops-nn" / "activation" / "new_op"
            new_op_dir.mkdir(parents=True, exist_ok=True)
            (new_op_dir / "kernel.cpp").write_text("// new op")

            sb.collect(op_name="new_op", repo="ops-nn", category="activation")

        dst_dir = tmp_path / "ops-nn" / "activation" / "new_op"
        assert dst_dir.is_dir()
        assert (dst_dir / "kernel.cpp").exists()

    def test_collect_noop_when_sandbox_op_dir_missing(self, tmp_path):
        repo_dir = tmp_path / "ops-nn"
        _make_op_repo(repo_dir)

        sandbox_path = tmp_path / "sandbox"
        with patch("scripts.fusion_ops.experiment.sandbox.WORKSPACE", tmp_path):
            sb = Sandbox(run_id="test", repos=["ops-nn"], sandbox_root=sandbox_path)
            sb.create()
            # No files generated — collect should not raise
            sb.collect(op_name="nonexistent_op", repo="ops-nn", category="activation")


# ---------------------------------------------------------------------------
# Sandbox.clean_output()
# ---------------------------------------------------------------------------

class TestSandboxCleanOutput:
    def test_clean_output_removes_dir(self, tmp_path):
        repo_dir = tmp_path / "ops-nn"
        _make_op_repo(repo_dir)

        sandbox_path = tmp_path / "sandbox"
        with patch("scripts.fusion_ops.experiment.sandbox.WORKSPACE", tmp_path):
            sb = Sandbox(run_id="test", repos=["ops-nn"], sandbox_root=sandbox_path)
            sb.create()

            # Create a fake output dir in sandbox
            out_dir = sandbox_path / "output" / "leaky_relu"
            out_dir.mkdir(parents=True)
            (out_dir / "spec.json").write_text("{}")

            sb.clean_output("leaky_relu")

        assert not (sandbox_path / "output" / "leaky_relu").exists()

    def test_clean_output_noop_when_missing(self, tmp_path):
        repo_dir = tmp_path / "ops-nn"
        _make_op_repo(repo_dir)

        sandbox_path = tmp_path / "sandbox"
        with patch("scripts.fusion_ops.experiment.sandbox.WORKSPACE", tmp_path):
            sb = Sandbox(run_id="test", repos=["ops-nn"], sandbox_root=sandbox_path)
            sb.create()
            # Should not raise even if no output dir exists
            sb.clean_output("nonexistent_op")


# ---------------------------------------------------------------------------
# Sandbox.cleanup()
# ---------------------------------------------------------------------------

class TestSandboxCleanup:
    def test_cleanup_removes_sandbox_dir(self, tmp_path):
        repo_dir = tmp_path / "ops-nn"
        _make_op_repo(repo_dir)

        sandbox_path = tmp_path / "sandbox"
        with patch("scripts.fusion_ops.experiment.sandbox.WORKSPACE", tmp_path):
            sb = Sandbox(run_id="test", repos=["ops-nn"], sandbox_root=sandbox_path)
            sb.create()
            assert sandbox_path.is_dir()

            sb.cleanup()

        assert not sandbox_path.exists()

    def test_cleanup_removes_git_worktree(self, tmp_path):
        repo_dir = tmp_path / "ops-nn"
        _make_op_repo(repo_dir)

        sandbox_path = tmp_path / "sandbox"
        with patch("scripts.fusion_ops.experiment.sandbox.WORKSPACE", tmp_path):
            sb = Sandbox(run_id="test", repos=["ops-nn"], sandbox_root=sandbox_path)
            sb.create()
            sb.cleanup()

        # git worktree list should not contain our worktree path anymore
        result = subprocess.run(
            ["git", "worktree", "list"],
            cwd=str(repo_dir),
            capture_output=True,
            text=True,
        )
        assert str(sandbox_path / "ops-nn") not in result.stdout

    def test_cleanup_idempotent_when_already_cleaned(self, tmp_path):
        repo_dir = tmp_path / "ops-nn"
        _make_op_repo(repo_dir)

        sandbox_path = tmp_path / "sandbox"
        with patch("scripts.fusion_ops.experiment.sandbox.WORKSPACE", tmp_path):
            sb = Sandbox(run_id="test", repos=["ops-nn"], sandbox_root=sandbox_path)
            sb.create()
            sb.cleanup()
            # Second cleanup should not raise
            sb.cleanup()


# ---------------------------------------------------------------------------
# Default sandbox_root
# ---------------------------------------------------------------------------

class TestDefaultSandboxRoot:
    def test_default_sandbox_root_uses_run_id(self):
        sb = Sandbox(run_id="abc123", repos=[])
        assert sb.sandbox_root == Path("/tmp/experiment_abc123")

    def test_custom_sandbox_root_honored(self, tmp_path):
        custom = tmp_path / "my_sandbox"
        sb = Sandbox(run_id="abc", repos=[], sandbox_root=custom)
        assert sb.sandbox_root == custom


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
