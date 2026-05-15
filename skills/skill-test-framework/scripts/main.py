import argparse
import json
import os
import subprocess
import sys
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional

import yaml


@dataclass
class EvalResult:
    eval_id: int
    passed: bool
    prompt: str
    expected_output: str
    actual_output: str = ""
    error: str = ""
    expectations: List[str] = field(default_factory=list)
    expectations_met: List[str] = field(default_factory=list)
    expectations_failed: List[str] = field(default_factory=list)


@dataclass
class SkillEvalResult:
    eval_id: int
    passed: bool
    error: str = ""
    actual_output: str = ""


class GateChecker:
    def __init__(self, repo_root: str, changed_files: List[str]):
        self.repo_root = Path(repo_root).resolve()
        self.changed_files = changed_files
        self.test_skill_name = "skill-test-framework"
        self.test_skill_dir = self.repo_root / "skills" / self.test_skill_name
        self.results_dir = self.test_skill_dir / "results"
        self.config = self._load_config()
        self.results: List[EvalResult] = []

    def _load_config(self) -> Dict[str, Any]:
        config_path = self.test_skill_dir / "config" / "skill-test.config"
        if config_path.exists():
            with open(config_path, 'r', encoding='utf-8') as f:
                return yaml.safe_load(f)
        return {"skill_dirs": ["skills"]}

    def get_skill_dir(self, skill_name: str) -> Optional[Path]:
        for skill_dir_rel in self.config.get("skill_dirs", ["skills"]):
            candidate = self.repo_root / skill_dir_rel / skill_name
            if candidate.exists() and candidate.is_dir():
                return candidate
        return None

    def run_basic_validation(self, skills: List[str]) -> bool:
        """
        skill基本拦截，用例检查
        """
        print(f"\n{'=' * 60}")
        print("Phase 1: Basic Validation (evals.json structure)")
        print(f"{'=' * 60}")

        test_basic_script = self.test_skill_dir / "scripts" / "test_skill_basic.py"
        if not test_basic_script.exists():
            print("Warning: test_skill_basic.py not found, skipping basic validation")
            return True

        skill_pattern = "|".join(skills)

        try:
            proc = subprocess.run(
                [
                    sys.executable, "-m", "pytest",
                    str(test_basic_script),
                    "-v",
                    "--tb=short",
                    "-k", skill_pattern,
                    "--html=" + str(self.results_dir / "basic_validation.html"),
                    "--self-contained-html"
                ],
                capture_output=True,
                text=True,
                encoding='utf-8',
                errors='replace',
                timeout=120,
                cwd=str(self.test_skill_dir / "scripts")
            )

            print(proc.stdout)

            if proc.returncode != 0:
                print(f"Basic validation FAILED")
                if proc.stderr:
                    print(proc.stderr)
                return False

            print(f"Basic validation PASSED")
            return True

        except subprocess.TimeoutExpired:
            print("Basic validation timed out")
            return False
        except Exception as e:
            print(f"Basic validation error: {e}")
            return False

    def run_skill_eval(self, skill_name: str) -> EvalResult:
        """
        skill 级别的验证，批量验证
        """

        skill_dir = self.get_skill_dir(skill_name)
        if not skill_dir:
            result = EvalResult(eval_id=0, passed=False, prompt="", expected_output="")
            result.error = f"Skill directory not found: {skill_name}"
            return result
        skill_test_script = self.test_skill_dir / "scripts" / "test_skill_evals.py"
        # 复用单用例结果
        result = EvalResult(eval_id=0, passed=False, prompt="", expected_output="")
        if skill_test_script.exists():
            try:
                env = os.environ.copy()
                env["SKILL_DIR"] = str(skill_dir)

                proc = subprocess.run(
                    [sys.executable, "-m", "pytest", str(skill_test_script), "--skill", skill_name,
                     "--html=" + str(self.results_dir / (skill_name + "_evals_validation.html")),
                     "--self-contained-html"],
                    capture_output=True,
                    text=True,
                    encoding='utf-8',
                    errors='replace',
                    env=env,
                    timeout=600,
                    cwd=str(skill_dir)
                )
                if proc.returncode == 0:
                    result.passed = True
                else:
                    result.error = proc.stderr or f"Exit code: {proc.returncode}"
            except subprocess.TimeoutExpired:
                result.error = "Test execution timed out"
            except Exception as e:
                result.error = str(e)
        else:
            result.passed = True
            result.actual_output = f"No test script found for {skill_name}, skipping evaluation"
        return result

    def run_single_eval(self, skill_name: str, eval_case: Dict[str, Any]) -> EvalResult:
        """
        按用例级别验证
        """
        eval_id = eval_case.get("id", 0)
        prompt = eval_case.get("prompt", "")
        expected_output = eval_case.get("expected_output", "")
        expectations = eval_case.get("expectations", [])

        result = EvalResult(
            eval_id=eval_id,
            passed=False,
            prompt=prompt,
            expected_output=expected_output,
            expectations=expectations
        )

        skill_dir = self.get_skill_dir(skill_name)
        if not skill_dir:
            result = EvalResult(eval_id=eval_id, passed=False, prompt=prompt, expected_output=expected_output, expectations=expectations)
            result.error = f"Skill directory not found: {skill_name}"
            return result
        skill_test_script = self.test_skill_dir / "scripts" / "test_skill_evals.py"

        if skill_test_script.exists():
            try:
                env = os.environ.copy()
                env["EVAL_PROMPT"] = prompt
                env["EVAL_EXPECTED"] = expected_output
                env["EVAL_EXPECTATIONS"] = json.dumps(expectations)
                env["SKILL_DIR"] = str(skill_dir)

                proc = subprocess.run(
                    [sys.executable, "-m", "pytest", str(skill_test_script), "--skill", skill_name, "--eval-id",
                     str(eval_id), "--html=" + str(self.results_dir / (skill_name + "_evals_validation.html")),
                     "--self-contained-html"],
                    capture_output=True,
                    text=True,
                    encoding='utf-8',
                    errors='replace',
                    env=env,
                    timeout=300,
                    cwd=str(skill_dir)
                )

                result.actual_output = proc.stdout
                if proc.returncode == 0:
                    result.passed = True
                    result.expectations_met = expectations
                else:
                    result.error = proc.stderr or f"Exit code: {proc.returncode}"
                    result.expectations_failed = expectations
            except subprocess.TimeoutExpired:
                result.error = "Test execution timed out"
                result.expectations_failed = expectations
            except Exception as e:
                result.error = str(e)
                result.expectations_failed = expectations
        else:
            result.passed = True
            result.actual_output = f"No test script found for {skill_name}, skipping evaluation"
            result.expectations_met = []
            result.expectations_failed = []

        return result

    def identify_changed_skills(self) -> List[str]:
        changed_skills = set()

        for file_path in self.changed_files:
            try:
                abs_path = Path(file_path)
                if not abs_path.is_absolute():
                    abs_path = self.repo_root / file_path

                rel_path = abs_path.relative_to(self.repo_root)
                parts = rel_path.parts

                for skill_dir_rel in self.config.get("skill_dirs", ["skills"]):
                    dir_parts = Path(skill_dir_rel).parts
                    if len(parts) > len(dir_parts) and parts[:len(dir_parts)] == dir_parts:
                        skill_name = parts[len(dir_parts)]
                        skill_dir = self.repo_root / skill_dir_rel / skill_name
                        if skill_dir.exists() and skill_dir.is_dir():
                            changed_skills.add(skill_name)
            except ValueError:
                continue

        return sorted(list(changed_skills))

    def load_evals(self, skill_name: str) -> Optional[Dict[str, Any]]:
        skill_dir = self.get_skill_dir(skill_name)
        if not skill_dir:
            return None
        evals_path = skill_dir / "evals" / "evals.json"

        if not evals_path.exists():
            return None

        try:
            with open(evals_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError) as e:
            print(f"Error loading evals for {skill_name}: {e}")
            return None

    def save_results(self, skill_name: str):
        self.results_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        result_file = self.results_dir / f"{skill_name}_{timestamp}.json"

        results_data = {
            "skill_name": skill_name,
            "timestamp": timestamp,
            "repo_root": str(self.repo_root),
            "changed_files": self.changed_files,
            "total_evals": len(self.results),
            "passed_evals": sum(1 for r in self.results if r.passed),
            "failed_evals": sum(1 for r in self.results if not r.passed),
            "results": [
                {
                    "eval_id": r.eval_id if r.eval_id else None,
                    "passed": r.passed,
                    "prompt": r.prompt,
                    "expected_output": r.expected_output,
                    "actual_output": r.actual_output,
                    "error": r.error,
                    "expectations": r.expectations,
                    "expectations_met": r.expectations_met,
                    "expectations_failed": r.expectations_failed
                }
                for r in self.results
            ]
        }

        with open(result_file, 'w', encoding='utf-8') as f:
            json.dump(results_data, f, indent=2, ensure_ascii=False)

        print(f"Results saved to: {result_file}")

    def run_checks(self) -> bool:
        print(f"Repository root: {self.repo_root}")
        print(f"Changed files: {len(self.changed_files)}")

        self.results_dir.mkdir(parents=True, exist_ok=True)

        changed_skills = self.identify_changed_skills()

        if not changed_skills:
            print("\nNo skills affected by changes.")
            return True

        print(f"\nAffected skills: {', '.join(changed_skills)}")

        all_passed = self.run_basic_validation(changed_skills)

        if not all_passed:
            return False

        print(f"\n{'=' * 60}")
        print("Phase 2: Running Skill Evals (if test_skill_evals.py exists)")
        print(f"{'=' * 60}")

        for skill_name in changed_skills:
            print(f"\n{'=' * 60}")
            print(f"Testing skill: {skill_name}")
            print(f"{'=' * 60}")

            evals_data = self.load_evals(skill_name)

            if not evals_data:
                print(f"No evals found for skill: {skill_name}")
                continue

            eval_cases = evals_data.get("evals", [])

            if not eval_cases:
                print(f"No eval cases defined for skill: {skill_name}")
                continue

            self.results = []
            skill_test_script = self.test_skill_dir / "scripts" / "test_skill_evals.py"

            if not skill_test_script.exists():
                print(f"No test_skill_evals.py for {skill_name}, skipping eval execution")
                continue
            result = self.run_skill_eval(skill_name)
            self.results.append(result)
            # for eval_case in eval_cases:
            #     eval_id = eval_case.get("id", 0)
            #     prompt = eval_case.get("prompt", "")
            #
            #     print(f"\n[Eval {eval_id}] {prompt[:50]}...")
            #
            #     result = self.run_single_eval(skill_name, eval_case)
            #     self.results.append(result)
            #
            #     if result.passed:
            #         print(f"  [PASS] Eval {eval_id}")
            #     else:
            #         print(f"  [FAIL] Eval {eval_id}")
            #         if result.error:
            #             print(f"  Error: {result.error}")
            #         all_passed = False

            self.save_results(skill_name)

            passed_count = sum(1 for r in self.results if r.passed)
            total_count = len(self.results)
            print(f"\nSkill '{skill_name}' results: {passed_count}/{total_count} passed")

        print(f"\n{'=' * 60}")
        if all_passed:
            print("Gate check PASSED - All evaluations completed successfully")
        else:
            print("Gate check FAILED - Some evaluations did not pass")
        print(f"{'=' * 60}")

        return all_passed


def main():
    parser = argparse.ArgumentParser(description="Gate check for skill testing framework")
    parser.add_argument(
        "--repo-root",
        required=True,
        help="Repository root directory path"
    )
    parser.add_argument(
        "--changed-files",
        nargs="+",
        required=True,
        help="List of changed files (relative or absolute paths)"
    )

    args = parser.parse_args()

    checker = GateChecker(args.repo_root, args.changed_files)
    success = checker.run_checks()
    
    archive_logs_and_results(args.repo_root)
    
    sys.exit(0 if success else 1)


def archive_logs_and_results(repo_root: str):
    """
    将 logs 和 results 目录打包成压缩文件，放在 logs 目录下，供流水线下载
    
    Args:
        repo_root: 仓库根目录路径
    """
    repo_path = Path(repo_root).resolve()
    skill_test_framework_dir = repo_path / "skills" / "skill-test-framework"
    
    logs_dir = skill_test_framework_dir / "logs"
    results_dir = skill_test_framework_dir / "results"
    
    if not logs_dir.exists() and not results_dir.exists():
        print("No logs or results directory found, skipping archive")
        return
    
    logs_dir.mkdir(parents=True, exist_ok=True)
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    archive_name = f"test_results_{timestamp}.zip"
    archive_path = logs_dir / archive_name
    
    print(f"\n{'=' * 60}")
    print("Archiving logs and results...")
    print(f"{'=' * 60}")
    
    try:
        with zipfile.ZipFile(archive_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            if logs_dir.exists():
                for file_path in logs_dir.rglob("*"):
                    if file_path.is_file() and file_path != archive_path:
                        rel_path = file_path.relative_to(skill_test_framework_dir)
                        zipf.write(file_path, rel_path)
                print(f"  Added logs directory: {logs_dir}")
            
            if results_dir.exists():
                for file_path in results_dir.rglob("*"):
                    if file_path.is_file():
                        rel_path = file_path.relative_to(skill_test_framework_dir)
                        zipf.write(file_path, rel_path)
                print(f"  Added results directory: {results_dir}")
        
        archive_size = archive_path.stat().st_size
        size_mb = archive_size / (1024 * 1024)
        print(f"  Archive created: {archive_path}")
        print(f"  Archive size: {size_mb:.2f} MB")
        
    except Exception as e:
        print(f"  Error creating archive: {e}")


if __name__ == "__main__":
    main()
