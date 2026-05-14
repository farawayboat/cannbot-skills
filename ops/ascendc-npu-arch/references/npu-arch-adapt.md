# 新 SOC 芯片适配指南

本文档以**交付件为维度**，列出 CANN 算子涉及的全部交付件，以及新增 SOC（芯片）时的逐项适配排查清单与修改方法。

**核心原则：新芯片在运行时必须和基准芯片走完全相同的代码路径。**

> 芯片架构参数（NpuArch、SocVersion、archXX 目录映射等）参见 [NPU 架构详细指南](npu-arch-guide.md)。

---

## 目录

1. [新增算子交付件总览](#一新增算子交付件总览)
2. [新增 SOC 适配排查清单](#二新增-soc-适配排查清单)
3. [各交付件适配方法](#三各交付件适配方法)
   - [3.1 算子注册 `_def.cpp`](#31-交付件-1算子注册文件-defcpp)
   - [3.2 配置目录 `config/`](#32-交付件-2配置目录-config)
   - [3.3 编译配置 `CMakeLists.txt`](#33-交付件-3编译配置-cmakeliststxt)
   - [3.4 Tiling 代码](#34-交付件-4tiling-代码)
   - [3.5 Infershape 代码](#35-交付件-5infershape-代码可选)
   - [3.6 op_api 运行时分发](#36-交付件-6op_api-运行时分发最容易遗漏)
   - [3.7 ascendc_config.json](#37-交付件-7ascendc_configjson)
   - [3.8 枚举/基础设施层](#38-交付件-8枚举基础设施层)
   - [3.9 build.sh](#39-交付件-9buildsh)
4. [SOC 适配不需要修改的文件](#四soc-适配不需要修改的文件)
5. [仓库关系与排查范围](#五仓库关系与排查范围)
6. [芯片参数速查表](#六芯片参数速查表)
7. [排查命令汇总](#七排查命令汇总)
8. [常见陷阱速查](#八常见陷阱速查)

---

## 一、新增算子交付件总览

开发一个新算子需要准备以下交付件。按模块分为 8 类。

### 1.1 标准算子目录结构

```
{domain}/{op}/
├── CMakeLists.txt                  # 构建配置
├── README.md                       # 算子说明
├── docs/                           # API 文档
│   └── aclnn{Op}.md
├── examples/                       # 调用示例
│   └── test_aclnn_{op}.cpp
├── op_api/                         # ACLNN 对外接口层 ★
│   ├── aclnn_{op}.h / .cpp         #   二级 aclnn 公共 API（GetWorkspaceSize + 执行）
│   └── {op}.h / .cpp               #   Level 0 算子 API
├── op_host/                        # Host 侧逻辑 ★
│   ├── {op}_def.cpp                #   算子注册：输入输出、dtype、AICore 配置
│   ├── {op}_infershape.cpp         #   Shape 推导
│   ├── {op}_tiling.h / .cpp        #   Tiling 数据结构与实现
│   ├── arch35/                     #   架构特定的 tiling（arch35/arch32）
│   │   └── {op}_tiling_arch35.h / .cpp
│   └── config/                     #   芯片特定的二进制配置 ★
│       └── {soc}/
│           ├── {op}_binary.json    #     内核二进制注册（dtype→bin 映射）
│           └── {op}_simplified_key.ini
├── op_kernel/                      # Kernel 侧实现
│   ├── {op}_apt.cpp                #   Ascend C kernel 入口（__aicore__）
│   └── arch35/                     #   架构特定的 kernel 代码
│       └── {op}_dag.h / {op}_struct.h
├── op_graph/                       # 图模式适配（可选）
│   └── {op}_proto.h                #   GE 图 IR 注册
├── tests/                          # 测试代码
│   ├── st/                         #   集成测试
│   └── ut/                         #   单元测试（op_api / op_host / op_kernel）
└── framework/                      # ONNX 插件桥接（可选）
    └── {op}_onnx_plugin.cpp
```

> ★ 标记的模块在 SOC 适配时需要重点排查。

### 1.2 交付件清单

| 类别       | 交付件                                 |  必需  | 说明                                                                                 |
| ---------- | -------------------------------------- | :----: | ------------------------------------------------------------------------------------ |
| **构建**   | `CMakeLists.txt`                       |   是   | 编译配置：SUPPORT_COMPUTE_UNIT、TILING_DIR、编译选项                                 |
| **构建**   | `ascendc_config.json`                  |  是*  | 算子编译条目（compute_units、compile_options、auto_sync）。*ops-transformer 无此文件 |
| **Host**   | `{op}_def.cpp`                         |   是   | 算子注册：输入输出规格、dtype、AICore 配置（AddConfig）                              |
| **Host**   | `{op}_infershape.cpp`                  |   是   | Shape 推导逻辑                                                                       |
| **Host**   | `{op}_tiling.h/.cpp`                   |   是   | Tiling 数据结构与切分逻辑                                                            |
| **Host**   | `arch*/{op}_tiling_arch*.h/.cpp`       |   是   | 架构特定的 tiling 实现                                                               |
| **Host**   | `config/{soc}/{op}_binary.json`        |   是   | 内核二进制注册（dtype→bin_file 映射）                                               |
| **Host**   | `config/{soc}/{op}_simplified_key.ini` |   是   | simplified_key 编译模式                                                              |
| **API**    | `aclnn_{op}.h/.cpp`                    |   是   | 二级 aclnn 公共 API（GetWorkspaceSize + Execute）                                    |
| **API**    | `{op}.h/.cpp`                          |   是   | Level 0 算子 API                                                                     |
| **Kernel** | `{op}_apt.cpp`                         |   是   | Ascend C kernel 入口                                                                 |
| **Kernel** | `arch*/{op}_dag.h`                     |   是   | DAG 计算图定义                                                                       |
| **Kernel** | `arch*/{op}_struct.h`                  | 视情况 | 结构体/参数定义                                                                      |
| **图模式** | `op_graph/{op}_proto.h`                |   否   | GE 图 IR 注册                                                                        |
| **文档**   | `docs/aclnn{Op}.md`                    |   是   | API 文档                                                                             |
| **示例**   | `examples/test_aclnn_{op}.cpp`         |   是   | 调用示例                                                                             |
| **测试**   | `tests/st/`、`tests/ut/`               |   是   | 集成测试与单元测试                                                                   |
| **ONNX**   | `framework/{op}_onnx_plugin.cpp`       |   否   | ONNX 插件桥接                                                                        |
| **构建**   | `build.sh`                             |   是   | 仓库编译入口脚本，控制 `--soc` 参数校验和 CI 流程                                      |

### 1.3 仓库差异

不同仓库的算子目录结构存在差异：

| 特征                    | ops-nn / ops-math / ops-cv  | ops-transformer                             |
| ----------------------- | --------------------------- | ------------------------------------------- |
| **目录层级**            | 2 级：`{domain}/{op}/`      | 3 级：`{domain}/{family}/{op}/`             |
| **op_api 位置**         | 独立目录 `op_api/`          | 混合：部分 `op_api/`，部分 `op_host/op_api/` |
| **CMake 模式**          | `SUPPORT_COMPUTE_UNIT` 列表 | 条件编译块 `if/elseif`（见 §3.3 模式 B）    |
| **ascendc_config.json** | 存在（集中式）              | **不存在**（使用按算子 config/ 替代）       |
| **op_host/config/**     | 每个算子都有                | 部分算子有（mc2 族、ffn 变体）              |
| **framework/**          | 无（ONNX 插件在 common/）   | 部分算子有独立 framework/ 目录              |

---

## 二、新增 SOC 适配排查清单

新增 SOC 时，按以下清单逐项检查。每个交付件标注了**是否必查**、**容易遗漏程度**和**判定标准**。

| 序号 | 交付件                |  必查  | 遗漏风险 | 文件位置                                           | 排查命令                                                                          | 判定标准                                                      |
| :--: | --------------------- | :-----: | :------: | -------------------------------------------------- | --------------------------------------------------------------------------------- | ------------------------------------------------------------- |
|  1  | `_def.cpp`            | **是** |    低    | `op_host/{op}_def.cpp`                             | `grep -n 'AddConfig.*<BASE>' {op}/op_host/*_def.cpp`                              | 基准芯片有 AddConfig → 目标芯片需追加                        |
|  2  | `config/`             | **是** |    低    | `op_host/config/{BASE}/`                           | `ls {op}/op_host/config/`                                                         | 基准芯片 config 目录存在 → 需复制                            |
|  3  | `CMakeLists.txt`      | **是** |    中    | 算子根目录或 `op_host/CMakeLists.txt`               | `grep -rn '<BASE>\|SUPPORT_COMPUTE_UNIT\|ASCEND_COMPUTE_UNIT' {op}/`              | 基准芯片出现在编译配置中 → 需追加                            |
|  4  | Tiling 代码           | **是** |    中    | `op_host/*tiling*`                                 | `grep -rn '<BASE_SV>\|<BASE_NPUARCH>\|IsRegbase' {op}/op_host/*tiling*`           | 有 SocVersion/NpuArch 判断 → 需扩展                          |
|  5  | Infershape 代码       |   否   |    低    | `op_host/*infershape*`                             | `grep -n '<BASE_SV_LABEL>' {op}/op_host/*infershape*`                             | 有芯片字符串判断 → 需追加                                    |
|  6  | op_api 运行时分发     | **是** |  **高**  | `op_api/` 和 `op_host/op_api/`（两种路径）         | `grep -rn '<BASE_SV>\|<BASE_NPUARCH>\|IsRegbase' {op}/op_api/ {op}/op_host/op_api/` | 有 SocVersion/NpuArch 判断 → 需扩展                          |
|  7  | `ascendc_config.json` | **是*** |  **高**  | `scripts/kernel/binary_config/ascendc_config.json` | `grep -n '{OpName}' {repo}/scripts/kernel/binary_config/ascendc_config.json`      | compute_units 含基准芯片 → 需追加。*ops-transformer 无此文件 |
|  8  | 枚举/基础设施层       | 视情况 |    中    | `platform_ascendc.h`、`platform.h`、公共函数       | `grep -rn '<TARGET_NPUARCH>' common/`                                             | 目标芯片枚举不存在 → 需先添加                                |
|  9  | `build.sh`            | **是** |    中    | 各仓库根目录 `build.sh`                             | `grep -n '<BASE>' build.sh \| grep -v '<TARGET>'`                        | 有 `<BASE>` 引用 → 需追加 `<TARGET>`                          |

> **遗漏风险说明：** op_api（序号6）和 ascendc_config.json（序号7）是最容易遗漏的两个交付件，务必重点排查。build.sh（序号9）为编译入口脚本，遗漏将导致 CI/编译系统无法识别新芯片。

---

## 三、各交付件适配方法

### 3.1 交付件 1：算子注册文件 `_def.cpp`

**功能说明：** 注册算子对不同芯片的配置（dtype 支持列表、参数格式等）。

**文件位置：** `op_host/{op}_def.cpp`

**判断是否需要修改：** 搜索基准芯片名是否出现在 `AddConfig` 中。如果基准芯片有注册，目标芯片必须追加注册。

**修改方法：** 在基准芯片的 `AddConfig` 之后追加，使用**同一个 config 对象**。

```cpp
// 基准芯片已有：
this->AICore().AddConfig("<BASE>", <BASE_CONFIG_OBJ>);  // 基准芯片配置

// 目标芯片追加（使用同一个 config 对象）：
this->AICore().AddConfig("<TARGET>", <BASE_CONFIG_OBJ>);  // 目标芯片配置

// 如果基准芯片使用默认 config（无参数）：
this->AICore().AddConfig("<BASE>");
this->AICore().AddConfig("<TARGET>");
```

**验证要点：**

- [X]  目标芯片的 `AddConfig` 已追加
- [X]  使用与基准芯片**同一个 config 对象**（不新建 config）
- [X]  注释中的芯片名已更新为目标芯片名称

**真实示例（relu_def.cpp, ops-nn）：**

```cpp
// 基准芯片 ascend950 已有注册，新增 mc62cm12a 时追加：
this->AICore().AddConfig("ascend950", aicoreConfig);
this->AICore().AddConfig("mc62cm12a", aicoreConfig);  // 同一个 aicoreConfig
```

---

### 3.2 交付件 2：配置目录 `config/`

**功能说明：** 存放算子针对特定芯片的 tiling 配置和内核二进制注册信息。

**文件位置：** `op_host/config/{芯片名}/`，每个芯片一个目录，包含两个文件：

- `{op}_binary.json` — 内核二进制注册（dtype→bin_filename 映射）
- `{op}_simplified_key.ini` — simplified_key 编译模式（通常 `default=0`）

**判定是否需要修改：** 如果 `op_host/config/{BASE}/` 目录存在，则需为目标芯片复制一份。

**修改方法：**

```bash
cp -r op_host/config/<BASE>/ op_host/config/<TARGET>/
```

**验证要点：**

- [X]  `op_host/config/<TARGET>/` 目录存在
- [X]  目录内容（`{op}_binary.json`、`{op}_simplified_key.ini`）与基准芯片一致
- [X]  如果算子在 cann 和 ops 子仓都有 config，两边都要复制

---

### 3.3 交付件 3：编译配置 `CMakeLists.txt`

**功能说明：** 控制算子编译时包含哪些芯片的 kernel 代码。

**文件位置：** 算子根目录 `CMakeLists.txt`（ops-transformer 可能在 `op_host/CMakeLists.txt`）

**判定是否需要修改：** 搜索基准芯片名是否出现在编译配置中。

#### 模式 A — `SUPPORT_COMPUTE_UNIT` 列表（ops-nn、ops-math、ops-cv）

```cmake
# 在 SUPPORT_COMPUTE_UNIT 和 SUPPORT_TILING_DIR 中追加目标芯片
set(SUPPORT_COMPUTE_UNIT "<BASE>" "<TARGET>")
set(SUPPORT_TILING_DIR "<BASE_TILING_DIR>" "<TARGET_TILING_DIR>")
```

**真实示例（add, ops-math）：**

```cmake
set(SUPPORT_COMPUTE_UNIT "ascend950" "mc62cm12a")
set(SUPPORT_TILING_DIR "arch35" "arch35")
add_all_modules_sources(OPTYPE add ACLNNTYPE aclnn_exclude
    COMPUTE_UNIT ${SUPPORT_COMPUTE_UNIT}
    TILING_DIR ${SUPPORT_TILING_DIR}
    DISABLE_IN_OPP TRUE)
```

#### 模式 B — 条件编译块（ops-transformer）

```cmake
# 在基准芯片的 if 块后插入 elseif 块
if("${ASCEND_COMPUTE_UNIT}" STREQUAL "<BASE>")
    ...
elseif("${ASCEND_COMPUTE_UNIT}" STREQUAL "<TARGET>")
    add_ops_compile_options(
        OP_NAME <OpName>
        COMPUTE_UNIT <TARGET_CMAKE_FLAG>
        OPTIONS -mllvm -cce-aicore-dcci-before-kernel-end=false
    )
else()
    ...
endif()
```

**验证要点：**

- [X]  模式 A：`SUPPORT_TILING_DIR` 条目数**严格等于** `SUPPORT_COMPUTE_UNIT` 条目数（1:1 对应）
- [X]  模式 B：目标芯片的 `COMPUTE_UNIT` 标志正确
- [X]  严禁使用 `sed {p;s}` 模式修改 TILING_DIR（会导致条目数不匹配）

#### 模式 B 语义校验（重要）

对于 ops-transformer 的条件编译模式，新增 `elseif` 块时须确保：

1. **不可丢失原始 `else()` 分支**：若原始为 `if/else`，适配后必须为 `if/elseif/else`
2. **if-block 与 elseif-block 内容一致**（同构芯片）：不可出现 if-block 为空但 elseif 有内容
3. **同一 if/endif 链内芯片条件不可重复**：避免同一 STREQUAL 条件出现两次

```cmake
# 错误：丢失 else()，非目标芯片逻辑被丢弃
if("${UNIT}" STREQUAL "<BASE>")
    ...archXX...
elseif("${UNIT}" STREQUAL "<TARGET>")
    ...archXX...
endif()

# 正确：保留原始 else()
if("${UNIT}" STREQUAL "<BASE>")
    ...archXX...
elseif("${UNIT}" STREQUAL "<TARGET>")
    ...archXX...
else()
    ...原 else 逻辑...
endif()
```

**if/endif 平衡校验命令**：
```bash
# 仅计数 if（不含 elseif），应与 endif() 数量相等
grep -cE '^\s*if\s*\(' CMakeLists.txt
grep -c 'endif()' CMakeLists.txt
```

---

### 3.4 交付件 4：Tiling 代码

**功能说明：** 算子的 tiling 策略中根据芯片版本选择不同的 tiling 实现。目标芯片必须走与基准芯片相同的 tiling 路径。

**文件位置：** `op_host/*_tiling*.cpp`、`op_host/*_tiling_arch*.cpp`

**判定是否需要修改：** 搜索 tiling 代码中是否有基准芯片的 SocVersion 或 NpuArch 判断。

**修改方法（三种常见模式）：**

| 模式                         | 识别特征                                     | 修改方法                                                                                  |
| ---------------------------- | -------------------------------------------- | ----------------------------------------------------------------------------------------- |
| **A. IsRegbase 公共函数**    | 调用 `IsRegbase()` 或 `IsRegbaseSocVersion()` | 异构芯片：修改公共函数 NpuArch 集合，追加 `<TARGET_NPUARCH>`；同构芯片：自动覆盖，无需修改 |
| **B. SocVersion 硬编码比较** | `!= SocVersion::<BASE_SV>`                   | 追加 `&& != SocVersion::<TARGET_SV>`                                                       |
| **C. 布尔标志**              | `is<BASE>` 变量                              | 扩展为 `(== <BASE_SV> \|\| == <TARGET_SV>)`                                                  |

**验证要点：**

- [X]  目标芯片运行时走与基准芯片相同的 tiling 代码路径
- [X]  异构芯片的 NpuArch 已追加到公共函数的集合中

---

### 3.5 交付件 5：Infershape 代码（可选）

**功能说明：** 算子的形状推导逻辑。大部分算子无芯片相关逻辑，**仅在搜索到芯片判断时才需要修改**。

**文件位置：** `op_host/*_infershape.cpp`

**判定是否需要修改：** 搜索是否有基准芯片字符串标签判断。如果无芯片相关逻辑则不需要修改。

**修改方法：**

```cpp
// 修改前：
if (platform_info.str_info.short_soc_version == "<BASE_SV_LABEL>") {
// 修改后：
if (platform_info.str_info.short_soc_version == "<BASE_SV_LABEL>" ||
    platform_info.str_info.short_soc_version == "<TARGET_SV_LABEL>") {
```

**验证要点：**

- [X]  字符串比较中追加了目标芯片标签
- [X]  set/list 初始化也追加了目标芯片字符串（如适用）

---

### 3.6 交付件 6：op_api 运行时分发（最容易遗漏）

**功能说明：** 运行时根据芯片版本决定调用哪个实现、返回哪些 dtype 支持列表等。**这是遗漏率最高的交付件。**

**文件位置：** `op_api/*.cpp` 或 `op_host/op_api/*.cpp` — **两种路径都要检查！**

> **路径差异说明：** ops-nn/ops-math/ops-cv 的 op_api 通常在独立目录 `op_api/`，ops-transformer 部分算子的 op_api 嵌套在 `op_host/op_api/`。务必两种路径都搜索。

**判定是否需要修改：** 搜索基准芯片的 SocVersion、NpuArch、IsRegbase 是否出现在 op_api 代码中。只要有出现就需要适配。

**修改方法 — 按判断模式分类：**

| 判断模式           | 代码特征                                     | 同构芯片（NpuArch 相同）            | 异构芯片（NpuArch 不同）                                                    |
| ------------------ | -------------------------------------------- | ----------------------------------- | --------------------------------------------------------------------------- |
| **等值判断**       | `== SocVersion::<BASE_SV>`                   | 追加 `\|\| == SocVersion::<TARGET_SV>` | 追加 `\|\| npuArch == <TARGET_NPUARCH>`                                      |
| **不等值判断**     | `!= SocVersion::<BASE_SV>`                   | 追加 `&& != SocVersion::<TARGET_SV>` | 追加 `&& != SocVersion::<TARGET_SV>` 且追加 `\|\| npuArch == <TARGET_NPUARCH>` |
| **范围判断**       | `>= X && <= Y`                               | 追加 `\|\| == SocVersion::<TARGET_SV>` | 追加 `\|\| npuArch == <TARGET_NPUARCH>`                                      |
| **IsRegbase 门控** | 调用 `IsRegbase()` 或 `IsRegbaseSocVersion()` | 无需修改（自动覆盖）                | 修改公共函数 NpuArch 集合                                                   |
| **switch/case**    | `case NpuArch::<BASE_NPUARCH>:`              | 无需修改（自动命中）                | 追加 `case <TARGET_NPUARCH>:`                                                |

> **关键约束：**
>
> - 禁止在范围判断中使用 `SocVersion::<TARGET_SV>`（仅等值判断可用）
> - 注意 `&&` 和 `||` 运算符优先级，必要时加括号

**验证要点：**

- [X]  每处 `SocVersion::<BASE_SV>` 等值/不等值判断都已追加目标芯片
- [X]  每处范围判断 `>= X && <= Y` 都已显式追加（**不依赖枚举排序**）
- [X]  异构芯片的 `NpuArch::<TARGET_NPUARCH>` 已追加到所有 NpuArch 相关分支
- [X]  IsRegbase 公共函数的 NpuArch 集合已包含异构目标芯片
- [X]  两种 op_api 路径都已检查（`op_api/` 和 `op_host/op_api/`）

---

### 3.7 交付件 7：ascendc_config.json

**功能说明：** 编译系统的算子配置文件，控制算子 kernel 针对哪些芯片编译。

> **仓库差异：** ops-nn、ops-math、ops-cv 有此文件；**ops-transformer 无此文件**（使用按算子 `op_host/config/` 替代，跳过此项）。

**文件位置：**

| 仓库            | 文件路径                                                        |
| --------------- | --------------------------------------------------------------- |
| ops-nn          | `ops/ops-nn/scripts/kernel/binary_config/ascendc_config.json`   |
| ops-math        | `ops/ops-math/scripts/kernel/binary_config/ascendc_config.json` |
| ops-cv          | `ops/ops-cv/scripts/kernel/binary_config/ascendc_config.json`   |
| ops-transformer | 无此文件，跳过                                                  |

**判定是否需要修改：** 搜索算子名，找到对应条目，检查 `compute_units` 是否包含基准芯片。

**修改方法：**

```json
// 修改前：
{"name":"<OpName>", "compute_units": ["<BASE>"], "auto_sync": false}

// 修改后：
{"name":"<OpName>", "compute_units": ["<BASE>", "<TARGET>"], "auto_sync": false}
```

如果条目包含 `compile_options`（按芯片区分的编译选项）：

```json
// 目标芯片的 compile_options 必须与基准芯片完全一致
"compile_options": {"<BASE>": ["-mllvm ..."], "<TARGET>": ["-mllvm ..."]}
```

如果 `auto_sync` 是按芯片区分的字典：

```json
// 目标芯片的 auto_sync 值必须与基准芯片相同
"auto_sync": {"<BASE>": false, "<TARGET>": false}
```

**真实示例（Relu, ops-nn）：**

```json
{"name":"Relu", "compute_units": ["ascend950"], "auto_sync": false,
 "compile_options": {"ascend950": ["--cce-simd-vf-fusion=true", "--cce-no-dcache-flush"]}}
```

新增 mc62cm12a 时：`compute_units` 追加 `"mc62cm12a"`，`compile_options` 追加 `"mc62cm12a"` 键（值与 ascend950 一致）。

**验证要点：**

- [X]  `compute_units` 数组已包含目标芯片
- [X]  `compile_options` 中目标芯片的值与基准芯片**完全一致**（如有）
- [X]  `auto_sync` 字典中目标芯片的值与基准芯片相同（如适用）
- [X]  **无裸键模式**（`"<BASE>", "<TARGET>":[...]` 是非法格式）
- [X]  文件含非标 JSON 语法（尾逗号、注释等），禁止使用 `json.load()` 解析

---

### 3.8 交付件 8：枚举/基础设施层

**功能说明：** 芯片枚举定义和公共架构判断函数。**通常是前置条件——先确认这些存在，再适配具体算子。**

**文件位置：**

| 组件                                | 文件                                                              | 作用                                      |
| ----------------------------------- | ----------------------------------------------------------------- | ----------------------------------------- |
| `platform_ascendc::SocVersion` 枚举 | `asc/asc-devkit/include/utils/tiling/platform/platform_ascendc.h` | tiling 层使用的芯片版本枚举               |
| `op::SocVersion` 枚举               | `ops-base/include/nnopbase/opdev/platform.h`                      | op_api 层使用的芯片版本枚举               |
| `IsRegbase()` 公共函数              | `common/inc/op_api/aclnn_util.h`（ops-nn）                        | NpuArch 集合判断，控制是否走 regbase 路径 |
| `IsRegbaseSocVersion()` 公共函数    | `common/src/tiling_base/tiling_util.cpp`（ops-transformer）       | NpuArch 集合判断，控制是否走 regbase 路径 |

**判定是否需要修改：**

- 目标芯片的 SocVersion 枚举值是否已存在于枚举定义中？如果不存在，需先添加。
- 如果目标芯片是**异构芯片**（NpuArch 不同），公共函数的 NpuArch 集合需追加。

**修改方法：**

- 异构芯片追加 `NpuArch::<TARGET_NPUARCH>` 到公共函数的 NpuArch 集合中（改 1 处覆盖全部调用点）
- 同构芯片无需修改公共函数

---

### 3.9 交付件 9：build.sh

**功能说明：** 各仓库的编译入口脚本，控制 CI 编译、打包、example 运行、simulator 等流程。

**文件位置：** 各仓库根目录 `build.sh`

**判定是否需要修改：** 搜索 `<BASE>` 是否出现在 build.sh 中。

**修改方法 — 按位置分类：**

| 位置 | 说明 | 修改示例 |
|------|------|---------|
| `SUPPORT_COMPUTE_UNIT_SHORT` 数组 | 声明支持的芯片短名列表，控制 `--soc` 参数校验 | 追加 `"<TARGET>"` |
| usage 帮助文本中的 soc 列表 | 用户可见的参数约束说明 | `[<BASE> <TARGET> ...]` |
| `$COMPUTE_UNIT == "<BASE>"` 代码路径 | example 的 archXX 目录查找 | 改为 `== "<BASE>" \|\| == "<TARGET>"` |
| `get_simulator_chip_version` 函数 | simulator 芯片版本映射 | 追加 `<TARGET>) echo "dav_XXXX" ;;` |
| `SOC_HARDWARE_MAP`（如存在） | 硬件类型映射表 | 追加 `[<TARGET>]="<Target Chip>"` |
| ut 默认 soc 列表 | CI/UT 流程中的硬编码 soc | 追加 `<TARGET>` |

**验证要点：**

- [X] `SUPPORT_COMPUTE_UNIT_SHORT` 数组已包含 `"<TARGET>"`
- [X] usage 文本中的 `--soc` 参数说明已包含 `<TARGET>`
- [X] 所有 `== "<BASE>"` 代码路径已追加 `|| == "<TARGET>"`（同构芯片用 `||`）
- [X] simulator 版本映射已追加对应条目

> **同构芯片特殊处理**：同构芯片共享 archXX 目录和 simulator 版本号，example 路径使用相同 `archXX/` 子目录。

---

## 四、SOC 适配不需要修改的文件

以下交付件在芯片适配时**不需要修改**（共享相同 AICore 架构的芯片之间）：

| 交付件       | 原因                                                               |
| ------------ | ------------------------------------------------------------------ |
| `op_kernel/` | kernel 代码在同构/异构芯片间共享（相同 AICore 架构）               |
| `op_graph/`  | 图模式 IR 注册与芯片无关                                           |
| `framework/` | ONNX 插件桥接与芯片无关                                            |
| `docs/`      | API 文档无芯片相关内容                                             |
| `examples/`  | 调用示例无芯片相关内容                                             |
| `tests/`     | **测试层不需要适配**（测试用例与芯片无关，由构建系统选择目标芯片） |

---

## 五、仓库关系与排查范围

算子代码可能分布在多个仓库。**核心原则：cann 仓和 ops 子仓只要存在相同组件，两边都要排查和适配。**

| 仓库名          | 路径                            | 域                         | ascendc_config.json |
| --------------- | ------------------------------- | -------------------------- | :-----------------: |
| cann            | `work_code/asl/ops/cann`        | 主仓，旧版/私有算子        |         有         |
| ops-nn          | `work_code/ops/ops-nn`          | 开源算子（nn 域）          |         有         |
| ops-math        | `work_code/ops/ops-math`        | 开源算子（math 域）        |         有         |
| ops-cv          | `work_code/ops/ops-cv`          | 开源算子（cv 域）          |         有         |
| ops-transformer | `work_code/ops/ops-transformer` | 开源算子（transformer 域） |      **无**      |

**排查步骤：**

1. 确定算子在哪些仓库存在（搜索算子目录名）
2. 在所有存在的仓库中搜索基准芯片引用
3. 对每个有引用的组件执行适配
4. ops-transformer 跳过交付件 7（ascendc_config.json）

---

## 六、芯片参数速查表

适配前**必须先确认目标芯片的架构参数**。

| 芯片         | SocVersion 枚举 | NpuArch    | AICore | Tiling Dir | CMake COMPUTE_UNIT 标志          |
| ------------ | --------------- | ---------- | ------ | ---------- | -------------------------------- |
| ascend950    | `ASCEND950`     | `DAV_3510` | arch35 | `arch35`   | 算子特定（如 `Ascend950PR_9599`） |
| ascend910_96 | `ASCEND910_96`  | `DAV_9201` | arch35 | `arch35`   | `ascend910_9691`                 |
| ascend350    | `ASCEND350`     | `DAV_3510` | arch35 | `arch35`   | 算子特定（如 `Ascend350_355e`）   |
| ascend910b   | `ASCEND910B`    | `DAV_2201` | arch32 | `arch32`   | —                               |
| ascend910_93 | `ASCEND910_93`  | `DAV_1001` | arch32 | `arch32`   | —                               |
| mc62cm12a    | `MC62CM12A`     | `DAV_3510` | arch35 | `arch35`   | `mc62cm12a`                      |

**芯片→Tiling 目录映射：**

- arch35：ascend950 / ascend350 / mc62cm12a / ascend910_96
- arch32：ascend310p / ascend910_93 / ascend910b / ascend910 / ascend910a

**NpuArch 关系判定：**

- NpuArch 相同 → **同构芯片**（适配复杂度低，NpuArch 自动覆盖）
- NpuArch 不同但 AICore 相同 → **异构芯片**（适配复杂度高，需同时改 NpuArch 和 SocVersion）

> 更多架构细节参见 [NPU 架构详细指南](npu-arch-guide.md)。

---

## 七、排查命令汇总

将 `<BASE>`、`<BASE_SV>`、`<BASE_SV_LABEL>`、`<BASE_NPUARCH>` 替换为实际芯片参数后执行：

```bash
# === 1. 算子注册 _def.cpp ===
grep -n 'AddConfig.*<BASE>' <算子目录>/op_host/*_def.cpp

# === 2. 配置目录 ===
ls <算子目录>/op_host/config/

# === 3. CMakeLists.txt ===
grep -rn '<BASE>\|SUPPORT_COMPUTE_UNIT\|ASCEND_COMPUTE_UNIT' <算子目录>/

# === 4. Tiling 代码 ===
grep -rn '<BASE_SV>\|<BASE_NPUARCH>\|IsRegbase\|\bis<BASE>' <算子目录>/op_host/*tiling*

# === 5. Infershape 代码 ===
grep -n '<BASE_SV_LABEL>' <算子目录>/op_host/*infershape*

# === 6. op_api 运行时分发（两种路径都要搜）===
grep -rn '<BASE_SV>\|<BASE_NPUARCH>\|IsRegbase\|>=.*SocVersion' \
    <算子目录>/op_api/ <算子目录>/op_host/op_api/ 2>/dev/null

# === 7. ascendc_config.json（ops-transformer 跳过）===
grep -n '<算子名>\|<BASE>' <ops仓>/scripts/kernel/binary_config/ascendc_config.json

# === 8. 基础设施层 ===
grep -rn '<TARGET_NPUARCH>' common/inc/op_api/aclnn_util.h       # ops-nn IsRegbase
grep -rn '<TARGET_NPUARCH>' common/src/tiling_base/tiling_util.cpp # ops-transformer

# === 9. build.sh ===
grep -n '<BASE>' build.sh | grep -v '<TARGET>'
```

---

## 八、常见陷阱速查

| 陷阱                                   | 后果                                  | 预防                                               |
| -------------------------------------- | ------------------------------------- | -------------------------------------------------- |
| `sed {p;s}` 修改 TILING_DIR            | 条目数与 COMPUTE_UNIT 不匹配          | 根据 COMPUTE_UNIT 列表重新生成整行                 |
| sed 产生裸 JSON 键                     | 变成无值的裸键，JSON 解析错误         | 用精确替换，确保每个键都有独立的值                 |
| JSON 文件用 `json.load()`              | Python 报错（尾逗号、注释等非标语法） | 用原始字符串替换，不要解析                         |
| `_def.cpp` 注释未更新                  | 注释仍引用基准芯片名                  | 复制后修改注释中的芯片名                           |
| `compile_options` 不一致               | 目标芯片编译选项与基准芯片不同        | 目标芯片选项必须与基准芯片**完全一致**             |
| `&&` 和 `\|\|` 优先级错误                | 逻辑判断与预期不符                    | 添加括号确保优先级正确                             |
| op_api 只搜了一种路径                  | 遗漏 `op_host/op_api/` 中的代码       | `op_api/` 和 `op_host/op_api/` 两种路径都搜索      |
| ops-transformer 查 ascendc_config.json | 浪费时间搜索不存在的文件              | 先确认仓库类型，ops-transformer 跳过此项           |
| 同构芯片误改 NpuArch 分支              | 引入不必要的修改，可能引入 bug        | 同构芯片（NpuArch 相同）仅追加 SocVersion 等值判断 |
| **批量脚本重复执行**                   | **所有条目加倍，JSON 格式损坏**       | **脚本执行一次后立即验证；用幂等性检查（先查目标是否已存在再写）** |
| **CMake if/else 被改为 if/elseif 丢 else** | **非目标芯片失去原逻辑路径**       | **新增 elseif 后必须保留原始 else()；修改后用 `grep -c 'endif()'` 与 `grep -c '\bif\s*\('` 校验平衡** |
| **CMake 空 if-body**                   | **目标芯片块内容被错误迁移**          | **if-block 与 elseif-block 内容须完全一致（同构芯片）** |
| **op_transformer CMake 重复芯片条件**  | **同一芯片出现多个 elseif 块**        | **去重：每个 STREQUAL 条件在 if/endif 链内只出现一次** |
| **build.sh 遗漏适配**                  | **CI/编译系统不支持新芯片**           | **检查 `SUPPORT_COMPUTE_UNIT_SHORT` 数组、usage 文本、example 路径判断、simulator 判断、SOC_HARDWARE_MAP** |
| **ascendc_config.json 裸键**           | **`"<BASE>", "<TARGET>": val` 非法 JSON** | **用 `sed -n` 抽查；compile_options/auto_sync 中每个键必须有 `: value`** |

