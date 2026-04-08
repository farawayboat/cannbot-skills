<!-- @file: ops_math_build_guide.md
     @topic: build, compile, package, ops-math, soc, ascend_home_path
     @agents: debugger
     @platform: ascend910b -->
# ops-math 仓编译指南 (Ascend910B)

<!-- @keywords: ASCEND_HOME_PATH, CANN, 环境变量, ascend-toolkit, INCLUDE_PATH, lib64, compiler -->
## 1. 前置条件

### 1.1 CANN 环境

编译前必须设置 `ASCEND_HOME_PATH` 环境变量，指向 CANN 工具包安装目录。

```bash
# 方式一：临时设置（推荐，不污染全局环境）
export ASCEND_HOME_PATH=/path/to/your/cann-x.x.x

# 方式二：写入 .bashrc 持久化
echo 'export ASCEND_HOME_PATH=/path/to/your/cann-x.x.x' >> ~/.bashrc
source ~/.bashrc
```

**如果未设置 `ASCEND_HOME_PATH`**，CMake 会按以下顺序自动查找：

| 优先级 | 用户类型 | 查找路径 |
|--------|---------|---------|
| 1 | root | `/usr/local/Ascend/ascend-toolkit/latest` |
| 2 | root | `/usr/local/Ascend/latest` |
| 3 | 非 root | `$HOME/Ascend/ascend-toolkit/latest` |
| 4 | 非 root | `$HOME/Ascend/latest` |

> 强烈建议显式设置 `ASCEND_HOME_PATH`，避免因默认路径不存在或版本不一致导致编译失败。

### 1.2 环境变量传递链

设置 `ASCEND_HOME_PATH` 后，`build.sh` 会自动派生以下路径（无需手动设置）：

```
ASCEND_HOME_PATH
+-- include/                 -> INCLUDE_PATH（头文件搜索路径）
|   +-- aclnn/               -> ACLNN_INCLUDE_PATH
+-- compiler/include/        -> COMPILER_INCLUDE_PATH
+-- lib64/                   -> EAGER_LIBRARY_PATH, GRAPH_LIBRARY_PATH
+-- opp/built-in/op_proto/inc/ -> INC_INCLUDE_PATH（通过 ASCEND_OPP_PATH 派生）
```

### 1.3 目录结构概览

```
ops-math/
+-- build.sh              # 主编译脚本（入口）
+-- CMakeLists.txt         # 顶层 CMake
+-- cmake/                 # CMake 模块
|   +-- dependencies.cmake # CANN 依赖查找
|   +-- variables.cmake    # 变量定义、安装路径
|   +-- func.cmake         # 核心宏（add_all_modules_sources 等）
|   +-- opbuild.cmake      # aclnn 接口自动生成
|   +-- package.cmake      # .run 打包
|   +-- ...
+-- math/                  # 数学算子（~215 个）
+-- conversion/            # 转换算子
+-- random/                # 随机算子
+-- common/                # 公共代码
+-- experimental/          # 实验性算子
+-- examples/              # 示例算子
+-- third_party/           # 第三方依赖
+-- build/                 # CMake 构建中间产物（自动生成）
+-- build_out/             # 最终 .run 安装包（自动生成）
```

---

<!-- @keywords: build.sh, --pkg, --soc, --ops, -j16, 编译, 单个算子, 多个算子 -->
## 2. 基本编译命令

所有编译命令都在 `ops-math/` 根目录下执行。

### 2.1 编译单个算子（最常用）

```bash
cd /path/to/ops-math
ASCEND_HOME_PATH=/path/to/cann bash build.sh --pkg --soc=ascend910b --ops=abs -j16
```

参数说明：
- `--pkg`：构建完整安装包（含 kernel 二进制），最终输出 `.run` 文件
- `--soc=ascend910b`：指定目标 SoC 平台（ascend910b 是默认值）
- `--ops=abs`：只编译 `abs` 算子（按算子目录名，snake_case）
- `-j16`：使用 16 线程并行编译（超过 CPU 核数时自动调整）

### 2.2 编译多个算子

```bash
ASCEND_HOME_PATH=/path/to/cann bash build.sh --pkg --soc=ascend910b --ops=add,sub,mul -j16
```

多个算子名用英文逗号分隔，不要有空格。

### 2.3 编译全部算子

```bash
ASCEND_HOME_PATH=/path/to/cann bash build.sh --pkg --soc=ascend910b -j16
```

不指定 `--ops` 则编译所有算子。注意全量编译耗时较长。

---

<!-- @keywords: ascend910b, membase, pipeline, SUPPORT_COMPUTE_UNIT, SUPPORT_TILING_DIR -->
## 3. SoC 平台信息

本指南针对 **ascend910b** 平台：

| SoC | 编程范式 | Kernel 风格 | 说明 |
|-----|---------|------------|------|
| `ascend910b` | membase | `<op>.cpp` + `pipeline/` | membase API 风格 |

默认 SoC（不指定 `--soc` 时）：**ascend910b**

### 代码目录映射

以 `abs` 算子为例，ascend910b 使用的文件：

```
math/abs/
+-- op_host/
|   +-- pipeline/            <- ascend910b 的 Tiling 代码
|       +-- abs_tiling_pipeline.cpp
|       +-- abs_tiling_pipeline.h
+-- op_kernel/
|   +-- abs.cpp              <- ascend910b 的 Kernel 入口（membase）
+-- CMakeLists.txt
```

算子 `CMakeLists.txt` 中声明支持的 SoC 和对应 Tiling 目录：

```cmake
set(SUPPORT_COMPUTE_UNIT "ascend910b")
set(SUPPORT_TILING_DIR   "pipeline")
```

> **重要**：`--soc` 指定的平台必须在算子 `CMakeLists.txt` 的 `SUPPORT_COMPUTE_UNIT` 列表中，否则该算子会被跳过。同时，`op_host/<op>_def.cpp` 中的 `AddConfig()` 也必须包含对应 SoC。

---

<!-- @keywords: --pkg, --ophost, --opkernel, -u, --run_example, ccec, build_binary, build_package, .run -->
## 4. 编译模式详解

### 4.1 `--pkg`（完整打包模式）

```bash
bash build.sh --pkg --soc=ascend910b --ops=abs -j16
```

执行流程：
1. **cmake_init** -- 配置 CMake，检查 CANN 依赖
2. **build_binary** -- 用 `ccec` 编译器编译 Kernel 二进制（`.o` 文件）
3. **build_package** -- 用 CPack 打包为 `.run` 自解压安装包

输出：`build_out/` 目录下生成 `.run` 文件，例如：
```
build_out/cann-ops-math-custom-linux.aarch64.run
```

### 4.2 `--ophost`（仅编译 Host 库）

```bash
bash build.sh --ophost -j16
```

只编译 Tiling + InferShape 逻辑，生成 `libophost_math.so`。不编译 Kernel 二进制，不打包。适合快速验证 Host 侧代码。

> 注意：`--ophost` 不能与 `--ops` 同时使用。

### 4.3 `--opkernel`（仅编译 Kernel 二进制）

```bash
bash build.sh --opkernel --soc=ascend910b --ops=abs -j16
```

只编译指定算子的 Kernel 二进制，不打包。适合快速验证 Kernel 侧代码。

### 4.4 `-u`（编译并运行单元测试）

```bash
bash build.sh -u --ophost --soc=ascend910b --ops=abs
```

编译后运行 UT 目标（`ophost_test`, `opapi_test` 等）。

### 4.5 `--run_example`（编译并运行示例）

```bash
# 内置模式（不需要安装包）
bash build.sh --run_example abs eager

# 自定义包模式（需要先安装 .run 包）
bash build.sh --run_example abs eager cust --vendor_name=custom
```

参数格式：`--run_example <op_name> <mode> [pkg_mode] [--vendor_name=<name>]`
- `mode`：`eager`（Eager 模式）或 `graph`（Graph 模式）
- `pkg_mode`：`cust` 表示使用自定义安装包中的库

---

<!-- @keywords: --vendor_name, --build-type, --experimental, --dump_cce, --tiling_key, --make_clean, Debug -->
## 5. 高级编译选项

### 5.1 `--vendor_name`（自定义包名）

```bash
bash build.sh --pkg --soc=ascend910b --vendor_name=customize -j16
```

打包时的 vendor 名称，影响安装路径。默认为 `custom`。

安装后的目录结构：`$ASCEND_HOME_PATH/opp/vendors/<vendor_name>_math/`

### 5.2 `--build-type`（构建类型）

```bash
bash build.sh --pkg --soc=ascend910b --ops=abs --build-type=Debug
```

支持 `Release`（默认）和 `Debug`。Debug 模式会保留调试符号，方便排查问题。

### 5.3 `--experimental`（实验性算子）

```bash
bash build.sh --pkg --experimental --soc=ascend910b --ops=my_experimental_op -j16
```

编译 `experimental/` 目录下的算子。

### 5.4 `--dump_cce`（导出编译中间文件）

```bash
bash build.sh --pkg --soc=ascend910b --ops=abs --dump_cce
```

保留 Kernel 编译的中间产物，用于分析编译器行为。

### 5.5 `--tiling_key`（指定 Tiling Key）

```bash
bash build.sh --pkg --soc=ascend910b --ops=abs --tiling_key=101,102
```

只编译指定 Tiling Key 对应的 Kernel 变体。必须与 `--ops` 同时使用，且只能指定单个算子。

### 5.6 `-O`（优化级别）

```bash
bash build.sh --pkg --soc=ascend910b -j16 -O3
```

传递给编译器的优化级别。

### 5.7 `--make_clean`（清理构建产物）

```bash
bash build.sh --make_clean
```

清除 `build/` 和 `build_out/` 目录下所有中间产物。

---

<!-- @keywords: .run, --install, --install-path, vendors, op_api, op_impl, libcust_opapi.so, 安装 -->
## 6. 安装 .run 包

编译生成的 `.run` 文件是一个自解压安装包。

### 6.1 安装到 CANN 环境

```bash
# 安装（需要对 CANN 目录有写权限）
bash build_out/cann-ops-math-custom-linux.aarch64.run --install

# 指定安装路径（覆盖默认路径）
bash build_out/cann-ops-math-custom-linux.aarch64.run --install-path=/path/to/cann
```

### 6.2 安装后的目录结构

安装到 `$ASCEND_HOME_PATH/opp/vendors/<vendor_name>_math/` 下：

```
opp/vendors/custom_math/
+-- op_api/
|   +-- include/              # aclnn_*.h 头文件
|   +-- lib/                  # libcust_opapi.so
+-- op_impl/ai_core/tbe/
|   +-- config/               # aic-ascend910b-ops-info.ini（算子注册信息）
|   +-- kernel/               # 编译好的 Kernel 二进制（.o 文件）
|   +-- op_tiling/            # liboptiling.so（Tiling 库）
|   +-- custom_math_impl/
|       +-- ascendc/          # Kernel 源文件（.cpp）
+-- op_proto/
|   +-- inc/                  # proto 头文件
|   +-- lib/                  # libcust_opsproto_rt2.0.so
+-- version.info
```

---

<!-- @keywords: 初次编译, 快速验证, 重新编译, Debug模式, 清理, 常见场景 -->
## 7. 常见场景速查

### 场景 1：新开发了一个算子，做初次编译验证

```bash
export ASCEND_HOME_PATH=/path/to/cann
cd /path/to/ops-math
bash build.sh --pkg --soc=ascend910b --ops=my_new_op -j16
ls -la build_out/*.run
```

### 场景 2：修改了 Tiling 代码，快速验证 Host 侧编译

```bash
export ASCEND_HOME_PATH=/path/to/cann
bash build.sh -u --ophost --soc=ascend910b --ops=my_op
```

### 场景 3：只重新编译 Kernel，不重新打包

```bash
export ASCEND_HOME_PATH=/path/to/cann
bash build.sh --opkernel --soc=ascend910b --ops=my_op -j16
```

### 场景 4：编译后安装并运行示例

```bash
export ASCEND_HOME_PATH=/path/to/cann

# 第 1 步：编译打包
bash build.sh --pkg --soc=ascend910b --ops=abs -j16

# 第 2 步：安装
bash build_out/*.run --install

# 第 3 步：运行示例
bash build.sh --run_example abs eager cust --vendor_name=custom
```

### 场景 5：Debug 模式排查编译问题

```bash
export ASCEND_HOME_PATH=/path/to/cann
bash build.sh --pkg --soc=ascend910b --ops=my_op --build-type=Debug -j16
```

### 场景 6：清理后重新编译

```bash
bash build.sh --make_clean
export ASCEND_HOME_PATH=/path/to/cann
bash build.sh --pkg --soc=ascend910b --ops=my_op -j16
```

---

<!-- @keywords: 找不到头文件, FATAL_ERROR, 算子未编译, ccec报错, .run不生效, 常见问题, FAQ -->
## 8. 常见问题

### Q1：编译报找不到 CANN 头文件或库

**原因**：`ASCEND_HOME_PATH` 未设置或指向错误路径。

**排查**：
```bash
echo $ASCEND_HOME_PATH
ls $ASCEND_HOME_PATH/include/
ls $ASCEND_HOME_PATH/lib64/
ls $ASCEND_HOME_PATH/compiler/include/
```

### Q2：`--ops=xxx` 编译报 `FATAL_ERROR` 找不到算子

**原因**：算子目录名与 `--ops` 参数不匹配。`--ops` 使用 snake_case 目录名（即 `math/<op_name>/` 中的 `<op_name>`）。

**排查**：
```bash
ls math/ | grep -i xxx
ls conversion/ | grep -i xxx
```

### Q3：指定了 `--soc=ascend910b` 但算子没有被编译

**原因**：该算子的 `CMakeLists.txt` 中 `SUPPORT_COMPUTE_UNIT` 不包含 `ascend910b`。

**排查**：
```bash
grep SUPPORT_COMPUTE_UNIT math/xxx/CMakeLists.txt
```

### Q4：Kernel 编译失败（ccec 报错）

**常见原因**：
- Kernel 代码使用了目标 SoC 不支持的 API
- `_def.cpp` 中的 `AddConfig` 与 `CMakeLists.txt` 中的 `SUPPORT_COMPUTE_UNIT` 不一致
- ascend910b kernel 文件（`<op>.cpp`）使用了 ascend950 专用的 API（如 regbase MicroAPI）

### Q5：`.run` 包安装后算子不生效

**排查**：
```bash
ls $ASCEND_HOME_PATH/opp/vendors/
cat $ASCEND_HOME_PATH/opp/vendors/custom_math/op_impl/ai_core/tbe/config/aic-ascend910b-ops-info.ini | grep xxx
```

---

<!-- @keywords: 速查表, 命令, build.sh, --pkg, --ophost, --opkernel, -u, --make_clean -->
## 9. 一行命令速查表

| 用途 | 命令 |
|------|------|
| 编译单个算子 | `ASCEND_HOME_PATH=/path/to/cann bash build.sh --pkg --soc=ascend910b --ops=<op> -j16` |
| 编译多个算子 | `ASCEND_HOME_PATH=/path/to/cann bash build.sh --pkg --soc=ascend910b --ops=op1,op2,op3 -j16` |
| 编译全部算子 | `ASCEND_HOME_PATH=/path/to/cann bash build.sh --pkg --soc=ascend910b -j16` |
| 只编译 Host 库 | `ASCEND_HOME_PATH=/path/to/cann bash build.sh --ophost -j16` |
| 只编译 Kernel 二进制 | `ASCEND_HOME_PATH=/path/to/cann bash build.sh --opkernel --soc=ascend910b --ops=<op> -j16` |
| 编译并运行 UT | `ASCEND_HOME_PATH=/path/to/cann bash build.sh -u --ophost --soc=ascend910b --ops=<op>` |
| Debug 构建 | `ASCEND_HOME_PATH=/path/to/cann bash build.sh --pkg --soc=ascend910b --ops=<op> --build-type=Debug -j16` |
| 清理构建产物 | `bash build.sh --make_clean` |
| 安装 .run 包 | `bash build_out/*.run --install` |
