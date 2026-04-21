# `ascendc-fragment-direct-invoke` — 设计规格

**日期**: 2026-04-21  
**状态**: Draft（待评审）  
**目标**: 设计一个独立共享 skill / scaffold，用于把某个算子的单个 `fragment`（或按天然边界抽出的 synthetic fragment）快速生成为可直调、可远程 build/run/verify、可接入 `decomposition-first precision hunt` 的标准单元，而不是继续复制 `hc_pre-direct-invoke` 这类高度定制目录。

---

## 1. TL;DR

当前 `ascendc-precision-hunter` 已经具备：

- `decomposition-first precision hunt`
- `unit graph`
- `target case propagation`
- `decomposition_coverage`
- `assembly readiness gate`

但它还缺一个关键执行基座：

**当 master 判断应该先按 fragment / unit 直调时，如何快速生成一套“可 build、可 run、可 verify、可远程执行”的标准 scaffold。**

现有参考样本是：

- `/mnt/workspace/code/opensource_skill/.worktrees/hc-pre-direct-invoke/output/hc_pre/fragments/...`

这个目录证明了 fragment 直调是高价值路径，但它本身不适合作为共享模板，因为它：

- 混有大量 `hc_pre` 私有 tensor 名和 contract
- shape / case 逻辑分散在各自 `gen_data.py`
- 同时混杂 `.asc` 单文件和 `main.cpp + kernel.cpp` 两套脚手架
- 目录里包含 `.bak`、`.hunt`、`remote_run_report.json` 等诊断噪声

所以需要一个新的独立 skill：

**`ascendc-fragment-direct-invoke`**

它的职责不是定位精度问题，而是：

1. 输入某个算子的一个段（优先叫 `fragment`）
2. 生成标准 direct-invoke unit scaffold
3. 生成统一 case / contract / manifest
4. 让生成物能直接接到 `ascendc-remote-exec` 的 `remote_ops.py`
5. 让生成物天然适配 `ascendc-precision-hunter` 的 `decomposition-first` 流程

一句话：

**`precision-hunter` 决定“什么时候该拆 fragment 跑”；`ascendc-fragment-direct-invoke` 负责“拆出来以后如何立刻变成可执行、可验证、可汇总的直调单元”。**

---

## 2. 设计结论

### 2.1 不是把它塞进 `precision-hunter`

本设计明确不把执行模板继续塞进 `ascendc-precision-hunter`。

原因：

- `precision-hunter` 是诊断协议
- direct-invoke scaffold 是执行模板
- 两者边界不同

因此：

- `precision-hunter` 只负责在合适的时候路由到 `fragment direct invoke bootstrap`
- `ascendc-fragment-direct-invoke` 负责生成可跑的 fragment scaffold
- `ascendc-remote-exec` 负责远程 `prepare/run/collect/cycle`

### 2.2 不是“文档模板”，而是“可运行 scaffold”

第一版目标不是写参考文档，而是：

**生成后就能直接接远程 build/run/verify。**

所以它至少必须提供：

- scaffold 目录结构
- 统一 build / run / verify 骨架
- case / contract 元数据
- 与 `remote_ops.py` 的对接约定

### 2.3 输入对象就是 `fragment`

这一版的输入模型直接围绕 `fragment` 展开。

这里的 `fragment` 有两种来源：

1. **existing-fragment**
   - 工程里已经有一个明确的 fragment 目录或源码边界

2. **synthetic-fragment**
   - 工程里没有显式 fragment
   - 但可以按天然边界抽出一个直调段，例如：
     - `copy-in`
     - `compute`
     - `copy-out`
     - 或 `compute` 内部某个 helper / 子阶段

本设计统一把这两类都叫 fragment，只是通过 `fragment_kind` 区分来源。

---

## 3. 目标与非目标

### 3.1 第一版目标

第一版必须做到：

1. 给定一个 fragment 描述，生成标准 unit scaffold
2. scaffold 自带 `gen_data.py` / `verify_result.py`
3. scaffold 自带 `smoke case` 和 `target case`
4. scaffold 产出统一 manifest / case registry
5. scaffold 能直接被 `ascendc-remote-exec` 跑
6. scaffold 的结果能够被 `precision-hunter` 计入 `decomposition_coverage`

### 3.2 第一版非目标

第一版不做：

- 自动从任意大算子源码里智能切 fragment
- 自动把 fragment 回填 assembly
- 复杂 DSL / YAML 编排器
- 自动推导所有数学 golden
- 一次性支持所有现有算子风格

第一版只要求：

**让一个 fragment 生成后，立刻拥有“本地可跑 + 远程可跑 + 结果可验”的最小闭环。**

---

## 4. 与现有 skill 的关系

### 4.1 与 `ascendc-precision-hunter`

`precision-hunter` 继续负责：

- symptom classification
- `decomposition-first` 进入条件
- `unit graph`
- `target case propagation`
- `decomposition_coverage`
- `assembly readiness`

当 master 判断“当前需要先把某个 fragment 直调起来”时，应该路由到：

**`ascendc-fragment-direct-invoke`**

也就是说，这个新 skill 是 `precision-hunter` 的配套执行能力，不是替代品。

### 4.2 与 `ascendc-remote-exec`

`ascendc-fragment-direct-invoke` 不重复造远程执行轮子。

它生成的 scaffold 必须默认兼容：

- `skills/ascendc-remote-exec/scripts/remote_ops.py`

第一版以这条标准路径为准，不再复制旧的 fragment 专用 runner。

### 4.3 与 `hc_pre-direct-invoke`

`hc_pre-direct-invoke` 是原型来源，不是模板本体。

本设计从中抽取：

- 目录组织方式
- build / run / verify 的基本骨架
- pipeline 串接思想

但不直接复制：

- `hc_pre` 私有文件名
- 私有 case 命名
- 私有 `contract.txt`
- 历史调试残留文件

---

## 5. Skill 形态

建议新增一个独立 skill：

```text
skills/
  ascendc-fragment-direct-invoke/
    SKILL.md
    references/
    assets/
      templates/
    scripts/
```

### 5.1 `SKILL.md`

负责说明：

- 什么时候该用这套 scaffold
- 输入的 fragment 定义方式
- 生成物与 `precision-hunter` / `remote-exec` 的关系
- 使用约束

### 5.2 `assets/templates/`

存放可渲染的 scaffold 模板。

至少包括：

- `CMakeLists.txt.j2`
- `build.sh.j2`
- `main.cpp.j2`
- `kernel.cpp.j2`
- `kernel.asc.j2`
- `data_utils.h.j2`
- `gen_data.py.j2`
- `verify_result.py.j2`
- `validation_report.md.j2`
- `unit_manifest.json.j2`
- `case_registry.json.j2`

### 5.3 `scripts/`

至少需要一个生成器：

- `generate_fragment_scaffold.py`

第一版只负责“生成”，不负责自动 assembly。

---

## 6. 输入模型

### 6.1 最小输入字段

第一版建议输入模型至少包含：

- `op_name`
- `fragment_name`
- `fragment_kind`
  - `existing-fragment`
  - `synthetic-fragment`
- `kernel_style`
  - `asc-single-file`
  - `split-main-kernel`
- `inputs`
- `outputs`
- `target_case`
- `smoke_case`

### 6.2 为什么一定要有 `kernel_style`

因为当前真实工程里已经至少存在两类直调风格：

1. `.asc` 单文件风格
2. `main.cpp + kernel.cpp` 分离风格

模板必须显式承认这件事，不能假设只有一种。

第一版允许：

- 两种都支持
- 但每次生成只选择一种

### 6.3 `fragment_kind`

这个字段不是装饰。

它直接影响：

- scaffold 来源说明
- validation report 的措辞
- `decomposition_coverage` 里的 unit provenance

例如：

- `existing-fragment`
  - 表示该 unit 已经存在天然源码边界

- `synthetic-fragment`
  - 表示该 unit 是为 direct-invoke 临时抽出的边界

---

## 7. 生成物目录结构

第一版生成的 fragment scaffold 推荐固定为：

```text
<fragment>/
  CMakeLists.txt
  build.sh
  data_utils.h
  main.cpp
  <fragment>_kernel.cpp | <fragment>.asc
  scripts/
    gen_data.py
    verify_result.py
  cases/
    smoke.json
    target.json
  input/
  output/
  unit_manifest.json
  case_registry.json
  validation_report.md
```

### 7.1 为什么保留 `cases/`

因为当前 `hc_pre-direct-invoke` 最大的问题之一，就是 case 逻辑被埋进每个 `gen_data.py`。

第一版要把 case 抽到显式文件里，让：

- shape 参数
- dtype / layout
- seed
- 容差

都能被看见、复用、比较。

### 7.2 `unit_manifest.json`

用于描述 fragment 本身，而不是 case。

至少包含：

- `op_name`
- `fragment_name`
- `fragment_kind`
- `kernel_style`
- `inputs`
- `outputs`
- `source_units`
- `remote_exec_profile`

### 7.3 `case_registry.json`

用于描述这个 fragment 支持哪些 case。

至少包含：

- `default_smoke_case`
- `default_target_case`
- `cases`
- 每个 case 的 shape / seed / tolerance / tags

---

## 8. Case / Contract 设计

### 8.1 必须同时有 `smoke` 和 `target`

第一版模板强制要求：

- 至少一个 `smoke case`
- 至少一个 `target case`

原因：

- 只跑 smoke 无法支撑 `precision-hunter` 的 target-case propagation
- 只跑 target 会让 scaffold 初始搭建过重

### 8.2 Case 文件职责

`cases/smoke.json` 和 `cases/target.json` 至少应描述：

- `case_id`
- 关键 shape 参数
- `seed`
- `dtype`
- `layout`
- `tolerances`
- 是否需要 source-faithful contract

### 8.3 `gen_data.py` 的职责

`gen_data.py` 不再自己定义 case 集，而是：

- 接受 `--case <case_id>`
- 从 `case_registry.json` / `cases/*.json` 读取参数
- 生成：
  - `input/*.bin`
  - `output/golden_*.bin`
  - 可选 `output/case_meta.json`

### 8.4 Contract 不是 `hc_pre` 私有 sidecar

第一版不要求统一输出 `contract.txt`，因为那是 `hc_pre` 的私有形态。

更通用的要求应该是：

- fragment 可以额外生成 `contract.json` 或 `case_meta.json`
- 但模板只要求一种标准元数据格式，不写死成文本 sidecar

---

## 9. 验证约定

### 9.1 `verify_result.py`

第一版统一要求：

- 从 `output/*.bin` 读实际输出
- 从 `output/golden_*.bin` 读 golden
- 比较 shape
- 比较容差
- 打印失败位置摘要

### 9.2 `validation_report.md`

模板生成的 `validation_report.md` 不是最终报告，而是 fragment 直调的收口记录。

至少应包含：

- fragment 身份
- kernel style
- smoke 结果
- target 结果
- 已知限制
- 下游依赖 / assembly readiness 注释

### 9.3 与 `precision-hunter` 的关系

这份报告应能直接成为：

- `decomposition_coverage` 的证据源之一
- 或至少能被 closeout 引用

---

## 10. 与 `ascendc-remote-exec` 的对接

### 10.1 不是内嵌 runner

新 skill 不重复实现远程执行器。

生成物只要满足 `remote-exec` 的 profile 约定即可。

### 10.2 第一版对接方式

第一版可接受两种方式：

1. 生成一个对应 profile 所需的最小 manifest
2. 或生成一个可被通用 fragment profile 解释的标准目录

推荐第二种：

**让 `remote_ops.py` 新增或复用一个通用 fragment profile，而不是每个算子再写一份专用 runner。**

### 10.3 目标使用方式

生成后，用户应能直接跑类似：

```bash
python3 skills/ascendc-remote-exec/scripts/remote_ops.py \
  --profile fragment_direct_invoke \
  cycle fragment <fragment_name> \
  --case target
```

这里的 `fragment_direct_invoke` 可以是新 profile，也可以是现有 profile 的泛化版本。

---

## 11. 与 `decomposition-first` 的对接

新 skill 不是孤立工具，它必须接入现有 `precision-hunter` 语义。

### 11.1 `first failing unit`

生成出来的 fragment scaffold，本质上就是 `unit graph` 上的一个 node。

### 11.2 `target case propagation`

模板必须天然支持 target case，而不是只会生成 smoke。

### 11.3 `decomposition_coverage`

模板生成的直调结果，必须方便落到：

- `unit_id`
- `unit_kind`
- `case_id`
- `contract_level`
- `status`

这些字段上。

### 11.4 `assembly readiness`

模板不负责 assembly，但应允许报告：

- 当前 fragment 是否已在 target case 下通过
- 这个结果是否足够支持进入 assembly

---

## 12. 从 `hc_pre-direct-invoke` 抽什么，不抽什么

### 12.1 抽象保留

保留这些共性：

- 每个 unit 都有 build / run / verify 骨架
- pipeline 可由多个 fragment 串接
- `gen_data.py` / `verify_result.py` 是 unit-local 的
- `main.cpp + kernel.cpp` 和 `.asc` 都是真实存在的风格

### 12.2 不直接继承

不直接继承这些内容：

- `hc_pre` 私有 tensor 名
- 私有 `contract.txt`
- `.bak`
- `.hunt`
- `remote_run_report.json`
- `flatten_host_objs.py` 这类当前只有某些 fragment 才需要的实现细节

### 12.3 原型价值

`hc_pre-direct-invoke` 的价值是：

- 证明 direct-invoke 是高价值路径
- 暴露了模板应该抽出来的层次

它的价值不是“直接复制”。

---

## 13. 第一版推荐实现路径

建议按三步走：

### Phase 1: 只做单 fragment scaffold

- 能生成 fragment 目录
- 能跑 `smoke` / `target`
- 能本地 build/run/verify
- 能远程接 `remote-exec`

### Phase 2: 补 pipeline manifest

- 支持多个 fragment 串接
- 但不自动 assembly

### Phase 3: 再考虑更强的 unit graph tooling

- 例如自动生成 `decomposition_coverage` seed
- 或给 `precision-hunter` 提供更强的 bootstrap 支持

第一版不要跳到 Phase 3。

---

## 14. 推荐目录与命名

建议直接新增：

```text
skills/ascendc-fragment-direct-invoke/
```

而不是挂到 `precision-hunter` 下面。

命名理由：

- 输入对象就是 `fragment`
- 输出目标是 `direct invoke`
- 语义清楚
- 以后即使支持 synthetic fragment，这个名字也仍然成立

---

## 15. 成功标准

第一版的成功标准不是“模板看起来合理”，而是：

1. 能用一个真实 fragment 生成 scaffold
2. scaffold 能跑本地 `build/run/verify`
3. scaffold 能跑远程 `remote_ops.py`
4. scaffold 有 `smoke + target`
5. scaffold 结果能被 `precision-hunter` 用于 `decomposition-first` 证据链

如果这五条都满足，就说明：

**`ascendc-fragment-direct-invoke` 已经从概念模板，变成了真正可复用的执行基座。**

