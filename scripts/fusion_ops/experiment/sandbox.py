"""Git worktree-based sandbox isolation for experiment runs.

Each experiment run gets its own worktrees (one per repo), so generated
operator code is written in isolation and never touches the main workspace
until explicitly collected.
"""

import shutil
import subprocess
from pathlib import Path

from scripts.fusion_ops.config import cfg

WORKSPACE: Path = cfg.workspace_root

STRIP_EXTENSIONS: set[str] = {".cpp", ".h", ".py", ".cuh"}
INFRA_NAMES: set[str] = {
    "build.sh",
    "CMakeLists.txt",
    "cmake",
    "scripts",
    ".git",
    ".gitignore",
    "README.md",
    "LICENSE",
}


class Sandbox:
    """Isolated sandbox using git worktrees.

    Usage::

        sb = Sandbox(run_id="exp_42", repos=["ops-nn", "ops-math"])
        sb.create()                                  # set up worktrees, strip old code
        # ... dispatch implementer agent to write into sb.repo_path("ops-nn") ...
        sb.collect("leaky_relu", "ops-nn", "activation")  # copy back to main workspace
        sb.cleanup()                                 # remove worktrees + sandbox dir
    """

    def __init__(
        self,
        run_id: str,
        repos: list[str],
        sandbox_root: Path | None = None,
    ) -> None:
        self.run_id = run_id
        self.repos = repos
        self.sandbox_root: Path = sandbox_root or Path(f"/tmp/experiment_{run_id}")
        # list of (main_repo_path, worktree_path) for cleanup
        self._worktrees: list[tuple[Path, Path]] = []

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def create(self) -> Path:
        """Create a worktree for each repo and strip operator implementation files.

        Returns the sandbox root path.
        """
        self.sandbox_root.mkdir(parents=True, exist_ok=True)

        for repo in self.repos:
            main_repo = WORKSPACE / repo
            wt_path = self.sandbox_root / repo
            self._create_worktree(main_repo, wt_path)
            self._strip_operator_code(wt_path)
            self._worktrees.append((main_repo, wt_path))

        return self.sandbox_root

    def repo_path(self, repo: str) -> Path:
        """Return the sandbox path for a given repo name."""
        return self.sandbox_root / repo

    def collect(self, op_name: str, repo: str, category: str) -> None:
        """Copy generated operator files from sandbox back to the main workspace.

        Copies ``{sandbox}/{repo}/{category}/{op_name}/`` →
        ``{WORKSPACE}/{repo}/{category}/{op_name}/``.

        No-ops silently if the source directory does not exist (e.g. agent
        failed to produce output).
        """
        src = self.sandbox_root / repo / category / op_name
        if not src.exists():
            return

        dst = WORKSPACE / repo / category / op_name
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(str(src), str(dst))

    def clean_output(self, op_name: str) -> None:
        """Remove the output directory for *op_name* inside the sandbox."""
        out_dir = self.sandbox_root / "output" / op_name
        if out_dir.exists():
            shutil.rmtree(out_dir)

    def cleanup(self) -> None:
        """Remove all git worktrees and the sandbox directory.

        Safe to call multiple times (idempotent).
        """
        for main_repo, wt_path in list(self._worktrees):
            _remove_worktree(main_repo, wt_path)
        self._worktrees.clear()

        if self.sandbox_root.exists():
            shutil.rmtree(self.sandbox_root, ignore_errors=True)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _create_worktree(self, main_repo: Path, wt_path: Path) -> None:
        """Run ``git worktree add`` to create a detached worktree."""
        result = subprocess.run(
            [
                "git",
                "-C", str(main_repo),
                "worktree", "add",
                str(wt_path),
                "HEAD",
                "--detach",
            ],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"git worktree add failed for {main_repo!r}:\n"
                f"stdout: {result.stdout}\nstderr: {result.stderr}"
            )

    def _strip_operator_code(self, repo_path: Path) -> None:
        """Remove implementation files from operator directories.

        Iterates top-level category directories (names not in INFRA_NAMES).
        For each operator sub-directory inside a category, unlinks files whose
        suffix is in STRIP_EXTENSIONS.  Build infrastructure at the repo root
        (CMakeLists.txt, build.sh, etc.) is left untouched.
        """
        for entry in repo_path.iterdir():
            if not entry.is_dir():
                continue
            if entry.name in INFRA_NAMES:
                continue
            # entry is a category directory (e.g. "activation", "math")
            _strip_category(entry)


# ---------------------------------------------------------------------------
# Module-level helpers
# ---------------------------------------------------------------------------

def _strip_category(category_dir: Path) -> None:
    """Strip implementation files from every operator dir inside *category_dir*."""
    for op_dir in category_dir.iterdir():
        if not op_dir.is_dir():
            continue
        for file in list(op_dir.rglob("*")):
            if file.is_file() and file.suffix in STRIP_EXTENSIONS:
                file.unlink()


def _remove_worktree(main_repo: Path, wt_path: Path) -> None:
    """Remove a git worktree, tolerating errors gracefully."""
    if not main_repo.exists():
        # Repo itself is gone — nothing to do
        return
    subprocess.run(
        [
            "git",
            "-C", str(main_repo),
            "worktree", "remove",
            str(wt_path),
            "--force",
        ],
        capture_output=True,
    )
    # Belt-and-suspenders: remove the directory if git didn't
    if wt_path.exists():
        shutil.rmtree(wt_path, ignore_errors=True)
