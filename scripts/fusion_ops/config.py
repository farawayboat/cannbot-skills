"""
项目配置加载模块

所有路径配置从 config.yaml 加载，不再硬编码。
Python 脚本统一通过此模块获取路径：

    from scripts.fusion_ops.config import cfg
    print(cfg.workspace_root)
    print(cfg.ops_math)
"""

import os
import yaml
from pathlib import Path

# 项目根目录（通过文件位置自动检测，不硬编码）
REPO_ROOT = Path(__file__).resolve().parent.parent.parent  # opencann-skills root
TEAM_DIR = REPO_ROOT / "teams" / "ascendc-ascendc-fusion-ops-team"
PROJECT_ROOT = REPO_ROOT  # backward compat

_CONFIG_PATH = TEAM_DIR / "config.yaml"
_EXAMPLE_PATH = TEAM_DIR / "config.example.yaml"


class Config:
    """从 config.yaml 加载的项目配置"""

    def __init__(self):
        if _CONFIG_PATH.exists():
            with open(_CONFIG_PATH) as f:
                data = yaml.safe_load(f) or {}
        elif _EXAMPLE_PATH.exists():
            with open(_EXAMPLE_PATH) as f:
                data = yaml.safe_load(f) or {}
        else:
            data = {}

        # 工作空间
        self.workspace_root = Path(data.get("workspace_root", PROJECT_ROOT.parent))

        # 目标仓库
        repos = data.get("repos", {})
        self._resolve_repo = lambda name, default: (
            Path(repos[name]) if repos.get(name) and Path(repos[name]).is_absolute()
            else self.workspace_root / repos.get(name, default)
        )
        self.ops_math = self._resolve_repo("ops_math", "ops-math")
        self.ops_nn = self._resolve_repo("ops_nn", "ops-nn")
        self.ops_cv = self._resolve_repo("ops_cv", "ops-cv")
        self.ops_transformer = self._resolve_repo("ops_transformer", "ops-transformer")
        self.repos = {
            "ops-math": self.ops_math,
            "ops-nn": self.ops_nn,
            "ops-cv": self.ops_cv,
            "ops-transformer": self.ops_transformer,
        }

        # CANN
        cann = data.get("cann", {})
        self.cann_home = Path(
            os.environ.get("ASCEND_HOME_PATH", "")
            or cann.get("home", "/usr/local/Ascend/ascend-toolkit/latest")
        )
        benchmark = cann.get("benchmark", "")
        self.cann_benchmark = Path(benchmark) if benchmark else None

        # 工具
        tools = data.get("tools", {})
        opstest = tools.get("opstest", "")
        self.opstest_dir = Path(opstest) if opstest else None
        self.ttk_dir = self.opstest_dir / "tbetoolkits" if self.opstest_dir else None
        opencode = tools.get("opencode_bin", "")
        self.opencode_bin = opencode if opencode else None

        # 项目内部目录
        self.project_root = PROJECT_ROOT
        self.output_dir = PROJECT_ROOT / "output"
        self.docs_dir = PROJECT_ROOT / "docs"
        self.agents_dir = PROJECT_ROOT / "agents"
        self.scripts_dir = PROJECT_ROOT / "scripts"


# 单例
cfg = Config()

# 兼容旧代码的导出（逐步迁移后可删除）
AGENT_DIR = cfg.project_root
OUTPUT_DIR = cfg.output_dir
WORKSPACE = cfg.workspace_root
DEFAULT_CANN_PATH = cfg.cann_home
