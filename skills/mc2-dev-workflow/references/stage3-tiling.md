---
name: mc2-stage3-tiling
description: MC2 新算子 Stage3：实现 tiling 逻辑
license: MIT
compatibility: opencode
metadata:
  audience: developers
  workflow: mc2-operator-stage3
  stage: 3
---

# Stage 3: Tiling 逻辑实现

> **参考**:
> - 内部规范：`references/REFERENCE.md` 第 4 节（Tiling 固化规则、标准流程、注册写法）
> - 本地文档：`asc-devkit/docs/api/context/Tiling模板编程.md`（Tiling 模板编程）
> - 本地文档：`asc-devkit/docs/api/context/Tiling调测.md`（Tiling 调测）
> - 本地文档：`asc-devkit/docs/api/context/GET_TPL_TILING_KEY.md`、`asc-devkit/docs/api/context/GET_TILING_DATA.md`、`asc-devkit/docs/api/context/GET_TILING_DATA_WITH_STRUCT.md`（Tiling Key 与 TilingData 获取）
> - 项目文档：`docs/zh/develop/aicore_develop_guide.md`（Tiling 实现）

## 阶段目标
实现 `op_host/op_tiling` 层的 tiling 逻辑，严格遵循固化规则。

## 框架参考

- 优先参考 `references/skeleton/new_op/` 中的 `op_host/op_tiling/`、`op_kernel/` 相关骨架
- 再按照本文件要求补齐 tiling 结构体、函数和注册逻辑
- 默认保持 skeleton 的目录框架和 `CMakeLists.txt` 不变

## TilingKey 职责

- `TilingKey` 的设计、枚举和分支空间划分在本阶段完成
- `op_kernel/<op_name>_tiling_key.h` 作为本阶段产物输出
- Stage 4 只消费这里定义的 `TilingKey`，不再重新设计

## 阶段关注点

- 先完成切分策略，再补充 TilingData 字段
- 先确认 workspace、block dim、tiling key 的设计，再写代码
- 先区分通用算子与通信类算子，再决定字段布局
- 头文件路径必须与同级 `mc2/` 正式算子风格一致，避免误引用 `experimental/` 下同名头文件

## 简单算子反过度设计规则

- 对 vector / elementwise / 简单通信融合算子，`TilingData` 默认只保留最小必要调度字段
- 禁止默认展开每轮 offset 数组、每段区间数组等执行期可推导信息
- 禁止默认将 staging buffer / double buffer 控制字段放入 `TilingData`
- 只有用户明确要求，或 kernel 无法可靠自行推导时，才允许增加额外字段

## Host 预计算与 Kernel 动态计算分工

- 推荐在 Tiling 阶段预计算：
  - 每核处理量
  - 每 tile 处理量
  - 总元素数 / 总工作量
  - 轮次
  - 尾块大小
- 推荐保留到 Kernel 动态计算：
  - 当前轮 offset
  - 当前 tile offset
  - 当前轮工作范围
- 若 plan 阶段已经记录用户的 TilingData 设计偏好，必须优先遵守

## 字段命名与注释要求

- `TilingData` 字段名应直观表达其语义，例如 `per-rank`、`per-turn`、`per-core`、`total`、`tail`
- 每个字段默认补充简洁注释，说明含义与用途
- 对 MC2 Tiling 公共头文件，优先使用显式正式路径，如 `op_host/op_tiling/mc2_tiling_utils.h`，避免使用 `tiling/mc2_tiling_utils.h` 这类可能命中 `experimental/` 的写法

## 阶段开始确认

- 是否按 skeleton 的默认 Tiling 目录框架执行？
- 是否需要按通信/非通信算子分别处理 `TilingData`？
- 是否有额外的切分策略或 TilingKey 分支约束？
- 若 plan 阶段已给出 TilingData 设计偏好，是否直接按该偏好执行？

## 建议调用能力

- `ascendc-tiling-design`：多核切分、UB 切分、Buffer 规划、分支设计
- `ascendc-docs-search`：查找 Tiling 示例、算子实现参考和注册方式
- `ascendc-api-best-practices`：核对数据搬运、对齐、repeatTimes 等约束

## 必须输入
| 字段 | 必填 | 示例 |
|------|------|------|
| `op_name` | 是 | `my_new_operator` |
| `OpClass` | 是 | `MyNewOperator` |
| `attrs_index_map` | 是 | `{"group": 0, "scale": 1}` |
| `workspace_rule` | 是 | `ws[0] = inputSize * 2` |
| `tilingdata_fields` | 是 | `["inputSize", "outputSize", "scale"]` |

## 允许修改范围
- `mc2/<op_name>/op_host/op_tiling/<op_name>_tiling.cpp`
- `mc2/<op_name>/op_kernel/<op_name>_tiling.h`

## 禁止事项
- ❌ 禁止修改 kernel/op_api/op_host def/infershape
- ❌ 禁止修改其他算子目录

## 必须产出
1. `op_kernel/<op_name>_tiling.h` - `<OpClass>TilingData` 结构体
2. `op_host/op_tiling/<op_name>_tiling.cpp` - 完整 tiling 函数
3. `op_kernel/<op_name>_tiling_key.h` - TilingKey / 模板分支定义

## 执行步骤
1. 实现 `<op_name>_tiling.h`（定义 TilingData 结构体）
2. 实现 `<op_name>_tiling.cpp`（按 REFERENCE.md 标准流程）
3. 文件末尾注册：`IMPL_OP_OPTILING(<OpClass>).Tiling(<OpClass>TilingFunc);`

---

### 通信类 TilingData 结构体标准

通信/分布式算子的 `TilingData` 结构体必须包含如下字段：
- `Mc2InitTiling mc2InitTiling;`  // 通信初始配置字段
- `Mc2CcTiling mc2CcTiling;`      // 通信分组/任务等字段
- 业务信息请封装进内嵌 Info struct，如 shape、slice、tile 数等主算子特性

> **示例：**
```cpp
struct NewOpTilingInfo {
    int64_t totalLength;    // 总数据长度，可根据实际业务增减
    int64_t tileNum;        // 分块数量
    // ...其他自定义字段
};

struct NewOpTilingData {
    Mc2InitTiling mc2InitTiling;     // 通信初始配置
    Mc2CcTiling mc2CcTiling;         // 通信分组/任务等
    NewOpTilingInfo newOpTilingInfo;           // 算子 shape、分块等主业务
};
```

- 非通信算子可省略 `Mc2InitTiling` 和 `Mc2CcTiling`，仅保留自定义的 Info 结构体。
- 推荐 Info 子结构体用于承载算子自身业务及扩展参数，便于后续自动化和复用。
- 字段名与实际业务保持一致，避免冗余；如涉及多通信配置，可按需扩展 ccTiling/组。

---

### tiling_key.h 编写规范

> 详细参数声明与模板组合，请优先查阅本地文档 `asc-devkit/docs/api/context/Tiling模板编程.md` 与 `asc-devkit/docs/api/context/模板参数定义.md`。


MC2 各算子的 `*_tiling_key.h` 文件用于模板参数的标准声明、自动参数空间分支和 Kernel 匹配。主要规范如下：

- **头文件保护和版权头**：标准化书写，不可省略
- **宏参数声明**：所有枚举/布尔/整型参数都建议用 `#define` 宏统一声明，避免魔数
- **参数模板声明**：全部采用宏 init，用 `ASCENDC_TPL_ARGS_DECL` 实现参数注册
- **参数组合声明**：用 `ASCENDC_TPL_SEL`/`ASCENDC_TPL_ARGS_SEL` 明确所有支持的组态组合，接口自动筛选
- **命名规范**：参数名全大写、风格与主算子逻辑保持一致并附注释
- **推荐 namespace 包裹**：如 `namespace Mc2Tiling{}`，防止命名污染
- **结尾保护**：`#endif // XXX_TILING_KEY_H`

> **标准模板示例：**
```cpp
#ifndef NEW_OP_TILING_KEY_H
#define NEW_OP_TILING_KEY_H

#include "ascendc/host_api/tiling/template_argument.h"

// === 参数宏定义 ===
#define NEW_OP_SCH_MODE_BASIC  0   // 默认调度模式
#define NEW_OP_SCH_MODE_ADV    1   // 高级调度
#define NEW_OP_QUANT_OFF       0   // 不量化
#define NEW_OP_QUANT_ON        1   // 启用量化
#define NEW_OP_COMM_MTE        0   // MTE
#define NEW_OP_COMM_AICPU      1   // AICPU

namespace Mc2Tiling {

ASCENDC_TPL_ARGS_DECL(NewOp,
    ASCENDC_TPL_BOOL_DECL(ENABLE_QUANT, 0, 1),
    ASCENDC_TPL_UINT_DECL(SCH_MODE, 1, ASCENDC_TPL_UI_LIST, NEW_OP_SCH_MODE_BASIC, NEW_OP_SCH_MODE_ADV),
    ASCENDC_TPL_UINT_DECL(COMM_MODE, 1, ASCENDC_TPL_UI_LIST, NEW_OP_COMM_MTE, NEW_OP_COMM_AICPU)
    // ...可扩展
);

ASCENDC_TPL_SEL(
    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_BOOL_SEL(ENABLE_QUANT, 0, 1),
        ASCENDC_TPL_UINT_SEL(SCH_MODE, ASCENDC_TPL_UI_LIST, NEW_OP_SCH_MODE_BASIC, NEW_OP_SCH_MODE_ADV),
        ASCENDC_TPL_UINT_SEL(COMM_MODE, ASCENDC_TPL_UI_LIST, NEW_OP_COMM_MTE, NEW_OP_COMM_AICPU)
    ),
    // ...其他参数组合
);

} // namespace

#endif // NEW_OP_TILING_KEY_H
```

- 用法举例：量化/调度/平台/通信模式均可独立混合扩展，参数命名与实现保持一致。
- 推荐所有涉及“特性开关”、“算法模式”都写入参数模板，便于 kernel 自动切分与大规模自动化。
- 对于极简算子，单一参数也可；复杂混合场景强烈建议结构化分组。


#### 【重要】与输入张量属性动态挂钩的 tiling_key.h 模式

- MC2 通信/高阶算子的很多 TilingKey 参数（如 dtype/layout/batch/group/dim）需直接与输入 tensor 的实际类型、shape、布局等动态挂钩
- 建议所有这类参数使用 `ASCENDC_TPL_UINT_DECL(..., [Dynamic])` 明确声明，并在注释中指明“由 kernel 注册/自动提取分支”
- 典型代码写法如下：

```cpp
#define TYPE_FLOAT16 0
#define TYPE_FLOAT32 1
#define LAYOUT_NCHW  0
#define LAYOUT_NHWC  1

ASCENDC_TPL_ARGS_DECL(MyOp,
    ASCENDC_TPL_UINT_DECL(INPUT_DTYPE, 1, ASCENDC_TPL_UI_LIST, TYPE_FLOAT16, TYPE_FLOAT32),     // [Dynamic] 绑定输入 dtype
    ASCENDC_TPL_UINT_DECL(INPUT_LAYOUT, 1, ASCENDC_TPL_UI_LIST, LAYOUT_NCHW, LAYOUT_NHWC),     // [Dynamic] 绑定 layout
    ASCENDC_TPL_UINT_DECL(BATCH_SIZE, 5, ASCENDC_TPL_UI_VAR),                                  // [Dynamic] 支持 batch size 变长
    ...
);
```
- agent 侧实现时应自动从解析/推断出的输入 tensor 属性映射/传递到模板参数，有效管理 kernel 分支
- 组合选择时，支持所有输入动态组合空间（如 range、enum、掩码等）

---

## 完成清单格式
```markdown
## Stage 3 完成

### 修改文件
- mc2/<op_name>/op_kernel/<op_name>_tiling.h ✅
- mc2/<op_name>/op_host/op_tiling/<op_name>_tiling.cpp ✅

### Tiling 规则检查
- ✅ 文件位置正确
- ✅ 命名空间 `namespace optiling`
- ✅ 函数签名正确
- ✅ 注册写法正确
- ✅ 标准流程完整

### 待实现（后续 Stage）
- ⏸️ op_kernel: Stage 4
```

## 阶段检查清单

- [ ] 是否明确切分策略
- [ ] 是否明确 workspace 规则
- [ ] 是否定义 TilingData
- [ ] 是否完成 TilingKey 输出
- [ ] 是否完成 TilingFunc
- [ ] 是否完成注册写法
