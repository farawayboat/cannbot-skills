# 用例命名规则参考

## 命名模板

### 通用模板

```
aclnn{接口名}_{算子缩写}_{B}_{N1}_{N2}_{S1}_{S2}_case{编号}
```

### FIA 算子命名

```
aclnnFusedInferAttentionScoreV5_FIA_{B}_{N1}_{N2}_{S1}_{S2}_case{编号}
```

### 特殊场景命名

| 场景 | 命名模板 | 示例 |
|------|---------|------|
| 通用 | `aclnn..._FIA_{B}_{N1}_{N2}_{S1}_{S2}_case{N}` | `aclnnFusedInferAttentionScoreV5_FIA_8_32_4_1_1024_case1` |
| TND | `aclnn..._FIA_TND_{N1}_{N2}_case{N}` | `aclnnFusedInferAttentionScoreV5_FIA_TND_16_1_case1` |
| PA | `aclnn..._FIA_PA_{B}_{N1}_{N2}_{S1}_{S2}_case{N}` | `aclnnFusedInferAttentionScoreV5_FIA_PA_16_180_12_253_1600_case1` |

### 编号规则

- 编号从 1 开始递增
- 增量追加时编号接续已有用例的最大编号
- 同一场景类别的编号连续

## 其他算子命名参考

命名规则需根据具体算子接口名调整。基本原则：

1. 以 `aclnn{接口名}` 开头
2. 添加算子缩写标识（如 `_FIA`、`_FA`）
3. 添加关键 shape 参数（B/N/S/D 等维度值）
4. 以 `_case{编号}` 结尾

当不确定命名规则时，优先参考已有用例文件中的命名风格。