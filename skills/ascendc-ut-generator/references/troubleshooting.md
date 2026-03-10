# 故障排除指南

> **CompileInfo类型检测** 参见 [compileinfo-detection.md](compileinfo-detection.md) | **常见问题速查** 参见 SKILL.md 主文件

## 编译错误

### op_api 层编译错误

| 症状 | 原因 | 解决方案 |
|------|------|----------|
| `fatal error: aclnn_*.h: No such file` | 算子不支持标准op_api | 删除 op_api UT 目录，跳过此层 |

### op_host 层编译错误

| 症状 | 原因 | 解决方案 |
|------|------|----------|
| `fatal error: xxx_tiling_arch35.h: No such file` | Include路径错误 | 根据测试文件位置计算相对路径 |
| `'BroadcastCompileInfo' is not a member of 'optiling'` | 命名空间错误 | 检测CompileInfo类型，使用正确命名空间 |
| 编译通过但测试用例数为0 | CMake未发现测试文件 | 文件名匹配 `test_*_tiling*.cpp`，触发cmake重配置 |

**Include路径计算**:

| 测试文件位置 | Include路径 |
|-------------|-------------|
| `tests/ut/op_host/` | `../../../op_host/arch35/xxx_tiling_arch35.h` |
| `tests/ut/op_host/arch35/` | `../../../../op_host/arch35/xxx_tiling_arch35.h` |

### op_kernel 层编译错误

| 症状 | 原因 | 解决方案 |
|------|------|----------|
| `cannot find -lpem_davinci` | 算子不支持op_kernel | 删除 op_kernel UT 目录，跳过此层 |

---

## 运行时错误

### Tiling测试

| 症状 | 原因 | 解决方案 |
|------|------|----------|
| `[MissOpImplementation] Segmentation fault` | Tiling实现未链接 | 将测试文件放在 op_host/ 目录 |

### InferShape测试

| 症状 | 原因 | 解决方案 |
|------|------|----------|
| `Expected GRAPH_FAILED, got GRAPH_SUCCESS` | InferShape层不做校验 | 改期望 GRAPH_SUCCESS |
| `workspaceCount != expectWorkspaces.size()` | 参数不完整 | 补充完整参数或删除用例 |

> **关键理解**：InferShape层只做形状推导，不做dtype/shape校验。校验在Tiling层进行。

---

## 跳过条件

| 层级 | 跳过条件 | 判断方法 |
|------|----------|----------|
| op_api | 编译报错 `aclnn_*.h: No such file` | 尝试编译后删除目录 |
| op_kernel | 链接报错 `cannot find -lpem_davinci` | 尝试编译后删除目录 |
| op_host | AICPU类型算子 | 检查源码目录是否缺少 op_host/ |

---

## 修复流程

```
发现错误 → 识别错误类型（见上表）→ 应用解决方案 → 重新编译
    │
    └─ 尝试 ≥ 3次仍未解决 → 报告问题（包含完整错误日志）
```

**修复原则**：
1. 一次只修复一个错误
2. 修复后必须重新编译验证
3. 超过3次尝试仍未解决时，报告问题
