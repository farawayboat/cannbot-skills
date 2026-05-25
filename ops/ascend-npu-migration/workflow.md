# 昇腾 NPU 迁移工作流（workflow）

本文件与 [SKILL.md](SKILL.md) 索引及 [skill/](skill/part-01-scope-and-baseline.md) 分册顺序对齐，便于单独预览或分享给团队。

## 三条线（读图前先建立心智模型）

| 线 | 内容 | 落盘位置 |
|----|------|----------|
| **主线** | 信息 → 基线 → 可行性 → 门禁与环境（[`environment-setup-objectives.md`](scripts/environment-setup-objectives.md) 目标清单 + `environment.md` 落盘）→ 导出/编译 OM →（可选 INT8）→ 部署与精度/性能评测 → 通过则交付检查 | `mig_docs/` 中报告、对比、readme |
| **文档线** | 与主线并行：**自迁移开始**维护 `mig_docs/`（含 `environment.md`）；环境准备**只约定目标**（[`scripts/environment-setup-objectives.md`](scripts/environment-setup-objectives.md)）；异常写 `Log_docs/log-error.md` | `mig_docs/`、`Log_docs/`、[`scripts/README.md`](scripts/README.md) |
| **经验线** | `log-error` **单条闭环并验证通过后**，脱敏同步经验仓 | [skill/experience/](skill/experience/README.md)，规范见 [part-11](skill/part-11-experience-repository.md) |

- **详细步骤**：按序阅读 `skill/part-01` … `skill/part-11`；其中 **part-09 前置于 part-07/08** 用于性能/精度完成后的文档数据同步。**命令级示例**（设备/atc/编译等）见 `part-08`；**环境准备不写死命令**，见 [`scripts/environment-setup-objectives.md`](scripts/environment-setup-objectives.md)。
- **交付模板入口**：[mig_docs/README.md](mig_docs/README.md)（`mig-report.md`、`mig-readme.md`、`compare.md`、`summary.md` 等）；**环境目标清单入口**：[scripts/README.md](scripts/README.md)。

## 快速路径：仅检查当前 NPU 适配情况

当任务目标是“检查当前 NPU 适配情况”（状态核查/门禁判定）时，采用简化路径：

- 直接从 [part-03](skill/part-03-environment.md) 开始（4.0 门禁、沙箱内外检测、AUTO/MANUAL_STOP/UNKNOWN）。
- 输出当前适配结论、证据与待补齐项（`environment.md` + 简要结论）；环境准备**目标**见 [`scripts/environment-setup-objectives.md`](scripts/environment-setup-objectives.md)（无仓库内一键脚本）。
- **不进入 [part-07](skill/part-07-risk-rollback.md) 与 [part-08](skill/part-08-commands.md)**。

---

## 端到端顺序（与分册 part-01～part-11 一一对应）

| 分册 | 主题 | 关键产出 / 门禁 |
|------|------|-------------------|
| [part-01](skill/part-01-scope-and-baseline.md) | §1 信息收集；§2 成功标准与基线 | 与后续 `compare.md` §2.1 口径一致 |
| [part-02](skill/part-02-feasibility.md) | §3 可编译性预判；**§3.4** 训练短测可行性收口 | IO/算子/动态 shape 风险与最小验证计划；训练短测 **loss 30%～50%** 达标即停、勿重复 |
| [part-03](skill/part-03-environment.md) | §4 **4.0 门禁** → 4.1～4.2 环境 | `Log_docs/` + `mig_docs/`、[`environment-setup-objectives.md`](scripts/environment-setup-objectives.md)、`environment.md`、沙箱内/外、4.0.3 AUTO / MANUAL_STOP |
| [part-04](skill/part-04-compile-om.md) | §5 导出 / 编译 OM | OM、完整 `atc`、编译后最小验证 |
| [part-05](skill/part-05-int8.md) | §6 INT8（**条件**：非 INT8 可跳过） | 校准集与量化配置可复现 |
| [part-06](skill/part-06-performance-accuracy.md) | §7.0～§7 部署与性能；§8 Golden / 全量精度 | **顺序**：先 NPU 短测/性能落数，再 `mig-readme` §2.6 提供 GPU/CPU 接口（用户自测）；**baseline** 权威仍按 `compare.md` §2.1/§4 |
| [part-09](skill/part-09-checklist-deliverables-output.md) | Checklist、`mig_docs`/`Log_docs`、**归档与清理** | **在性能评估与精度对比完成后**先做一次已完成文档数据同步更新；随后再归档 `summary.md` + `mig-report.md` **§9.0**（**baseline CPU/GPU**、**选用原因**、环境、数据集） |
| [part-07](skill/part-07-risk-rollback.md) | §9 风险与回滚 | 作为后置风险复核与未闭环问题处理；未通过时按图虚线回流 |
| [part-08](skill/part-08-commands.md) | 命令模板 | 后置命令沉淀与复用模板（按需引用） |
| [part-10](skill/part-10-examples-troubleshooting.md) | 示例与排查 | 与 part-07、回流节点配合 |
| [part-11](skill/part-11-experience-repository.md) | 经验仓 | **log-error 闭环并验证通过后**同步 `skill/experience/` |

> **归档时机**：`mig_docs` 在迁移中**持续更新**；**训练/推理测试完成后**执行归档总结（`summary.md` 与 `mig-report.md` §9.0 对齐），再做结构清理（见 [part-09](skill/part-09-checklist-deliverables-output.md)）。

---

## 工作流图（Mermaid）

```mermaid
flowchart TD
  subgraph L1["阶段 1～3 · part-01 / part-02"]
    A[1 收集关键信息] --> B[2 成功标准与基线]
    B --> C[3 可编译性预判]
  end

  subgraph L2["阶段 4 · part-03"]
    C --> D0[4.0 门禁<br/>Log_docs + mig_docs + environment.md<br/>README + requirements]
    D0 --> ADP{4.0.3 适配判定<br/>AUTO / MANUAL_STOP?}
    ADP -->|MANUAL_STOP| STOP[输出手动需求清单<br/>停止 atc/编译自动化]
    STOP --> ERR[log-error 按时间线记录]
    ADP -->|AUTO| D[4.1～4.2 环境落实<br/>对齐 objectives.md<br/>venv / CANN / 设备与 atc 自检]
    D --> SBX{沙箱内设备与 atc<br/>可见性是否稳定?}
    SBX -->|否或检测不到| HST[沙箱外复检<br/>同等观测项<br/>再写入 environment.md]
    SBX -->|是| DET{本机可直接测试?}
    HST --> DET
    DET -->|否| S[environment-setup-objectives.md<br/>输出落地方案与待补齐项<br/>无仓库内一键脚本]
    DET -->|是| DS[环境快照表<br/>soc_version 依据]
    S --> DS
  end

  P8[part-08 命令模板（后置）<br/>沉淀与复用]

  subgraph L3["阶段 5 · part-04"]
    DS --> E{模型格式?}
    E -->|MindSpore| F[导出 MindIR]
    E -->|ONNX| G[保留 ONNX 路径]
    E -->|其他| T[转 ONNX 或 MindIR<br/>说明风险与版本]
    F --> PRE[编译前检查<br/>IO / shape / opset]
    G --> PRE
    T --> PRE
    PRE --> H[atc 生成 OM<br/>FP16 或 INT8 策略 + soc_version]
    H --> HV[编译后最小验证<br/>加载 OM + 少量前向]
  end

  subgraph L4["阶段 6 · part-05 条件"]
    HV --> I{目标 INT8?}
    I -->|否| J[7 部署与性能评测<br/>先 NPU 短测/性能落数<br/>mig-readme §2.6 提供 GPU/CPU 接口（用户自测）<br/>compare §2.0～2.1/§4]
    I -->|是| K[6 校准集与预处理对齐]
    K --> L[INT8 校准与量化配置]
    L --> J
  end

  subgraph L5["阶段 7～8 · part-06"]
    J --> GD[Golden 可选<br/>基线 vs NPU 数值一致性]
    GD --> M[8 全量精度与性能结论<br/>对照 compare 口径]
  end

  M --> SYNC[part-09 数据同步更新<br/>性能/精度结果回填已完成文档]
  SYNC --> N{是否通过?}
  N -->|是| O[交付物检查<br/>OM / 配置 / atc 命令 / 复现路径]
  O --> MD[mig_docs 四件套 + environment.md<br/>与当前状态一致]
  MD --> ARC[测试完成后归档<br/>summary + mig-report §9.0<br/>显式快照 baseline CPU或GPU<br/>选用原因·环境·数据集]
  ARC --> CLN[收口清理<br/>冗余文档与缓存]
  CLN --> P8

  N -->|否| P[9 风险定位与回滚迭代<br/>part-07 + part-10]
  P --> ERR2[log-error 闭环记录<br/>验证通过后同步经验仓 part-11]
  ERR2 --> D

  ERR --> D0
  P -. 编译或加载失败 .-> D
  P -. 精度问题尤其 INT8 .-> K
  P -. 性能不达标 .-> J

  style P8 fill:#f5f5f5,stroke:#ccc
```

---

## 节点与 SKILL 分册对照

| 图中节点 / 子图 | 分册与说明 |
|-----------------|------------|
| L1：`A` `B` `C` | [part-01](skill/part-01-scope-and-baseline.md) §1～§2；[part-02](skill/part-02-feasibility.md) §3（含 §3.4 训练短测可行性收口） |
| L2：`D0` `ADP` `STOP` | [part-03](skill/part-03-environment.md) §4.0 |
| L2：`D` `SBX` `HST` `DET` `S` `DS` | [part-03](skill/part-03-environment.md) §4.1～4.2；**`S`** 对 [`scripts/environment-setup-objectives.md`](scripts/environment-setup-objectives.md)（仅目标、无可执行脚本） |
| `P8` | [part-08](skill/part-08-commands.md)（后置命令模板沉淀与复用） |
| L3：`E`～`HV` | [part-04](skill/part-04-compile-om.md) §5 |
| L4：`I` `K` `L` | [part-05](skill/part-05-int8.md) §6 |
| `J` | [part-06](skill/part-06-performance-accuracy.md) §7 |
| L5：`GD` `M` | [part-06](skill/part-06-performance-accuracy.md) §8 |
| `P` | [part-07](skill/part-07-risk-rollback.md) §9；排查细节 [part-10](skill/part-10-examples-troubleshooting.md) |
| `MD` `ARC` `CLN` | [part-09](skill/part-09-checklist-deliverables-output.md)（`mig_docs` 持续维护、归档 §9.0、清理收口） |
| `ERR` `ERR2` | [Log_docs](Log_docs/README.md)（`log-error.md`）；闭环后 [part-11](skill/part-11-experience-repository.md) / [experience](skill/experience/README.md) |

---

## 版本与口径说明

- **环境准备**：以 [`scripts/environment-setup-objectives.md`](scripts/environment-setup-objectives.md) 为操作目标约定；快照落盘 **`mig_docs/environment.md`**；本仓库**不提供**可执行的 `setup_ascend_env` 类一键脚本。
- **FP16 / INT8**：以目标为准；可先 FP16 打通再在节点 `I` 进入 INT8。
- **`atc` 参数**：随 CANN 版本变化，以安装文档与 `atc --version` 为准；模板见 [part-08](skill/part-08-commands.md)。
- **性能 baseline**：原生首选 CPU 或 GPU；无可用 GPU 时回退 CPU，须在 `compare.md` 与归档 **§9.0 显式快照**中一致写明**实际采用介质**与**选用原因**（与原生一致或环境限制）。
- **经验仓**：仅针对已闭环且验证通过的 `log-error` 条目脱敏同步，见 [part-11](skill/part-11-experience-repository.md)。
