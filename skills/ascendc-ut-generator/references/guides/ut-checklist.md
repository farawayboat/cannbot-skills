# UT 生成完整检查清单

> SKILL.md 中保留精简版核心检查项，此文件为完整版。

---

## 前置阶段

- [ ] 已确认算子仓类型（ops-math/ops-nn/ops-transformer/ops-cv）
- [ ] 已加载仓库适配器
- [ ] 已检查源码目录结构
- [ ] 已确认 SoC 版本（查看设计文档或算子文档）
- [ ] 已确认支持的 dtype 和 format
- [ ] 已检测 UT 存在性（决定生成模式 vs 覆盖率增强模式）

---

## 覆盖率增强模式（UT 已存在）

- [ ] 已收集算子基本信息（框架、名称、输出路径）
- [ ] 已获取初始覆盖率基线
- [ ] 已分析未覆盖代码区域
- [ ] 已迭代实现测试用例
- [ ] 覆盖率达到目标（90%+ 推荐）
- [ ] 已生成最终报告（可覆盖/无法覆盖代码清单）
- [ ] 已输出进入条件清单

---

## UT 生成模式（UT 不存在）

### op_host 层（P0，优先）

**准备工作**：
- [ ] 已检测 CompileInfo 类型（检测方法见 [compileinfo-detection.md](compileinfo-detection.md)）
  - `BroadcastCompileInfo` → 使用 `Ops::Base::` 命名空间
  - `<Op>CompileInfo` → 使用 `optiling::` 命名空间

**Tiling 测试**：
- [ ] 已配置 NodeAttrs（算子属性，查看源码中的 `GetAttr` 调用）
- [ ] 已配置 NodeInputTd（dtype/format 配置）
- [ ] 失败场景最先编写（不支持的 dtype、空 tensor 等）
- [ ] 成功场景覆盖各 dtype
- [ ] 编译通过

**InferShape 测试**：
- [ ] 已配置 NodeAttrs（如有属性要求）
- [ ] 动态 Shape 场景正确处理（-2 传播）
- [ ] 编译通过

### op_api 层（P1，按需）

- [ ] 确认算子支持标准 op_api（检查是否有 `aclnn_<op>.h`）
- [ ] 异常用例最先编写
  - [ ] nullptr 测试
  - [ ] 无效 dtype 测试
  - [ ] shape 不匹配测试
  - [ ] 超过 8 维测试
- [ ] 正常用例覆盖所有支持的 dtype
- [ ] 边界用例（空 tensor、0 维）
- [ ] 编译通过

### op_kernel 层（P2，按需）

**类型确认**：
- [ ] 已确认 Kernel 类型（AscendC vs AICPU）
  - AscendC: 使用 `tikicpulib.h` + `ICPU_RUN_KF`
  - AICPU: 使用 `NodeDefBuilder` + `RUN_KERNEL`

**AscendC Kernel**：
- [ ] 边界输入先行
- [ ] Tiling 参数正确配置（手动设置或自动获取）
- [ ] 内存对齐（32 字节）
- [ ] 编译通过

**AICPU Kernel**：
- [ ] 正常计算验证
- [ ] 编译通过

### op_graph / graph_plugin 层（P3，按需）

- [ ] 确认是否存在 op_graph/ 或 graph_plugin/ 目录
- [ ] 按仓库适配器说明编写测试
- [ ] 编译通过

---

## 验证阶段

**覆盖率判断**：
- [ ] 已判断覆盖率类型（全局 vs 单算子）
  - 查看 `lcov --list` 输出中的文件路径
  - 多个算子路径 → 全局覆盖率，需提取
  - 仅当前算子路径 → 单算子覆盖率，直接使用

**覆盖率提取**（如为全局覆盖率）：
- [ ] 已使用 `lcov --extract` 提取单算子覆盖率
- [ ] 提取路径包含所有支持的层级

**覆盖率验证**：
- [ ] 行覆盖率 ≥ 80%
- [ ] 函数覆盖率 ≥ 80%
- [ ] 分支覆盖率 ≥ 80%（推荐，非必须）
- [ ] 如覆盖率不达标，跳转到"覆盖率增强流程"

**报告生成**：
- [ ] 已生成 UT 生成总结（使用 [ut-summary-template.md](ut-summary-template.md)）

---

## 故障排除快速参考

| 症状 | 可能原因 | 解决方案 |
|------|----------|----------|
| `GRAPH_FAILED` (4294967295) | 缺少 NodeAttrs | 查看源码添加属性配置 |
| `aclnn_*.h: No such file` | 不支持标准 op_api | 删除 op_api UT 目录 |
| `cannot find -lpem_davinci` | 不支持 op_kernel | 删除 op_kernel UT 目录 |
| 测试用例数为 0 | CMake 未发现文件 | 检查文件名匹配 `test_*` 模式 |

> 详细故障排除见 [troubleshooting.md](troubleshooting.md)