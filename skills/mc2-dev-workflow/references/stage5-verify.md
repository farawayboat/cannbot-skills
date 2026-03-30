---
name: mc2-stage5-verify
description: MC2 新算子 Stage5：编译验证代码合法性
license: MIT
compatibility: opencode
metadata:
  audience: developers
  workflow: mc2-operator-stage5
  stage: 5
---

# Stage 5: 编译验证

> **参考**:
> - 内部规范：`references/REFERENCE.md` 第 6 节（构建命令、SOC 版本）
> - 官方文档：`docs/zh/context/build.md`（build.sh 所有参数详解）
> - 官方文档：`docs/zh/invocation/quick_op_invocation.md`（算子调用指南）

## 阶段目标
编译验证算子代码合法性，输出验证报告。

## 阶段定位
```
Stage 1 → Stage 2 → Stage 3 → Stage 4 → Stage 5 (验证) ✅
```

## 必须输入
| 字段 | 必填 | 示例 |
|------|------|------|
| `op_name` | 是 | `moe_distribute_dispatch_v2` |
| `soc_version` | 否 | `ascend910_93`（默认） |
| `verify_level` | 否 | `full`（默认）/ `host` |

## 验证级别
| 级别 | 范围 | 命令 |
|------|------|------|
| `host` | op_host + op_api + tiling | `--ophost` |
| `full` | 完整（含 kernel） | `--pkg` |

## 执行步骤
```bash
# 1. 环境准备（根据实际安装路径调整）
source ${ASCEND_HOME_PATH}/bin/setenv.bash
# 或
source /usr/local/Ascend/ascend-toolkit/latest/bin/setenv.bash

# 2. 进入项目根目录
cd <project_root>

# 3. 清理
bash build.sh --make_clean

# 4. 编译
bash build.sh --ophost --soc=<soc_version> --ops=<op_name> -j8
# 或
bash build.sh --pkg --soc=<soc_version> --ops=<op_name> -j8
```

## 禁止事项
- ❌ 禁止修改任何代码
- ❌ 禁止忽略错误

## 输出格式

### 验证通过
```markdown
## ✅ 编译验证通过

- 算子: <op_name>
- SOC: <soc_version>
- 耗时: <duration>
- 错误: 0
- 警告: <warning_count>
- 产物: build_out/*.run
```

### 验证失败
```markdown
## ❌ 编译验证失败

- 算子: <op_name>
- SOC: <soc_version>

### 错误详情
1. 文件: <file>:<line>
   类型: <error_type>
   信息: <error_message>

### 修复建议
<具体建议>
```
