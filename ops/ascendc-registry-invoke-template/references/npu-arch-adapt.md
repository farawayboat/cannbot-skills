# 多芯片开发指南

以**文件为维度**，说明开发支持多芯片的算子时，各文件需要关注的芯片相关要点与写法。

**核心原则：同架构芯片在运行时必须走完全相同的代码路径。**

> 算子目录结构参见 `ascendc-registry-invoke-template` 技能（SKILL.md §关键交付件）；芯片架构参数（NpuArch、SocVersion 映射表）参见 `ascendc-npu-arch` 技能。

---

## 一、各文件的多芯片关注点

开发多芯片算子时，以下文件需要关注芯片差异。标注了**关注程度**和**关注原因**。

| 序号 | 文件 | 关注程度 | 易漏程度 | 关注点 |
| :--: | ---- | :-----: | :------: | ------ |
|  1  | `_def.cpp` | **高** | 低 | 每个芯片需单独 `AddConfig` 注册 |
|  2  | `config/` | **高** | 低 | 每个芯片需独立配置目录 |
|  3  | `CMakeLists.txt` | **高** | 中 | 编译配置中需列出所有支持的芯片 |
|  4  | Tiling 代码 | **高** | 中 | 芯片相关的 tiling 分支判断 |
|  5  | Infershape 代码 | 低 | 低 | 偶有芯片相关字符串判断 |
|  6  | op_api 运行时分发 | **高** | **高** | 运行时按芯片分发逻辑，最易遗漏 |
|  7  | `ascendc_config.json` | **高*** | **高** | 每个芯片需在 compute_units 中列出。*部分仓库无此文件 |
|  8  | 枚举/基础设施层 | 视情况 | 中 | 芯片枚举和公共判断函数 |
|  9  | `build.sh` | **高** | 中 | 编译入口，需声明支持的芯片列表 |

> **易漏说明：** op_api（序号6）和 ascendc_config.json（序号7）是最容易遗漏的两个文件。build.sh（序号9）遗漏将导致 CI/编译系统无法识别芯片。

---

## 二、各文件的多芯片支持方法

> **架构概念速查**（完整映射表见 `ascendc-npu-arch` 技能）：
> - **Tiling 目录**：arch35（ascend950 / ascend350 / mc62cm12a / ascend910_96）、arch32（ascend910b / ascend910_93 / ascend310p）
> - **同构芯片** = NpuArch 相同 → 仅追加 SocVersion 等值判断，NpuArch 自动覆盖
> - **异构芯片** = NpuArch 不同但 AICore 相同 → 需同时追加 SocVersion 和 NpuArch 判断

### 3.1 文件 1：算子注册 `_def.cpp`

**作用：** 为每个芯片注册算子配置（dtype 支持列表、参数格式等）。

**文件位置：** `op_host/{op}_def.cpp`

**多芯片写法：** 每个支持的芯片需要一条 `AddConfig`，同架构芯片共用同一个 config 对象。

```cpp
this->AICore().AddConfig("<芯片1>", configObj);
this->AICore().AddConfig("<芯片2>", configObj);  // 同架构芯片共用 configObj
```

**示例：**

```cpp
this->AICore().AddConfig("ascend950", aicoreConfig);
this->AICore().AddConfig("mc62cm12a", aicoreConfig);  // 同架构，共用 aicoreConfig
```

### 3.2 文件 2：芯片配置目录 `config/`

**作用：** 存放每个芯片独立的 tiling 配置和内核二进制注册信息。

**文件位置：** `op_host/config/{芯片名}/`，每个芯片一个目录，包含：

- `{op}_binary.json` — 内核二进制注册（dtype→bin_filename 映射）
- `{op}_simplified_key.ini` — simplified_key 编译模式（通常 `default=0`）

**多芯片写法：** 每个支持的芯片需要一个独立目录。新增芯片时，从已有同架构芯片的目录复制。

```bash
cp -r op_host/config/<已有芯片>/ op_host/config/<新芯片>/
```

> 如果算子在多个仓库存在，每个仓库的 config 目录都需要有对应芯片的配置。

---

### 3.3 文件 3：编译配置 `CMakeLists.txt`

**作用：** 控制编译时包含哪些芯片的 kernel 代码。

**文件位置：** 算子根目录或 `op_host/` 下的 `CMakeLists.txt`

**多芯片写法 — 两种常见模式：**

#### 模式 A — 列表声明

通过列表变量声明所有支持的芯片及其 tiling 目录，一一对应。

```cmake
set(SUPPORT_COMPUTE_UNIT "<芯片1>" "<芯片2>")
set(SUPPORT_TILING_DIR "<tiling_dir1>" "<tiling_dir2>")
```

> `SUPPORT_TILING_DIR` 条目数必须**严格等于** `SUPPORT_COMPUTE_UNIT` 条目数（1:1）。

#### 模式 B — 条件分支

通过 `if/elseif/else` 按芯片分发编译选项。同架构芯片的 `elseif` 块内容一致。

```cmake
if(<CHIP_CONDITION> STREQUAL "<芯片1>")
    # ...芯片1 的编译选项...
elseif(<CHIP_CONDITION> STREQUAL "<芯片2>")
    # ...芯片2 的编译选项（与芯片1 一致）...
else()
    # ...其他芯片逻辑...
endif()
```

**条件分支模式的约束：**

1. **不可丢失 `else()` 分支**：若原始为 `if/else`，扩展后必须为 `if/elseif/else`
2. **同架构芯片块内容一致**：不可出现 if-block 为空但 elseif-block 有内容
3. **同一 if/endif 链内芯片条件不可重复**

```cmake
# 错误：丢失 else()
if(<COND> STREQUAL "<芯片1>")
    ...
elseif(<COND> STREQUAL "<芯片2>")
    ...
endif()

# 正确：保留 else()
if(<COND> STREQUAL "<芯片1>")
    ...
elseif(<COND> STREQUAL "<芯片2>")
    ...
else()
    ...原 else 逻辑...
endif()
```

**if/endif 平衡校验：**
```bash
grep -cE '^\s*if\s*\(' CMakeLists.txt   # 仅计数 if（不含 elseif），应与下条相等
grep -c 'endif()' CMakeLists.txt
```

---

### 3.4 文件 4：Tiling 代码

**作用：** 根据芯片版本选择不同的 tiling 实现。同架构芯片走相同的 tiling 路径。

**文件位置：** `op_host/*_tiling*.cpp`、`op_host/*_tiling_arch*.cpp`

**多芯片写法（三种常见模式）：**

| 模式 | 识别特征 | 多芯片写法 |
| ---- | -------- | ---------- |
| **A. IsRegbase 公共函数** | 调用 `IsRegbase()` 或 `IsRegbaseSocVersion()` | 同构芯片自动覆盖；异构芯片修改公共函数 NpuArch 集合 |
| **B. SocVersion 硬编码比较** | `!= SocVersion::<芯片A>` | 追加 `&& != SocVersion::<芯片B>` |
| **C. 布尔标志** | `is<芯片A>` 变量 | 扩展为 `(== SocVersion::<芯片A> \|\| == SocVersion::<芯片B>)` |

---

### 3.5 文件 5：Infershape 代码

**作用：** 形状推导逻辑。大部分算子无芯片相关逻辑，**仅当存在芯片字符串判断时才需要关注**。

**文件位置：** `op_host/*_infershape.cpp`

**多芯片写法：**

```cpp
// 已有芯片 A 的判断，增加芯片 B：
if (platform_info.str_info.short_soc_version == "<芯片A>" ||
    platform_info.str_info.short_soc_version == "<芯片B>") {
```

---

### 3.6 文件 6：op_api 运行时分发

**作用：** 运行时根据芯片版本决定调用哪个实现、返回哪些 dtype 支持列表。**最容易遗漏的文件。**

**文件位置：** `op_api/*.cpp` 或 `op_host/op_api/*.cpp` — **两种路径都要覆盖。**

**多芯片写法 — 按判断模式分类：**

| 判断模式 | 代码特征 | 同构芯片（NpuArch 相同） | 异构芯片（NpuArch 不同） |
| -------- | -------- | ----------------------- | ----------------------- |
| **等值判断** | `== SocVersion::<芯片A>` | 追加 `\|\| == SocVersion::<芯片B>` | 追加 `\|\| npuArch == <芯片B_NPUARCH>` |
| **不等值判断** | `!= SocVersion::<芯片A>` | 追加 `&& != SocVersion::<芯片B>` | 追加 `&& != SocVersion::<芯片B>` 且追加 `\|\| npuArch == <芯片B_NPUARCH>` |
| **范围判断** | `>= X && <= Y` | 追加 `\|\| == SocVersion::<芯片B>` | 追加 `\|\| npuArch == <芯片B_NPUARCH>` |
| **IsRegbase 门控** | 调用 `IsRegbase()` 或 `IsRegbaseSocVersion()` | 自动覆盖，无需修改 | 修改公共函数 NpuArch 集合 |
| **switch/case** | `case NpuArch::<芯片A_NPUARCH>:` | 自动命中，无需修改 | 追加 `case <芯片B_NPUARCH>:` |

> **注意：** 范围判断中禁止直接使用 `SocVersion::<芯片B>`（仅等值判断可用）。注意 `&&` 和 `||` 运算符优先级，必要时加括号。

---

### 3.7 文件 7：ascendc_config.json

**作用：** 编译系统的算子配置，控制 kernel 针对哪些芯片编译。

> 部分仓库无此文件（使用按算子 `op_host/config/` 替代），跳过即可。

**文件位置：** `<repo>/scripts/kernel/binary_config/ascendc_config.json`

**多芯片写法：** 在 `compute_units` 中列出所有支持的芯片。如有 `compile_options` 或 `auto_sync`，每个芯片的配置需一致。

```json
{"name":"<OpName>", "compute_units": ["<芯片1>", "<芯片2>"], "auto_sync": false}
```

```json
// compile_options：每个芯片的值一致
"compile_options": {"<芯片1>": ["-mllvm ..."], "<芯片2>": ["-mllvm ..."]}

// auto_sync 字典：每个芯片的值一致
"auto_sync": {"<芯片1>": false, "<芯片2>": false}
```

> **注意：** 文件含非标 JSON 语法（尾逗号、注释等），禁止使用 `json.load()` 解析。**无裸键模式**（`"<芯片1>", "<芯片2>":[...]` 是非法格式）。

---

### 3.8 文件 8：枚举/基础设施层

**作用：** 芯片枚举定义和公共架构判断函数。添加新芯片支持时的前置条件。

**涉及组件：**

| 组件 | 作用 |
|------|------|
| SocVersion 枚举（tiling 层） | 芯片版本枚举，tiling 代码使用 |
| SocVersion 枚举（op_api 层） | 芯片版本枚举，op_api 代码使用 |
| IsRegbase / IsRegbaseSocVersion 公共函数 | NpuArch 集合判断，控制是否走 regbase 路径 |

**多芯片关注点：**

- 新增芯片的 SocVersion 枚举值需存在于枚举定义中。
- 异构芯片（NpuArch 不同）需追加 `NpuArch::<新芯片_NPUARCH>` 到公共函数的 NpuArch 集合（改 1 处覆盖全部调用点）。
- 同构芯片（NpuArch 相同）无需修改公共函数。

---

### 3.9 文件 9：build.sh

**作用：** 仓库编译入口脚本，控制 `--soc` 参数校验、CI 编译、example 和 simulator 流程。

**文件位置：** 各仓库根目录 `build.sh`

**多芯片关注点：**

| 位置 | 说明 | 多芯片写法 |
|------|------|-----------|
| `SUPPORT_COMPUTE_UNIT_SHORT` 数组 | 声明支持的芯片列表，控制 `--soc` 参数校验 | 列出所有芯片：`"<芯片1>" "<芯片2>"` |
| usage 帮助文本 | 用户可见的 `--soc` 参数说明 | 列出所有选项：`[<芯片1> <芯片2> ...]` |
| `$COMPUTE_UNIT == "<芯片>"` 路径 | example 的 archXX 目录查找 | 同架构芯片用 `\|\|` 归并 |
| `get_simulator_chip_version` | simulator 芯片版本映射 | 每个芯片一个 case |
| `SOC_HARDWARE_MAP`（如存在） | 硬件类型映射 | 每个芯片一个条目 |
| ut 默认 soc 列表 | CI/UT 硬编码 soc | 列出所有芯片 |

> **同构芯片**共享 archXX 目录和 simulator 版本号，example 路径使用相同 `archXX/` 子目录。

---

## 三、无需关注芯片差异的文件

以下文件在所有芯片间共享，**不涉及芯片差异处理**：

| 文件 | 原因 |
| ---- | ---- |
| `op_kernel/` | kernel 代码在同构/异构芯片间共享（相同 AICore 架构） |
| `op_graph/` | 图模式 IR 注册与芯片无关 |
| `framework/` | ONNX 插件桥接与芯片无关 |
| `docs/` | API 文档无芯片相关内容 |
| `examples/` | 调用示例无芯片相关内容 |
| `tests/` | 测试用例与芯片无关，由构建系统选择目标芯片 |

---

## 四、仓库关系与排查范围

算子代码可能分布在多个仓库。**同一算子在多个仓库存在时，每个仓库的多芯片支持要同步。**

| 仓库 | 域 | ascendc_config.json |
|------|-----|:-----------------:|
| cann | 主仓，旧版/私有算子 | 有 |
| ops-nn | 开源算子（nn 域） | 有 |
| ops-math | 开源算子（math 域） | 有 |
| ops-cv | 开源算子（cv 域） | 有 |
| ops-transformer | 开源算子（transformer 域） | **无** |

**排查步骤：**

1. 确定算子在哪些仓库存在（搜索算子目录名）
2. 在每个仓库中检查上述 9 个文件的多芯片支持
3. 无 `ascendc_config.json` 的仓库跳过文件 7

---

## 五、芯片相关代码搜索命令

将 `<芯片>`、`<芯片_SV>`、`<芯片_NPUARCH>` 替换为实际参数后执行：

```bash
# === 1. 算子注册 _def.cpp ===
grep -n 'AddConfig.*<芯片>' <算子目录>/op_host/*_def.cpp

# === 2. 配置目录 ===
ls <算子目录>/op_host/config/

# === 3. CMakeLists.txt ===
grep -rn '<芯片>\|SUPPORT_COMPUTE_UNIT\|ASCEND_COMPUTE_UNIT' <算子目录>/

# === 4. Tiling 代码 ===
grep -rn '<芯片_SV>\|<芯片_NPUARCH>\|IsRegbase\|\bis<芯片>' <算子目录>/op_host/*tiling*

# === 5. Infershape 代码 ===
grep -n '<芯片_SV_LABEL>' <算子目录>/op_host/*infershape*

# === 6. op_api 运行时分发（两种路径都要搜）===
grep -rn '<芯片_SV>\|<芯片_NPUARCH>\|IsRegbase\|>=.*SocVersion' \
    <算子目录>/op_api/ <算子目录>/op_host/op_api/ 2>/dev/null

# === 7. ascendc_config.json（如仓库无此文件则跳过）===
grep -n '<算子名>\|<芯片>' <仓库>/scripts/kernel/binary_config/ascendc_config.json

# === 8. 基础设施层 ===
grep -rn '<芯片_NPUARCH>' common/inc/op_api/    # IsRegbase 公共函数
grep -rn '<芯片_NPUARCH>' common/src/           # tiling 层公共函数

# === 9. build.sh ===
grep -n '<芯片>' build.sh
```

---

## 六、常见陷阱速查

| 陷阱 | 后果 | 预防 |
| ---- | ---- | ---- |
| `sed {p;s}` 修改 TILING_DIR | 条目数与 COMPUTE_UNIT 不匹配 | 根据 COMPUTE_UNIT 列表重新生成整行 |
| sed 产生裸 JSON 键 | JSON 解析错误 | 用精确替换，确保每个键都有独立的值 |
| JSON 文件用 `json.load()` | Python 报错（尾逗号、注释等非标语法） | 用原始字符串替换，不要解析 |
| `_def.cpp` 注释未更新 | 注释仍引用旧芯片名 | 复制后修改注释中的芯片名 |
| `compile_options` 不一致 | 不同芯片编译选项不同 | 同架构芯片选项必须**完全一致** |
| `&&` 和 `\|\|` 优先级错误 | 逻辑判断与预期不符 | 添加括号确保优先级正确 |
| op_api 只搜了一种路径 | 遗漏 `op_host/op_api/` 中的代码 | 两种路径都搜索 |
| 搜索不存在的 ascendc_config.json | 浪费时间 | 先确认仓库是否有此文件 |
| 同构芯片误改 NpuArch 分支 | 引入不必要修改，可能引入 bug | 同构芯片仅追加 SocVersion 等值判断 |
| **批量脚本重复执行** | **条目加倍，JSON 格式损坏** | **执行一次后立即验证；先查目标是否已存在再写** |
| **CMake if/else 改为 if/elseif 丢 else** | **非目标芯片失去原逻辑路径** | **新增 elseif 后保留原 else()；用 `grep -c` 校验 if/endif 平衡** |
| **CMake 空 if-body** | **芯片块内容被错误迁移** | **同构芯片 if-block 与 elseif-block 内容须完全一致** |
| **CMake 同一 if/endif 链内芯片条件重复** | **同一芯片出现多个 elseif 块** | **去重：每个 STREQUAL 条件只出现一次** |
| **build.sh 遗漏芯片** | **CI/编译系统不支持该芯片** | **检查 SUPPORT_COMPUTE_UNIT_SHORT、usage、example 路径、simulator、SOC_HARDWARE_MAP** |
| **ascendc_config.json 裸键** | **非法 JSON** | **compile_options/auto_sync 中每个键必须有 `: value`** |

