import json
import pytest
import sys
from pathlib import Path
from typing import Dict, Any, List, Optional

import yaml

if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

FRAMEWORK_DIR = Path(__file__).parent.parent  # skill-test-framework/
CONFIG_PATH = FRAMEWORK_DIR / "config" / "skill-test.config"
REPO_ROOT = FRAMEWORK_DIR.parent.parent  # 仓库根目录


def load_config() -> Dict[str, Any]:
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)
    return {"skill_dirs": ["skills"], "exclude_skills": []}


CONFIG = load_config()


def get_skill_path(skill_name: str) -> Optional[Path]:
    """根据 skill 名称查找实际路径"""
    for skill_dir_rel in CONFIG.get("skill_dirs", ["skills"]):
        candidate = REPO_ROOT / skill_dir_rel / skill_name
        if candidate.exists() and candidate.is_dir():
            return candidate
    return None


def pytest_configure(config):
    if sys.platform == 'win32':
        try:
            from pytest_html.html_report import HTMLReport
            original_save_report = HTMLReport._save_report

            def patched_save_report(self, report_content):
                self.logfile.write_text(report_content, encoding='utf-8')

            HTMLReport._save_report = patched_save_report
        except ImportError:
            pass


def pytest_addoption(parser):
    parser.addoption("--skill", action="store", default=None, help="Run evals for specific skill")
    parser.addoption("--eval-id", action="store", default=None, help="Run specific eval by ID")


def get_all_skills() -> List[str]:
    """
    扫描所有 skill_dirs 配置的目录，返回包含 SKILL.md 的 skill 名称列表
    """
    skills = set()
    exclude = set(CONFIG.get("exclude_skills", []))
    for skill_dir_rel in CONFIG.get("skill_dirs", ["skills"]):
        skill_dir = REPO_ROOT / skill_dir_rel
        if not skill_dir.exists():
            continue
        for item in skill_dir.iterdir():
            if item.is_dir() and item.name not in exclude:
                if (item / "SKILL.md").exists():
                    skills.add(item.name)
    return sorted(skills)


def get_skills_with_evals() -> List[str]:
    """返回包含 evals/evals.json 的 skill 名称列表"""
    skills = []
    for skill_name in get_all_skills():
        skill_path = get_skill_path(skill_name)
        if skill_path and (skill_path / "evals" / "evals.json").exists():
            skills.append(skill_name)
    return sorted(skills)


def load_evals_json(skill_name: str) -> Optional[Dict[str, Any]]:
    skill_path = get_skill_path(skill_name)
    if not skill_path:
        return None
    evals_path = skill_path / "evals" / "evals.json"
    if not evals_path.exists():
        return None
    try:
        with open(evals_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return None


@pytest.fixture(scope="session")
def skills_dir() -> Path:
    return REPO_ROOT


@pytest.fixture(scope="session")
def all_skills() -> List[str]:
    return get_all_skills()


@pytest.fixture(scope="session")
def skills_with_evals() -> List[str]:
    return get_skills_with_evals()


@pytest.fixture
def evals_data(request, skills_with_evals) -> Dict[str, Any]:
    skill_name = request.param
    data = load_evals_json(skill_name)
    if data is None:
        pytest.skip(f"No evals.json found for skill: {skill_name}")
    return data


@pytest.fixture
def skill_dir(request, skills_dir) -> Path:
    skill_name = request.param
    skill_path = get_skill_path(skill_name)
    if not skill_path:
        pytest.skip(f"Skill directory not found: {skill_name}")
    return skill_path
