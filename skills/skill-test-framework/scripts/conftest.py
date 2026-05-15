import json
import pytest
import sys
from pathlib import Path
from typing import Dict, Any, List, Optional

if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

SKILLS_DIR = Path(__file__).parent.parent.parent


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
    skill的测试范围，如果有些skill不需要测试 可以通过该函数扩展
    :return:
    """
    skills = []
    if SKILLS_DIR.exists():
        for item in SKILLS_DIR.iterdir():
            if item.is_dir() and item.name.startswith("ascendc-") or item.name.startswith(
                    "feature-") or item.name.startswith("ops-") or item.name.startswith("recipes-"):
                skills.append(item.name)
    # 正式环境可以注释掉
    skills.append("skill-test-framework")
    return sorted(skills)


def get_skills_with_evals() -> List[str]:
    """
      仅仅加载带有评测用例集的skill
      :return:
    """
    skills = []
    for skill_name in get_all_skills():
        evals_path = SKILLS_DIR / skill_name / "evals" / "evals.json"
        if evals_path.exists():
            skills.append(skill_name)
    return sorted(skills)


def load_evals_json(skill_name: str) -> Optional[Dict[str, Any]]:
    evals_path = SKILLS_DIR / skill_name / "evals" / "evals.json"
    if not evals_path.exists():
        return None
    try:
        with open(evals_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return None


@pytest.fixture(scope="session")
def skills_dir() -> Path:
    return SKILLS_DIR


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
    skill_path = skills_dir / skill_name
    if not skill_path.exists():
        pytest.skip(f"Skill directory not found: {skill_name}")
    return skill_path
