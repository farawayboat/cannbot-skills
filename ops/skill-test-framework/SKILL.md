---
name: skill-test-framework
description: skill测试框架门禁检查技能。基于变更文件动态识别受影响的skills，自动加载并执行对应skills目录下的evals评测用例，输出测试结果报告。用于CI/CD门禁检查，确保skills代码变更质量。触发关键词：门禁检查、gate check、skill测试、eval评测、变更检测。
---

# Skill测试框架门禁检查

基于变更文件识别受影响的skills，执行对应的评测用例，输出测试结果。

## 核心工作流程

```
输入：repo_root + changed_files
    │
    ├─ 步骤1：识别受影响的skills
    │   └─ 从变更文件路径中提取 skills/<skill_name>/*
    │
    ├─ 步骤2：加载评测用例
    │   └─ 读取 skills/<skill_name>/evals/evals.json
    │
    ├─ 步骤3：执行评测
    │   ├─ 调用 ops/skill-test-framework/scripts/run_eval.py
    │
    ├─ 步骤4：保存结果
    │   └─ 输出到 ops/skill-test-framework/results/
    │
    └─ 返回：通过/失败状态
```

## 输入参数

| 参数 | 必填 | 说明 | 默认值 |
|------|------|------|--------|
| `repo_root` | **必填** | 仓库根目录的绝对路径 | - |
| `changed_files` | **必填** | 变更文件列表（空格分隔，支持相对或绝对路径） | - |
| `--parallel` / `-p` | 否 | 并行 worker 数，`auto`=全部CPU，或指定数字如 `4` | `1` (顺序执行) |

## 输出结果

| 文件 | 说明 |
|------|------|
| `results/<skill_name>_<timestamp>.json` | 每个受影响skill的测试结果报告 |

### 结果文件结构

```json
{
  "skill_name": "ascendc-aclnn-execute",
  "timestamp": "20260509_143000",
  "repo_root": "/path/to/repo",
  "changed_files": ["skills/ascendc-aclnn-execute/SKILL.md"],
  "total_evals": 10,
  "passed_evals": 8,
  "failed_evals": 2,
  "results": [
    {
      "eval_id": 1,
      "passed": true,
      "prompt": "执行aclnnAdd算子测试...",
      "expected_output": "执行完成...",
      "actual_output": "...",
      "error": "",
      "expectations": ["..."],
      "expectations_met": ["..."],
      "expectations_failed": []
    }
  ]
}
```

## 执行流程

### 步骤1：识别受影响的skills

遍历变更文件列表，提取 `skills/` 目录下的文件所属的skill名称。

```python
changed_skills = set()

for file_path in changed_files:
    # 解析相对路径
    rel_path = file_path.relative_to(repo_root)
    parts = rel_path.parts
    
    # 识别 skills/<skill_name>/* 路径
    if len(parts) >= 2 and parts[0] == "skills":
        skill_name = parts[1]
        skill_dir = skills_dir / skill_name
        if skill_dir.exists():
            changed_skills.add(skill_name)
```

**识别规则**：
- 文件路径在 `skills/<skill_name>/` 目录下
- skill 目录必须存在
- 返回去重后的 skill 名称列表

### 步骤2：加载评测用例

读取每个受影响skill的评测配置文件。

```python
evals_path = skills_dir / skill_name / "evals" / "evals.json"

if not evals_path.exists():
    print(f"No evals found for skill: {skill_name}")
    continue

with open(evals_path, 'r', encoding='utf-8') as f:
    evals_data = json.load(f)

eval_cases = evals_data.get("evals", [])
```

**evals.json 格式要求**：

```json
{
  "skill_name": "skill-name",
  "evals": [
    {
      "id": 1,
      "prompt": "测试场景描述",
      "expected_output": "预期输出描述",
      "files": [],
      "expectations": ["期望1", "期望2"]
    }
  ]
}
```

### 步骤3：执行评测

检查并调用 skill 级别的测试脚本。

```python
skill_test_script = skill_dir / "scripts" / "test_skill_evals.py"

if skill_test_script.exists():
    env = os.environ.copy()
    env["EVAL_PROMPT"] = prompt
    env["EVAL_EXPECTED"] = expected_output
    env["EVAL_EXPECTATIONS"] = json.dumps(expectations)
    env["SKILL_DIR"] = str(skill_dir)
    
    proc = subprocess.run(
        [sys.executable, str(skill_test_script), "--eval-id", str(eval_id)],
        capture_output=True,
        text=True,
        env=env,
        timeout=300,
        cwd=str(skill_dir)
    )
    
    # 返回码 0 表示通过
    passed = (proc.returncode == 0)
else:
    # 无测试脚本，跳过评测
    passed = True
```

**环境变量传递**：

| 变量名 | 说明 |
|--------|------|
| `EVAL_PROMPT` | 当前评测用例的 prompt |
| `EVAL_EXPECTED` | 预期输出 |
| `EVAL_EXPECTATIONS` | 期望列表（JSON格式） |
| `SKILL_DIR` | skill 目录路径 |

**test_eval.py 规范**：

```python
#!/usr/bin/env python3
import argparse
import os
import sys

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--eval-id", required=True)
    args = parser.parse_args()
    
    prompt = os.environ.get("EVAL_PROMPT", "")
    expected = os.environ.get("EVAL_EXPECTED", "")
    expectations = os.environ.get("EVAL_EXPECTATIONS", "[]")
    skill_dir = os.environ.get("SKILL_DIR", "")
    
    # 执行测试逻辑
    # ...
    
    # 返回 0 表示通过，非 0 表示失败
    sys.exit(0 if passed else 1)

if __name__ == "__main__":
    main()
```

### 步骤4：保存结果

将测试结果保存为 JSON 文件。

```python
results_dir = repo_root / "ops" / "skill-test-framework" / "results"
timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
result_file = results_dir / f"{skill_name}_{timestamp}.json"

results_data = {
    "skill_name": skill_name,
    "timestamp": timestamp,
    "total_evals": len(results),
    "passed_evals": sum(1 for r in results if r.passed),
    "failed_evals": sum(1 for r in results if not r.passed),
    "results": [...]
}

with open(result_file, 'w', encoding='utf-8') as f:
    json.dump(results_data, f, indent=2, ensure_ascii=False)
```

## 使用方式

### 命令行调用

```bash
python ops/skill-test-framework/scripts/main.py \
    --repo-root /path/to/repo \
    --changed-files skills/ascendc-aclnn-execute/SKILL.md skills/ascendc-st-design/evals/evals.json
```

### 通过 gate_check.sh 调用

```bash
# 方式1：环境变量
export CHANGED_FILES="skills/ascendc-aclnn-execute/SKILL.md skills/ascendc-st-design/evals/evals.json"
export REPO_ROOT="/path/to/repo"
./CI/gate_check.sh

# 方式2：Git 自动检测（自动获取 HEAD 变更）
./CI/gate_check.sh

# 方式3：指定目标分支对比
export TARGET_BRANCH="main"
./CI/gate_check.sh
```

### CI/CD 集成

```yaml
# .gitlab-ci.yml 示例
gate_check:
  stage: test
  script:
    - |
      CHANGED_FILES=$(git diff --name-only $CI_MERGE_REQUEST_DIFF_BASE_SHA $CI_COMMIT_SHA)
      export CHANGED_FILES
    - ./CI/gate_check.sh
  only:
    - merge_requests
```

### 并行执行 (pytest-xdist)

Phase 2 的 eval 用例相互独立，可通过 `--parallel` 并行执行以缩短测试时间：

```bash
# 自动使用所有 CPU 核心
python ops/skill-test-framework/scripts/main.py \
    --repo-root /path/to/repo \
    --changed-files skills/foo/SKILL.md \
    --parallel auto

# 指定 4 个并行 worker
python ops/skill-test-framework/scripts/main.py \
    --repo-root /path/to/repo \
    --changed-files skills/foo/SKILL.md \
    -p 4
```

默认 `--parallel 1` 保持顺序执行，向后兼容。需要 `pytest-xdist>=3.0.0`。

## 关键注意事项

1. **变更识别**：只有 `skills/` 目录下的变更才会触发评测
2. **evals.json 必需**：skill 必须有 `evals/evals.json` 文件才会执行评测
3. **test_eval.py 可选**：无 `scripts/test_eval.py` 时跳过评测，默认通过
4. **超时设置**：Skill 批量评测超时时间为 1200 秒（20 分钟），单个评测用例超时时间为 300 秒（5 分钟）
5. **退出码**：所有评测通过返回 0，任一失败返回 1

## 目录结构

```
ops/skill-test-framework/
├── SKILL.md              # 本文档
├── evals/                # 框架自身的评测用例（预留）
├── results/              # 测试结果输出目录
└── scripts/
    ├── main.py           # 主程序入口
    └── conftest.py       # pytest 配置（预留）
```