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
> - 本地文档：`asc-devkit/docs/quick_start.md`（编译安装与 UT 验证）
> - 本地文档：`asc-devkit/docs/api/context/ICPU_RUN_KF.md`（CPU 侧验证调用方式）
> - 本地文档：`asc-devkit/docs/api/context/CPU孪生调试.md`、`asc-devkit/docs/api/context/printf.md`、`asc-devkit/docs/api/context/assert.md`（运行验证与调试）
> - 项目文档：`docs/zh/context/build.md`、`docs/zh/invocation/quick_op_invocation.md`（构建与调用）

## 阶段目标
Stage 5 分为两个部分：编译验证与运行验证。

## 阶段开始确认

- 本次只做编译验证还是也要做运行验证？
- 是否有只能编译不能运行的环境限制？
- 是否有需要优先关注的验证风险点？

## 框架参考

- 优先参考 `references/skeleton/new_op/` 中的 `tests/`、`docs/`、`README.md` 骨架
- 再按照本文件要求补齐编译验证或运行验证输出
- 默认保持 skeleton 的目录框架和 `CMakeLists.txt` 不变

- 编译验证：确认代码能够通过构建，仅关注编译结果
- 运行验证：在可运行环境下确认行为正确，并结合 runtime / precision 能力定位问题

## 阶段定位
```
Stage 1 → Stage 2 → Stage 3 → Stage 4 → Stage 5 (验证) ✅
```

## 必须输入
| 字段 | 必填 | 示例 |
|------|------|------|
| `op_name` | 是 | `moe_distribute_dispatch_v2` |
| `soc_version` | 否 | `ascend910_93`（默认） |
| `verify_type` | 否 | `compile`（默认）/ `run` |

## 验证类型
| 类型 | 范围 | 说明 |
|------|------|------|
| `compile` | 仅编译 | 适用于只能编译、不能运行的环境 |
| `run` | 编译 + 运行 | 适用于可实际执行算子的环境 |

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

# 4. 编译（默认使用 --pkg 做完整编译验证）
bash build.sh --pkg --soc=<soc_version> --ops=<op_name> -j8
# 如需缩小范围，可按需补充 --ophost / --opapi / --opkernel 的定向检查

# 5. 保存日志（推荐）
bash build.sh --pkg --soc=<soc_version> --ops=<op_name> -j8 2>&1 | tee output/logs/<op_name>_<verify_type>.log
```

## 禁止事项
- ❌ 禁止新增功能或偏离当前阶段目标
- ❌ 禁止忽略错误

## 允许的最小修复

- 允许为通过编译/构建做最小必要收口修复
- 修复必须记录：修改了什么、为什么需要修改、是否改变语义
- 不得借编译修复之名继续扩展新功能

## 输出格式

### 编译验证通过
```markdown
## ✅ 编译验证通过

- 算子: <op_name>
- SOC: <soc_version>
- 耗时: <duration>
- 错误: 0
- 警告: <warning_count>
- 产物: <build_artifacts>
```

### 编译验证失败
```markdown
## ❌ 编译验证失败

- 算子: <op_name>
- SOC: <soc_version>
- 日志: output/logs/<op_name>_<verify_type>.log

### 错误详情
1. 文件: <file>:<line>
   类型: <error_type>
   信息: <error_message>

### 错误分类
- 代码错误 / 构建链错误 / 环境错误

### 修复建议
<具体建议>
```

### 运行验证通过
```markdown
## ✅ 运行验证通过

- 算子: <op_name>
- SOC: <soc_version>
- 输入用例: <case_desc>
- 输出结果: 通过
- 误差: <error_metric>
- 运行时长: <duration>
```

### 运行验证失败
```markdown
## ❌ 运行验证失败

- 算子: <op_name>
- SOC: <soc_version>

### 问题类型
- runtime / precision / other

### 现象
- <symptom>

### 定位建议
<具体建议>
```
