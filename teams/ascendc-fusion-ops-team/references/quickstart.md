# 快速开始

在 Ascend 平台上使用 regbase / dag / membase 范式开发自定义融合算子。

---

## 前置条件

| 依赖 | 最低版本 | 说明 |
|------|---------|------|
| CANN | 9.0+ | Ascend C 编译工具链 |
| ops-* 仓库 | — | ops-math / ops-nn / ops-cv / ops-transformer（至少一个） |
| Python | 3.8+ | 门禁脚本和工具依赖 |

---

## 启动

进入团队目录，启动 Claude Code 或 opencode：

```bash
cd teams/ascendc-ascendc-fusion-ops-team
claude   # 或 opencode
```

Agent 会自动完成环境检测、依赖安装和配置文件生成，无需手动操作。

---

## 标准开发输入模板

启动后，按以下模板描述你的算子需求：

```
● 算子名称：<算子名，如 mish>
  数学公式：<数学表达式，如 y = x * tanh(ln(1 + exp(x)))>
  目标平台：ascend950 | ascend910b
  kernel_mode：regbase | dag | membase
  输入定义：<名称, 必选/可选, dtype 范围>
  输出定义：<名称, 必选/可选, dtype 约束>
  属性：<属性列表，无则写"无">
  数据规模：<full-load / non-full-load / 两者都支持>
  其他约束：
    - <精度相关约束>
    - <数值稳定性要求>
    - <tiling 策略要求>
```

### 示例：ascend950 + regbase — 融合算子（归一化 + 量化）

> 融合算子需要额外提供：归一化范围/公式、量化格式与参数、辅助输入输出（如 scale）的完整定义。
> 信息越完整，越能跳过需求确认环节，直接进入架构设计阶段。

```
● 算子名称：rmsnorm_dynamic_mx_quant
  数学公式：y_norm = x / sqrt(mean(x²) + epsilon) * gamma; y = mxfp8_e4m3_quantize(y_norm, block_size=32)
  目标平台：ascend950
  kernel_mode：regbase
  输入定义：
    - x, 必选, bf16, shape [M, K]（K 为 hidden_size）
    - gamma, 必选, bf16, shape [K]（RmsNorm 可学习缩放参数）
  输出定义：
    - y, 必选, uint8（mxfp8 E4M3 编码）, shape 同 x
    - scale, 必选, fp32, shape [M, ceil(K/32)]（per-block 动态 scale，供反量化使用）
  属性：epsilon, float, 默认值 1e-6
  数据规模：full-load（单行数据可完全载入 UB，不需要行内切分）
  其他约束：
    - 归一化范围：沿最后一维（hidden_size）逐行归一化，每行独立计算 RMS
    - 量化格式：mxfp8 E4M3，block_size=32，scale 由算子内部按 block 计算 amax 动态推导
    - scale 必须作为第二输出返回（供后续反量化使用）
    - 无 beta、无 smooth_scale（标准 RmsNorm）
```

---

## 工作流程

Team 会自动执行 5 阶段流程：
1. **需求分析** → 生成 spec.json
2. **架构设计** → 生成 design.md + 实施计划
3. **逐 Task 实现** → 编译验证
4. **静态检查 + 精度测试**
5. **汇总报告**

---

## 常见问题

**Q: 编译时找不到 build.sh？**
确认 ops-* 仓库存在于工作目录上级，且仓库中包含 build.sh。

**Q: 精度测试一直失败？**
检查 precision_report.json 中的 `failure_type`：
- `env_error`：环境问题，检查 CANN 和 SoC 配置
- `compile_error`：编译问题，检查 build.sh 输出
- `precision_mismatch`：算法问题，Team 会自动进入精度调试循环（最多 10 轮）

**Q: 如何选择 kernel_mode？**
- `regbase`：适用于 element-wise 类算子，编程模型简单，支持 950 和 910b
- `dag`：适用于复杂融合算子（如带 reduction 的多输出算子），仅支持 950
- `membase`：适用于需要精细内存管理的算子，仅支持 950

**Q: 910b 和 950 有什么区别？**
- 910b 使用 AIC/AIV 双核架构，需注意数据搬运路径差异
- 950 使用统一寄存器架构（regbase/dag/membase），UB 容量更大
