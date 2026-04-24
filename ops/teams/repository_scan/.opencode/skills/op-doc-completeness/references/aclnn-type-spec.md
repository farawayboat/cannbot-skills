# ACLNNTYPE 参数与 aclnn 文档判断规则

## ACLNNTYPE 参数说明

| 值 | 含义 | 是否自动生成aclnn |
|---|-----|------------------|
| `aclnn` | 编译时自动生成 aclnn 接口 | ✅ 是 |
| `aclnn_inner` | 编译时自动生成 aclnnInner 接口 | ✅ 是 |
| `aclnn_exclude` | 不自动生成 | ❌ 否 |

## op_api 目录文件类型

| 文件类型 | 含义 | 是否需要aclnn文档 |
|---------|-----|-----------------|
| `aclnn_xxx.cpp` + `aclnn_xxx.h` | aclnn 接口实现 | ✅ 需要 |
| `xxx.cpp` + `xxx.h`（无 aclnn_ 前缀） | L0 接口实现 | ❌ 不需要 |

## op_api 文件位置

| 位置 | 说明 |
|-----|-----|
| `{算子}/op_api/aclnn_xxx.cpp` | 标准写法 |
| `{算子}/op_host/op_api/aclnn_xxx.cpp` | 老写法（历史遗留） |

两者都需要检查。

## 综合判断规则

| ACLNNTYPE | op_api/aclnn_xxx | 是否需要aclnn文档 | aclnn来源 |
|-----------|-----------------|------------------|----------|
| `aclnn` | - | ✅ 需要 | 自动生成 |
| `aclnn_inner` | - | ✅ 需要 | 自动生成 |
| `aclnn_exclude` | 有 | ✅ 需要 | 手动实现 |
| `aclnn_exclude` | 无 | ❌ 不需要 | 无aclnn |
| 未定义 | 有 | ✅ 需要 | 手动实现 |
| 未定义 | 无 | ❌ 不需要 | 无aclnn |

## ascendc_config.json 说明

`auto_sync` 字段**不决定** aclnn 是否生成，仅控制二进制包同步行为。

| auto_sync值 | 含义 |
|-------------|-----|
| `true` | 算子会打包到二进制包，支持同步 |
| `false` | 仅编译 kernel，不支持同步 |

## 示例

### 自动生成 aclnn 的算子

```
算子: rasterizer
ACLNNTYPE: aclnn
op_api: 无
docs: aclnnRasterizer.md ✓
结论: 完备
```

### 手动实现 aclnn 的算子

```
算子: resize_bilinear_v2
ACLNNTYPE: aclnn_exclude
op_api/aclnn_resize.cpp: 有 ✓
docs: aclnnResize.md ✓
结论: 完备
```

### 无 aclnn 的算子

```
算子: roi_align_rotated
ACLNNTYPE: aclnn_exclude
op_api/aclnn_xxx: 无
docs: aclnnRoiAlignRotated.md (占位文档)
结论: 不应存在文档
```

### 缺失文档的算子

```
算子: resize_d
ACLNNTYPE: aclnn
op_api: 无
docs: 无
结论: 缺失文档
```