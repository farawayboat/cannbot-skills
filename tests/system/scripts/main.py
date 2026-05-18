# -----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# -----------------------------------------------------------------------------------------------------------

import argparse
import json
import os
import subprocess
import sys
import time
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
    def __init__(self, repo_root: str, changed_files: List[str], eval_id: Optional[str] = None, parallel: str = "1"):
        self.repo_root = Path(repo_root).resolve()
        self.changed_files = changed_files
        self.eval_id = eval_id
        self.parallel = parallel
        self.test_skill_dir = self.repo_root / "tests" / "system"
        self.results_dir = self.test_skill_dir / "results"
        self.evals_cases_dir = self.test_skill_dir / "cases"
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
        print(f"Phase 1: 基础验证 (evals.json 结构检查)")
        print(f"{'=' * 60}")

        test_basic_script = self.test_skill_dir / "scripts" / "test_skill_basic.py"
        if not test_basic_script.exists():
            print("Warning: test_skill_basic.py not found, skipping basic validation")
            return True

        t0 = time.time()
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
                print(f"基础验证失败 ✗ ({time.time() - t0:.1f}s)")
                if proc.stderr:
                    print(proc.stderr)
                return False

            print(f"基础验证通过 ✓ ({time.time() - t0:.1f}s)")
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

                cmd = [sys.executable, "-m", "pytest", str(skill_test_script), "--skill", skill_name]
                if self.eval_id:
                    cmd.extend(["--eval-id", self.eval_id])
                cmd.extend([
                    "--html=" + str(self.results_dir / (skill_name + "_evals_validation.html")),
                    "--self-contained-html"
                ])
                if self.parallel != "1":
                    cmd.extend(["-n", self.parallel])
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    encoding='utf-8',
                    errors='replace',
                    env=env,
                    timeout=1200,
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

                cmd = [sys.executable, "-m", "pytest", str(skill_test_script), "--skill", skill_name, "--eval-id",
                     str(eval_id), "--html=" + str(self.results_dir / (skill_name + "_evals_validation.html")),
                     "--self-contained-html"]
                if self.parallel != "1":
                    cmd.extend(["-n", self.parallel])
                proc = subprocess.run(
                    cmd,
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

                # 检测集中式 evals 文件变更：tests/system/cases/<skill_name>_evals.json
                if len(parts) >= 3 and parts[:3] == ("tests", "system", "cases"):
                    filename = parts[-1]
                    if filename.endswith("_evals.json"):
                        skill_name = filename[:-len("_evals.json")]
                        if self.get_skill_dir(skill_name):
                            changed_skills.add(skill_name)

                # 检测 skill 目录下的文件变更
                for skill_dir_rel in self.config.get("skill_dirs", ["skills"]):
                    dir_parts = Path(skill_dir_rel).parts
                    if len(parts) > len(dir_parts) and parts[:len(dir_parts)] == dir_parts:
                        skill_name = parts[len(dir_parts)]
                        skill_dir = self.repo_root / skill_dir_rel / skill_name
                        if skill_dir.exists() and skill_dir.is_dir():
                            changed_skills.add(skill_name)
            except ValueError:
                continue

        # 白名单过滤：仅在白名单中的 skill 才会触发评测
        skill_whitelist = self.config.get("skill_whitelist", [])
        if skill_whitelist:
            skipped = sorted(changed_skills - set(skill_whitelist))
            if skipped:
                print(f"\n白名单过滤 — 跳过的 skill (不在 skill_whitelist 中): {', '.join(skipped)}")
            changed_skills = changed_skills & set(skill_whitelist)

        return sorted(list(changed_skills))

    def load_evals(self, skill_name: str) -> Optional[Dict[str, Any]]:
        evals_path = self.evals_cases_dir / f"{skill_name}_evals.json"
        if not evals_path.exists():
            return None
        try:
            with open(evals_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError) as e:
            print(f"Error loading evals for {skill_name}: {e}")
            return None

    def _cleanup_previous_run(self):
        """清除上次运行的 logs 和 results 目录"""
        import shutil
        for dir_rel in ("logs", "results"):
            target = self.test_skill_dir / dir_rel
            if target.exists():
                shutil.rmtree(target)
                target.mkdir()
                print(f"[清理] {dir_rel}/ ({target})")

    def run_checks(self) -> bool:
        t_total = time.time()
        print(f"Repository root: {self.repo_root}")
        print(f"Changed files: {len(self.changed_files)}")

        self._cleanup_previous_run()
        self.results_dir.mkdir(parents=True, exist_ok=True)

        changed_skills = self.identify_changed_skills()

        if not changed_skills:
            print("\n没有受影响的 skill，跳过测试。")
            return True

        print(f"\n受影响的 skill ({len(changed_skills)}): {', '.join(changed_skills)}")

        # ── Phase 1 ──
        all_passed = self.run_basic_validation(changed_skills)

        if not all_passed:
            print(f"\n总耗时 {time.time() - t_total:.1f}s")
            return False

        # ── Phase 2 ──
        print(f"\n{'=' * 60}")
        print("Phase 2: AI 语义评测")
        print(f"{'=' * 60}")

        phase2_passed = 0
        phase2_total = 0

        for idx, skill_name in enumerate(changed_skills, 1):
            evals_data = self.load_evals(skill_name)
            eval_cases = evals_data.get("evals", []) if evals_data else []

            if not eval_cases:
                print(f"\n[{idx}/{len(changed_skills)}] {skill_name} — 无评测用例，跳过")
                continue

            phase2_total += 1
            print(f"\n[{idx}/{len(changed_skills)}] {skill_name} — {len(eval_cases)} 个评测用例")

            skill_test_script = self.test_skill_dir / "scripts" / "test_skill_evals.py"
            if not skill_test_script.exists():
                print(f"  test_skill_evals.py 不存在，跳过")
                continue

            self.results = []
            t_skill = time.time()
            result = self.run_skill_eval(skill_name)
            self.results.append(result)
            elapsed = time.time() - t_skill

            if result.passed:
                phase2_passed += 1
            status = "✓ 通过" if result.passed else "✗ 失败"
            print(f"  {status} ({elapsed:.1f}s)")

        phase2_all_passed = (phase2_passed == phase2_total and phase2_total > 0)
        all_passed = all_passed and (phase2_passed == phase2_total)

        print(f"\n{'=' * 60}")
        if all_passed:
            print(f"全部通过 — {phase2_total} 个 skill 验证完成 ({time.time() - t_total:.1f}s)")
        else:
            if not phase2_all_passed and phase2_total > 0:
                print(f"Phase 2 存在失败 — {phase2_total} 个 skill, {phase2_passed} 通过 ({time.time() - t_total:.1f}s)")
            else:
                print(f"Phase 1 存在失败 ({time.time() - t_total:.1f}s)")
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
    parser.add_argument(
        "--eval-id",
        default=None,
        help="Run specific eval case by ID (forwarded to pytest)"
    )
    parser.add_argument(
        "--parallel", "-p",
        type=str,
        default="1",
        help="Number of parallel pytest workers via pytest-xdist "
             "(default: 1 = sequential, 'auto' = all CPUs, "
             "or specify a number like '4')"
    )

    args = parser.parse_args()

    checker = GateChecker(args.repo_root, args.changed_files, args.eval_id, args.parallel)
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
    skill_test_framework_dir = repo_path / "tests" / "system"
    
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
