---
name: mc2-stage4-kernel
description: MC2 新算子 Stage4：实现 op_kernel 计算逻辑
license: MIT
compatibility: opencode
metadata:
  audience: developers
  workflow: mc2-operator-stage4
  stage: 4
---

# Stage 4: Kernel 计算逻辑实现

> **参考**:
> - 内部规范：`references/REFERENCE.md`（目录结构、命名规范）
> - 本地文档：`asc-devkit/docs/api/context/基础数据搬运.md`、`asc-devkit/docs/api/context/同步控制简介.md`（搬运与同步约束）
> - 本地文档：`asc-devkit/docs/api/context/printf.md`、`asc-devkit/docs/api/context/assert.md`（调试与断言）
> - 本地文档：`asc-devkit/docs/api/context/README.md`（API 文档索引）
> - 项目文档：`docs/zh/develop/aicore_develop_guide.md`（Kernel 实现）

## 阶段目标
实现 `op_kernel` 层的计算逻辑，包括必要的架构特定实现（arch32/arch35）。本阶段不重新设计 `TilingKey`，仅根据 Stage 3 已定义的 `TilingKey` 实现不同执行路径。

## 框架参考

- 优先参考 `references/skeleton/new_op/` 中的 `op_kernel/` 骨架
- 再按照本文件要求补齐 kernel 类、主实现，并基于 Stage 3 的 `TilingKey` 设计实现分支
- 默认保持 skeleton 的目录框架和 `CMakeLists.txt` 不变

## 阶段关注点

- 先确认 Kernel 计算链路，再补充架构特定分支
- 先确认数据搬运、计算顺序和同步点，再处理性能优化
- 如涉及精度敏感操作，提前标记后续运行验证重点
- 头文件路径必须与同级 `mc2/` 正式算子风格一致，避免误引用 `experimental/` 下同名头文件

## 阶段开始确认

- 是否按 Stage 3 已定义的 TilingKey 分支实现？
- 是否有额外的 arch32/arch35 分支要求？
- 是否有精度或同步方面的特别约束？

## 建议调用能力

- `ascendc-docs-search`：查找 Kernel 示例、API 用法和架构特定写法
- `ascendc-api-best-practices`：核对搬运、计算、Cast、对齐和同步约束

## 必须输入
| 字段 | 必填 | 示例 |
|------|------|------|
| `op_name` | 是 | `my_new_operator` |
| `OpClass` | 是 | `MyNewOperator` |
| `algorithm_desc` | 是 | `output = input * (1.0 - scale)` |
| `io_layout` | 是 | `ND format, [batch, hidden]` |
| `dtype_support` | 是 | `float16, float32` |
| `need_arch_split` | 否 | `true` |

## 允许修改范围
- `mc2/<op_name>/op_kernel/` - Kernel 实现
- `mc2/<op_name>/tests/` - 测试
- `mc2/<op_name>/docs/` - 文档
- `mc2/<op_name>/README.md`

## 禁止事项
- ❌ 禁止修改 op_api/op_host
- ❌ 禁止修改其他算子目录
- ❌ 禁止凭空承诺性能/精度

## 必须产出
1. `op_kernel/<op_name>.h` - Kernel 类定义
2. `op_kernel/<op_name>.cpp` - Kernel 主实现
3. 可选：`op_kernel/arch32/<op_name>_arch32.cpp`
4. 可选：`op_kernel/arch35/<op_name>_arch35.cpp`

## 执行步骤
1. 实现 `<op_name>.h` 和 `<op_name>.cpp`
2. 基于 Stage 3 的 `TilingKey` 实现不同分支逻辑
3. 如需架构特定实现：创建 `arch32/` 和 `arch35/` 目录及文件
4. 更新文档和测试

## 完成清单格式
```markdown
## Stage 4 完成

### 修改文件
- mc2/<op_name>/op_kernel/<op_name>.h ✅
- mc2/<op_name>/op_kernel/<op_name>.cpp ✅
- mc2/<op_name>/op_kernel/<op_name>_tiling_key.h ✅

### 风险点
- [ ] 未在真实 NPU 环境测试
- [ ] 需要在 Ascend 环境验证

### 下一步
- 执行 Stage 5 (mc2-dev-workflow) 验证编译
```

## 阶段检查清单

- [ ] 是否明确计算流程
- [ ] 是否明确数据搬运与同步点
- [ ] 是否处理 arch32 / arch35 分支
- [ ] 是否避免凭空承诺性能/精度
- [ ] 是否更新测试与文档
