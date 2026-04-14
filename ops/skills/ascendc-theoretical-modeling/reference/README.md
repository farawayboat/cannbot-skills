# ascendc-theoretical-modeling / reference

本目录按 **`op_id`** 分子目录，每个子目录内 **`modeling_reference.md`** 为理论建模**五要素**权威入口。

## 已支持

| `op_id` | 说明 |
|---------|------|
| `matmul_mxfp4` | [matmul_mxfp4/modeling_reference.md](matmul_mxfp4/modeling_reference.md) |

## 本地资产

可复现 Host 工程（`CMakeLists.txt`、`main.cpp`、`include/`）与详细推导长文（`matmul_fp4_tiling_flow.md`）已内置于各 `op_id` 子目录下。

## 扩展新算子

1. 创建 `reference/<op_id>/` 目录
2. 编写 `modeling_reference.md`，包含五要素
3. 放入可复现的生成器代码（如有）
4. 更新本 README 和 SKILL.md 的支持列表
