# UT 生成总结模板

## 基本信息

| 项目 | 内容 |
|------|------|
| 算子名称 | `<op>` |
| 算子仓 | `<repo>` (ops-math/ops-nn/ops-transformer/ops-cv) |
| 算子类别 | `<category>` |
| SoC版本 | `<soc>` |
| 支持的dtype | FLOAT16, FLOAT, ... |
| 支持的format | ND, NCHW, ... |

---

## 层支持情况

| 层级 | 支持 | 说明 |
|------|------|------|
| op_api | ✓ / ✗ | |
| op_host | ✓ / ✗ | AICPU算子可能没有 |
| op_kernel | ✓ AscendC / ✓ AICPU / ✗ | |

---

## UT 文件路径

```
<repo>/<category>/<op>/tests/ut/
├── op_api/
│   ├── CMakeLists.txt
│   └── test_aclnn_<op>.cpp
├── op_host/
│   ├── CMakeLists.txt
│   ├── test_<op>_tiling.cpp
│   └── test_<op>_infershape.cpp
└── op_kernel/
    ├── CMakeLists.txt
    └── test_<op>.cpp
```

---

## 用例统计

### op_api 层

| 类型 | 数量 | 说明 |
|------|------|------|
| 异常用例 | N | nullptr、无效dtype、shape不匹配 |
| 正常用例 | N | 每个支持的dtype |
| 边界用例 | N | 空tensor、0维、8维 |

### op_host 层

| 类型 | 数量 | 说明 |
|------|------|------|
| Tiling失败场景 | N | 不支持的dtype、空tensor |
| Tiling成功场景 | N | 各dtype正常输入 |
| InferShape场景 | N | Shape推导验证 |

### op_kernel 层

| 类型 | 数量 | 说明 |
|------|------|------|
| 正常用例 | N | 各dtype计算验证 |

---

## 覆盖率统计（单算子）

**第一步：判断覆盖率类型**
```bash
cd <repo>/build/tests/ut/cov_report/cpp_utest
lcov --list ops.info_filtered | head -50
```

覆盖率类型：`全局覆盖率` / `单算子覆盖率`

**第二步：如为全局覆盖率，提取单算子覆盖率**
```bash
lcov --extract ops.info_filtered \
    "*/<category>/<op>/op_api/*" \
    "*/<category>/<op>/op_host/*" \
    "*/<category>/<op>/op_kernel/*" \
    -o /tmp/<op>_cov.info

lcov --summary /tmp/<op>_cov.info
```

| 覆盖率类型 | 值 | 目标 | 状态 |
|------------|-----|------|------|
| 行覆盖率 | xx% | ≥80% | ✓/✗ |
| 函数覆盖率 | xx% | ≥80% | ✓/✗ |
| 分支覆盖率 | xx% | ≥80% | ✓/✗ |

---

## 遇到的问题及解决方案

### 问题1：`<错误信息>`

**原因**：`<问题原因>`

**解决方案**：`<修复方法>`

### 问题2：`<错误信息>`

**原因**：`<问题原因>`

**解决方案**：`<修复方法>`

---

## 编译命令记录

```bash
# 编译UT
bash build.sh -u --soc=<soc> --ops=<op>

# 按层测试
bash build.sh --ophost_test --soc=<soc> --ops=<op>
bash build.sh --opapi_test --soc=<soc> --ops=<op>
bash build.sh --opkernel_test --soc=<soc> --ops=<op>

# 启用覆盖率
bash build.sh -u --soc=<soc> --ops=<op> --cov
```

---

## 最终状态

- [ ] 编译通过
- [ ] 所有测试用例通过
- [ ] 已判断覆盖率类型（全局 vs 单算子）
- [ ] 如为全局覆盖率，已提取单算子覆盖率
- [ ] 单算子覆盖率 ≥ 80%
- [ ] TDD流程遵循（先RED后GREEN）
- [ ] 最终报告生成完成

---

## 备注

`<其他需要记录的信息>`
