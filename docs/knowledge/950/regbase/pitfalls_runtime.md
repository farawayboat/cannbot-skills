<!-- @platform: ascend950 -->
<!-- @topic: runtime, ttk -->
# Runtime & TTK Pitfalls (ascend950 / regbase)

Source: `docs/knowledge/common_pitfalls.md` -- sections 7, 8, 17, 23.
Platform-adapted for ascend950 regbase paradigm.

---

<!-- @agents: comp @topic: runtime @platform: ascend950 -->
<!-- @keywords: LD_LIBRARY_PATH, 安装, 重编译, JIT, compileInfo, nullptr, ASCEND_CUSTOM_OPP_PATH -->
## 7. 运行时陷阱

### 7.1 安装后需更新 LD_LIBRARY_PATH

自定义算子包安装后，必须设置 LD_LIBRARY_PATH 才能找到算子库：

```bash
export LD_LIBRARY_PATH=${ASCEND_HOME_PATH}/opp/vendors/<vendor>/op_api/lib:${LD_LIBRARY_PATH}
```

### 7.2 修改后必须重新编译+安装

修改任何算子代码后，需要：
1. 重新编译 (`bash build.sh --pkg ...`)
2. 重新安装 (`./build_out/cann-*.run`)
3. 重新设置 LD_LIBRARY_PATH

跳过任何一步都会导致运行旧代码。

### 7.3 --jit 与 --ops 互斥

```bash
# 错误：不能同时使用
bash build.sh --pkg --jit --ops=abs  # -- 报错

# 正确：JIT 模式编译所有算子
bash build.sh --pkg --jit --soc=ascend950
```

### 7.4 自定义算子 compileInfo nullptr

**严重级别**：运行时崩溃

通过 `ASCEND_CUSTOM_OPP_PATH` 加载自定义算子包时，CANN 框架可能不触发
`TilingParse` 回调，导致 `compileInfo` 指针为 nullptr。

表现：`compileInfo is nullptr!` 错误，Tiling 计算无法进行。

防御方案：
1. **Tiling 代码 nullptr 回退**：在 `DoTiling()` 入口检查 compileInfo，
   如为 nullptr 则运行时查询 `context->GetPlatformInfo()` 获取硬件参数
2. **binary.json 中填充 compileInfo**：在构建阶段将硬件参数写入 JSON
3. 两者都做最安全（belt-and-suspenders）

涉及的 tiling 代码位置：`IMPL_OP_OPTILING(<Op>).TilingParse<CompileInfo>(...)` 注册处。

<!-- /§7 -->

---

<!-- @agents: impl,val,ttk @topic: checklist @platform: ascend950 -->
<!-- @keywords: 检查清单, checklist, _def.cpp, _tiling.cpp, kernel, _struct.h, binary.json, example -->
## 8. 代码生成检查清单

生成算子代码后，检查以下项目：

### 8.1 _def.cpp 检查
- [ ] 类名 PascalCase，与算子功能一致
- [ ] Input/Output 的 DataType 和 Format 数组长度一致
- [ ] 多输入时，dtype 按位置对应
- [ ] ExtendCfgInfo 指向正确的核函数文件
- [ ] OP_ADD 注册名与类名一致

### 8.2 _tiling_arch35.cpp 检查
- [ ] 包含了正确的 tiling 头文件
- [ ] 根据 dtype 正确计算 tiling 参数
- [ ] 设置了 Workspace 大小
- [ ] 设置了 TilingKey（不同 dtype 路径不同）
- [ ] 设置了 BlockDim
- [ ] 属性按正确位置读取
- [ ] 所有指针都有空检查
- [ ] IMPL_OP_OPTILING 注册名与 _def.cpp 的类名一致

### 8.3 _apt.cpp 检查
- [ ] 核函数名为 snake_case
- [ ] 参数列表与算子输入/输出对应（含 workspace 和 tiling）
- [ ] KERNEL_TASK_TYPE_DEFAULT 设置正确
- [ ] REGISTER_TILING_DEFAULT 类型正确
- [ ] 所有 TilingKey 都有对应的处理分支

### 8.4 _regbase.h 检查（ascend950）
- [ ] 计算流程完整：DataCopy(Load) -> (Cast) -> Compute -> (Cast) -> DataCopy(Store)
- [ ] 半精度类型通过 LoadDist::DIST_UNPACK_B16 + CastTrait 处理
- [ ] BF16 特殊处理路径正确
- [ ] RegTensor/MaskReg 声明在 `__VEC_SCOPE__` 内
- [ ] 循环变量为 `uint16_t`
- [ ] 归约算法有 fallback 路径（当输入小于 4*V_LENGTH 时不进入 Binary-Add 多步归约）
- [ ] 所有被读取的 UB 地址在之前都被显式写入过（无未初始化读取）

### 8.5 _struct.h / _tiling_data.h 检查
- [ ] TilingData 包含 baseTiling 字段（EleBaseTilingData 或对应类型）
- [ ] 自定义属性字段类型和数量与 tiling.cpp 一致
- [ ] Include guard 存在且唯一

### 8.6 example 检查
- [ ] `GetShapeSize(shape) == hostData.size()`（shape 和数据分配严格一致）
- [ ] 输出 tensor 的 shape 和 hostData 也同步
- [ ] aclnn 接口名与 _def.cpp 注册的类名匹配（aclnn + ClassName）
- [ ] 包含正负数混合测试数据（覆盖分支逻辑）
- [ ] Attribute 枚举值使用 `ge::DT_*` / `ACL_*` 宏，不硬编码数字
- [ ] FP8/E8M0 相关类型使用 `ge::DT_FLOAT8_E4M3` / `ge::DT_FLOAT8_E8M0` 枚举，不猜测值

### 8.7 ops-nn 完整性检查
- [ ] `op_host/CMakeLists.txt` 存在且包含 `add_modules_sources`
- [ ] `op_host/config/<soc>/` 下有 `_binary.json` 和 `_simplified_key.ini`
- [ ] binary.json 中每种 dtype 都有对应条目，且 name 与 _def.cpp 一致

<!-- /§8 -->

---

<!-- @agents: ttk @topic: ttk_fake_pass @platform: ascend950 -->
<!-- @keywords: TTK, STC_OPERATOR_NOT_FOUND, 假通过, stc, dyn, 精度测试 -->
## 17. TTK 精度测试：自定义算子的 STC_OPERATOR_NOT_FOUND 假通过

### 17.1 问题描述

TTK 在 op 模式 CSV 中使用 stc（静态编译）路径时，通过 `impl.{op_file}` 或 `impl.ops_*.{op_file}` 导入算子 Python 编译函数。该搜索路径仅覆盖 CANN 内置算子（`opp/built-in/op_impl/ai_core/tbe/impl/`），**不搜索 vendor 目录**（`opp/vendors/*/op_impl/`）。

对自定义 Ascend C 算子，stc 路径返回 `STC_OPERATOR_NOT_FOUND`，但 TTK 的 `_filter_fake_fail()` 将其视为非真实失败，最终 `PRECISION_STATUS: PASS`——这是虚假通过，实际未执行任何精度对比。

### 17.2 如何识别假通过

检查 TTK result CSV 中 `stc_precision` 列：
- **真实通过**：`stc_precision = 100.0%`（或其他百分比数值）
- **假通过**：`stc_precision = STC_OPERATOR_NOT_FOUND`

如果所有四列精度值（`dyn_precision`、`stc_precision`、`cst_precision`、`bin_precision`）均为占位字符串而非数值，则该用例未经过任何精度验证。

### 17.3 三种编译模式对比

| 模式 | 开关 | 算子查找方式 | 自定义算子支持 |
|------|------|------------|--------------|
| **stc**（静态） | `-s` | `import impl.{op_file}` -> 仅 built-in | 不支持 |
| **dyn**（动态） | `-d` | `import impl.dynamic.{op_file}` -> built-in + ops-info 注册 | 需注册 |
| **bin**（二进制匹配） | 自动 | `ASCEND_OPP_KERNEL_PATH` 下的预编译 kernel | 需安装 kernel 包 |

### 17.4 正确的 TTK 调用方式

对自定义算子，**必须同时开启 stc 和 dyn 模式**（`-s -d`），让 TTK 在 stc 找不到时回退到 dyn 路径。不要使用 `-s -d=false`（仅 stc 模式），这会导致自定义算子全部假通过。

```bash
# 正确：同时开启 stc + dyn
bash run.sh test.csv -s -d

# 错误：仅 stc，自定义算子假通过
bash run.sh test.csv -s -d=false
```

### 17.5 op_api (aclnn) 模式的注意事项

op_api 模式通过 `aclnn{OpName}` C 接口调用算子，需要：

1. **安装 .run 包**：`build.sh --pkg` 编译后执行 `.run` 安装到 `opp/vendors/`
2. **头文件可发现**：TTK 的 `OpApiInfoKeeper` 通过解析 `{arch}-{os}/include/aclnnop/` 下的 `.h` 文件发现 API，vendor 头文件需链接到该目录
3. **动态库可加载**：`libcust_opapi.so` 需要在 `LD_LIBRARY_PATH` 中，且 TTK 的 `_load_op_api_dll()` 需要加载它
4. **符号依赖**：`libcust_opapi.so` 依赖 built-in `libopapi_*.so` 的符号，加载时需使用 `RTLD_GLOBAL`

### 17.6 precision_test.py 的安全机制

`precision_test.py` 包含以下防护措施：
- `_has_real_precision()`：检查 result CSV 中至少一列精度值为真实数值
- **UNTESTED 状态**：当 TTK 报 PASS 但无真实精度数值时标记为 UNTESTED（非 PASS）
- **自动安装**：`_ensure_op_installed()` 在 TTK 运行前自动执行 `build.sh --pkg` + `.run` 安装
- **success 判定**：要求 `passed > 0`（至少一个真实通过），全 UNTESTED 视为失败

<!-- /§17 -->

---

<!-- @agents: ttk @topic: ttk_csv @platform: ascend950 -->
<!-- @keywords: TTK, CSV, ops-info.json, FIND_KERNEL_ERROR, scalar_dtypes, tensor_dtypes -->
## 23. TTK op_api 模式 CSV 生成常见错误

### 23.1 ops-info.json 被覆盖导致 FIND_KERNEL_ERROR

**严重级别**：精度测试全部失败（100% 复现）

**症状**：`ACLNN_ERR_INNER_FIND_KERNEL_ERROR` -- TTK 能发现 aclnn API 但找不到匹配的 kernel binary。前一个算子精度测试通过，但后续算子安装后前者的测试变为失败。

**原因**：每次执行 `.run` 安装包时，安装脚本会**覆盖整个 vendor 目录**（`opp/vendors/custom_nn/`），导致之前安装的算子的 `aic-{soc}-ops-info.json` 注册条目丢失。

**关键路径**：`{cann_path}/opp/vendors/custom_nn/op_impl/ai_core/tbe/config/{soc}/aic-{soc}-ops-info.json`

**修复**：`precision_test.py` 已内置 ops-info.json 备份与合并机制（`_backup_ops_info()` + `_merge_ops_info()`）。在每次 `.run` 安装前备份所有 SoC 的 ops-info 条目，安装后将旧条目合并回新文件（新条目优先）。

### 23.2 _def.cpp 声明正确但仍报 FIND_KERNEL_ERROR

**症状**：`ACLNN_ERR_INNER_FIND_KERNEL_ERROR` on GetWorkspaceSize()。检查 _def.cpp 发现 AddConfig、DataType 声明均正确，所有测试 dtype 都在声明范围内。

**排查清单**（按优先级）：

1. **ops-info.json 合并**：确认 precision_test.py 的 ops-info.json 备份合并机制正常工作（上述 23.1）。运行 `cat {cann_path}/opp/vendors/custom_nn/op_impl/ai_core/tbe/config/{soc}/aic-{soc}-ops-info.json | python3 -m json.tool | grep -i <op_name>` 验证算子条目存在
2. **binary.json tiling_key 映射**：检查 `op_host/config/{soc}/binary.json` 中 `tiling_key` 字段 -- 每个 dtype 配置必须有对应的 tiling_key 条目
3. **kernel binary 存在性**：确认编译产物中存在对应 dtype 的 `.o` 文件：`ls build_out/op_kernel/binary/ascendc/<op_name>/bin/<soc>/`
4. **schMode 配置**：binary.json 中 `schMode` 字段影响 kernel 调度策略
5. **多输出 dtype 组合**：当算子有多个输出且 dtype 不同时，AddConfig 中 DataType 列表的长度和顺序必须跨所有 Input/Output 一致

### 23.3 tensor_dtypes / attributes CSV 错误

**原因 A -- 多余的 scalar_dtypes 列**：aclnn API 没有 `aclScalar*` 参数，但 CSV 中添加了 `scalar_dtypes` 列。TTK 将 scalar 也计入参数总数，导致参数数量不匹配。

**原因 B -- mask/index 类 tensor 的 dtype 错误**：将 mask（应为 uint8）、index（应为 int32/int64）等特殊 tensor 的 dtype 错误地设为计算 dtype（如 float16）。

**原因 C -- attributes 字段逗号导致 CSV 列错位**：attributes 字段的 JSON/dict 值包含逗号但未被 CSV 双引号保护。

**修复**：
1. 读取 `_def.cpp` 中每个 Input/Output 的 DataType 声明，确认每个 tensor 的确切 dtype
2. 仅当 aclnn C 接口包含 `aclScalar*` 参数时才添加 `scalar_dtypes` 列
3. 使用 Python `csv.writer` 生成 CSV，自动处理引号转义

<!-- /§23 -->

---

<!-- @agents: impl,val,ttk @topic: pytorch_contiguous @platform: all -->
<!-- @keywords: IgnoreContiguous, non_contiguous, stride, .to(, block_stride, 非连续, PagedAttention, contiguous -->
## 28. PyTorch `.to(device)` 静默连续化陷阱

### 28.1 问题描述

**严重级别**：测试假通过（名义上测了非连续场景，实际测的是连续场景）

PyTorch 的 `.to(device)` 会对非连续 tensor 做 contiguous copy，返回的是**连续的**新 tensor。如果在 CPU 上构造非连续 view 再搬到 NPU，非连续特性会丢失。

```python
# ✗ 错误：非连续 view 在 CPU 构造，.to() 静默连续化
big_tensor = torch.zeros(total_blocks, block_size, cols)
cpu_view = big_tensor[::stride_factor, :, :]   # non-contiguous on CPU
npu_tensor = cpu_view.to("npu:0")              # .to() makes it contiguous!
assert npu_tensor.is_contiguous()               # True — 非连续特性已丢失
```

### 28.2 正确做法：先搬后切

```python
# ✓ 正确：先把完整连续 buffer 搬到 device，再在 device 上做 view
big_tensor = torch.zeros(total_blocks, block_size, cols)
big_npu = big_tensor.to("npu:0")               # contiguous copy of full buffer
npu_view = big_npu[::stride_factor, :, :]       # non-contiguous view on device
assert not npu_view.is_contiguous()             # True — 非连续特性保留
```

### 28.3 验证检查清单

测试非连续场景时，必须包含以下断言：

```python
# 1. 验证 tensor 确实非连续
assert not npu_view.is_contiguous(), "tensor should be non-contiguous"

# 2. 验证 stride 符合预期
expected_stride_0 = stride_factor * block_size * cols
assert npu_view.stride(0) == expected_stride_0

# 3. 验证 gap 区域未被写入（如适用）
# 算子执行后，检查非连续间隔中的 block 仍为全零
```

### 28.4 适用场景

此陷阱影响所有需要测试非连续内存布局的算子，典型场景：
- **PagedAttention KV Cache**：block_num 维度非连续（block_stride > auto_stride）
- **IgnoreContiguous 算子**：`_def.cpp` 中设置了 `.IgnoreContiguous()` 的 in-place 算子
- **Scatter/Gather 类算子**：输入可能是非连续 view

<!-- /§28 -->
