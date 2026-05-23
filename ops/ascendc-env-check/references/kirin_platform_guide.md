# Kirin 平台开发指南

Kirin 系列芯片（KirinX90、Kirin9030）是华为端侧 AI 处理器，用于手机、平板等设备。其开发环境与服务器版 CANN 有显著差异，本文档聚焦**环境检查与环境安装**层面。

## 平台概述

| 平台 | 适用设备 | 开发环境 | cmake 语言 |
|------|---------|---------|-----------|
| KirinX90 | 鸿蒙设备 | `cann-mobile` | `CCE` |
| Kirin9030 | 鸿蒙设备 | `cann-mobile` | `CCE` |
| Ascend910/920/950 | 服务器 | 标准 CANN | `ASC` |

## 关键差异（决定该装哪种 CANN）

### 1. CANN 版本差异

**核心问题**：标准服务器版 CANN **不含** Kirin simulator 库。

```
# 使用标准版编译 Kirin 算子时的错误
ld.lld: error: unable to find library -lruntime_camodel
```

**解决方案**：必须使用 `mobile-station` 版 CANN。

| CANN 版本 | Kirin simulator | ccec 编译器 | 适用平台 |
|----------|----------------|------------|---------|
| `cann-8.5.0`（标准版） | ✗ 不含 | ✓ 有 | Ascend310/910/950 |
| `cann-9.0.0`（标准版） | ✗ 不含 | ✓ 有 | Ascend310/910/950 |
| `cann-mobile` | ✓ 含 | ✓ 有（符号链接） | KirinX90/Kirin9030 |

### 2. 编译器差异

| 项目 | Kirin 平台 | 服务器平台 |
|------|-----------|-----------|
| 编译器 | `ccec`（符号链接到 bisheng） | `bisheng` |
| 系统依赖 | 需 `libtinfo5` | 无特殊系统依赖 |


### 3. simulator 路径差异

```bash
# Kirin simulator 库位置
$ASCEND_HOME_PATH/x86_64-linux/simulator/Kirin9030/lib/
├── libascendcl.so
├── libmodel_itf.so
├── libpem_davinci.so
└── libruntime_camodel.so  # Kirin 专用
```

判定「平台可运行」= 上述 `libruntime_camodel.so` 文件存在（服务器版 CANN 虽有同名目录但 lib 为空，因此用文件判定而非目录判定）。

## 安装 mobile-station CANN

### 下载

```bash
# 官方下载地址（约 1.1GB）
wget https://kiri-obs.obs.cn-north-4.myhuaweicloud.com/Cann%20Large%20Model%20Foundation%208.5.0.alpha005/Ascend-cann-toolkit_8.5.0_linux-x86_64-mobile-station.run
```

### 安装

```bash
# 添加执行权限
chmod +x Ascend-cann-toolkit_8.5.0_linux-x86_64-mobile-station.run

# 安装到独立目录（建议，避免与标准版冲突）
# 注意：使用 yes | 自动接受 EULA，或手动输入 yes 确认
yes | ./Ascend-cann-toolkit_8.5.0_linux-x86_64-mobile-station.run --install --force --install-path=$HOME/Ascend/cann-mobile

# 目录结构（两级目录）
~/Ascend/cann-mobile/
├── ascend-toolkit/latest/
└── cann-8.5.0/  # 实际使用此目录
```

### 系统依赖

```bash
# Ubuntu 22.04：安装 libtinfo5（ccec 编译器依赖）
sudo apt-get install libtinfo5

# 如果 apt 找不到，尝试：
sudo apt-get install libncurses5
```

### 环境配置

```bash
# 配置 CANN 环境变量（注意路径，深入到内层 cann-X.Y.Z）
source ~/Ascend/cann-mobile/cann-8.5.0/set_env.sh

# 验证
echo $ASCEND_HOME_PATH  # 应输出 /home/xxx/Ascend/cann-mobile/cann-8.5.0

# 验证 ccec 编译器（符号链接）
ls -la $ASCEND_HOME_PATH/x86_64-linux/bin/ccec
# 输出：ccec -> ../../tools/bisheng_compiler/bin/ccec
```

## ccec 编译器说明（环境层）

`ccec` 是符号链接，实际指向 `bisheng`：

**搜索 ccec 时注意**：
- `find -type f` 会漏掉符号链接
- 正确搜索：`find -name "ccec" \( -type f -o -type l \)` 或 `find -name "bisheng" -type f`

## 架构参数说明（环境层信息）

| SOC_VERSION | 架构参数 | 架构代号 |
|-------------|---------|---------|
| KirinX90 | `--cce-aicore-arch=dav-l300` | dav-l300 |
| Kirin9030 | `--cce-aicore-arch=dav-l311` | dav-l311 |

## 多版本共存

```bash
# 目录结构建议
~/Ascend/
├── cann/              # 标准服务器版（符号链接）
├── cann-8.5.0/        # 标准版 8.5.0
├── cann-9.0.0/        # 标准版 9.0.0
└── cann-mobile/ # mobile-station 版（Kirin）
    ├── ascend-toolkit/
    └── cann-8.5.0/    # 实际使用路径

# 切换环境
# Kirin 开发
source ~/Ascend/cann-mobile/cann-8.5.0/set_env.sh

# 服务器开发
source ~/Ascend/cann-9.0.0/set_env.sh
```

## 开发环境要求

| 项目 | 要求 |
|------|------|
| 操作系统 | Ubuntu 22.04+（glibc 2.34+） |
| Python | ≥ 3.7.0 |
| GCC | ≥ 7.3.0 |
| CMake | ≥ 3.16.0 |
| libtinfo5 | ccec 编译器依赖 |

## 环境层常见问题

### 1. cmake 找不到 ccec

**症状**：
```
CMake Error: No CMAKE_CCE_COMPILER could be found.
```

**原因**：`ASCEND_HOME_PATH` 未设置或路径错误（常见为未深入到两级目录的内层）

**解决**：
```bash
# 正确路径（注意两级目录）
source ~/Ascend/cann-mobile/cann-8.5.0/set_env.sh

# 验证
echo $ASCEND_HOME_PATH
# 应输出：/home/xxx/Ascend/cann-mobile/cann-8.5.0
```

### 2. 链接失败 `unable to find library -lruntime_camodel`

**症状**：
```
ld.lld: error: unable to find library -lruntime_camodel
```

**原因**：使用了标准版 CANN（不含 simulator 库），或 `LD_LIBRARY_PATH` 未配置 Kirin simulator lib 路径。

**解决**：
```bash
# 方案 1：切换到 mobile-station CANN
source ~/Ascend/cann-mobile/cann-8.5.0/set_env.sh

# 方案 2：手动配置 LD_LIBRARY_PATH
export LD_LIBRARY_PATH=$ASCEND_HOME_PATH/x86_64-linux/simulator/Kirin9030/lib:$LD_LIBRARY_PATH
```

### 3. 运行时库加载失败 `libascend_hal.so`

**症状**：
```
error while loading shared libraries: libascend_hal.so
```

**原因**：CANN 库路径不完整。

**解决**：重新 `source set_env.sh`，必要时显式追加 `lib64`：
```bash
export LD_LIBRARY_PATH=$ASCEND_HOME_PATH/lib64:$LD_LIBRARY_PATH
```

### 4. libtinfo 缺失

**症状**：
```
error while loading shared libraries: libtinfo.so.5
```

**解决**：
```bash
sudo apt-get install libtinfo5
```

### 5. simulator lib 目录为空

**症状**：`$ASCEND_HOME_PATH/x86_64-linux/simulator/Kirin9030/lib/` 目录存在但无文件。

**原因**：
- 当前是服务器版 CANN（虽有 Kirin 目录但内容为空，这是新版服务器 CANN 的设计）
- 或 mobile-station 包安装不完整

**解决**：
1. 先用 `check_env.sh` 第 5 步确认 `CANN 类型: mobile-station`
2. 如显示 `server`，需要切换到 mobile-station CANN
3. 如显示 `mobile-station` 仍为空，重新下载安装完整 mobile-station 包

## 参考资料

- [cann-recipes-harmony-infer](https://gitcode.com/HarmonyOS_Samples/cann-recipes-harmony-infer) - 鸿蒙端侧推理实践（含完整工程样例）
- [quick_install.md](https://gitcode.com/HarmonyOS_Samples/cann-recipes-harmony-infer/blob/master/docs/quick_install.md) - 环境安装指南
- [ascendc_develop_guide.md](https://gitcode.com/HarmonyOS_Samples/cann-recipes-harmony-infer/blob/master/docs/ascendc_develop_guide.md) - Ascend C 开发指南
