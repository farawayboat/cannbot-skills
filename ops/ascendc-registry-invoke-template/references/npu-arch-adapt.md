# 多芯片开发指南

以文件清单对照的方式，说明新增芯片时各适配点需要关注什么、怎么改。

---

## 核心原则

1. **同架构芯片在运行时必须走完全相同的代码路径。** 新增同架构芯片时，代码逻辑直接复用，仅在涉及芯片号（SocVersion）判断的位置追加新芯片号。
2. **构建系统按芯片号区分，算子代码按架构（NpuArch）分支。** 新增芯片号需在所有构建入口逐一注册；同架构芯片的 tiling、kernel 等代码路径自动覆盖。
3. **适配范围 = 算子目录内所有涉及芯片判断的文件 + 算子目录外集中管理的配置入口。** 改完务必在目录外 `grep` 算子名确认无遗漏。
4. **以仓库现有代码风格为准。** 变量名、缩进、写法因工程而异，以下均为举例。

---

## 适配清单

| # | 适配点 | 要查什么 | 同架构芯片怎么改 |
|:-:|--------|----------|-----------------|
| 1 | op_api 运行时分发 | `op_api` 子树中按 SocVersion / NpuArch 分支的代码 | 按 NpuArch 分支处自动覆盖；按 SocVersion 硬编码 `==` / `!=` 处追加新芯片号 |
| 2 | `CMakeLists.txt` | 编译芯片列表和编译选项分发逻辑，见下方[两种模式](#编译配置两种模式) | 列表声明追加芯片号和对应 arch 目录；条件分支追加 `elseif` 块，内容与同架构芯片一致 |
| 3 | Tiling 代码 | 含 `tiling` 关键字的文件中 SocVersion / NpuArch 判断 | 同架构自动覆盖；硬编码 SocVersion 比较处追加新芯片号 |
| 4 | `build.sh` | `grep` 基准芯片名所有出现位置（soc 列表、case 分支、路径映射、help 文本等） | 同架构芯片 `\|\|` 归并，共用 arch 目录和 simulator 版本号 |
| 5 | `_def.cpp` | `_def.cpp` 中 `AddConfig` 注册 | 追加一条 `AddConfig`，共用同架构芯片的 config 对象 |
| 6 | Infershape | `infershape` 文件中 `short_soc_version` 字符串比较（大部分算子无此逻辑） | 用 `\|\|` 追加新芯片号 |

> `_def.cpp` 对应的 `config/` 目录由构建系统自动生成，**默认无需手动适配**（仅 JSON 直枚举 dtype 组合时例外）。部分工程通过 `ascendc_config.json` 集中管理编译选项，适配时在 `compute_units` 中追加新芯片号即可，但建议优先使用 CMakeLists.txt 模式 B。

---

### 编译配置两种模式

> 以下为举例，变量名和写法以目标仓库为准。

**模式 A — 列表声明：** 通过 `SUPPORT_COMPUTE_UNIT` / `SUPPORT_TILING_DIR` 一一对应声明芯片和 arch 目录，同架构芯片共用同一 arch 目录。

```cmake
set(SUPPORT_COMPUTE_UNIT "<芯片1>" "<芯片2>")
set(SUPPORT_TILING_DIR "<tiling_dir1>" "<tiling_dir2>")
```

> TILING_DIR 条目数必须**严格等于** COMPUTE_UNIT 条目数（1:1）。

**模式 B — 条件分支：** 通过 `if/elseif/else` 按芯片分发编译选项。host 按 arch 控制编译内容，kernel 只控制编译入口和编译选项。

```cmake
if(<COND> STREQUAL "<芯片1>")
    # ...
elseif(<COND> STREQUAL "<芯片2>")
    # ...同架构芯片与芯片1 一致...
else()
    # ...其他芯片逻辑...
endif()
```

**约束：**
1. 不可丢失 `else()` 分支（原始 `if/else` 扩展后必须为 `if/elseif/else`）
2. 同架构芯片块内容完全一致，同一 if/endif 链内条件不重复
3. 修改后缩进、对齐与文件原有风格一致

---

## 补充说明

部分工程将算子配置集中在公共头文件、全局映射表等处管理。适配完成后，在算子目录外 `grep` 算子名确认是否有遗留的芯片判断或配置需要同步追加。

---

## 常见陷阱

| 陷阱 | 预防 |
|------|------|
| 同架构芯片误改 NpuArch 分支 | 同架构仅追加 SocVersion 等值判断，不动 NpuArch |
| `&&` / `\|\|` 优先级错误 | 必要时加括号 |
| 批量脚本重复执行导致条目加倍 | 执行一次后立即验证，先确认目标是否已存在 |
| CMake `if/else` 改 `if/elseif` 丢失 `else()` | 新增 elseif 后保留原 else() |
| CMake if/elseif 块内容不一致或条件重复 | 同架构芯片块内容一致，同一链内条件去重 |
