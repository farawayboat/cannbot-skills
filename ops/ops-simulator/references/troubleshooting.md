# 问题排查指南

## 常见问题

### Q1: 仿真失败，提示设备设置错误

**原因**：仿真环境仅支持单卡场景，代码中只能设置为 0 卡

**解决方案**：检查代码中的 deviceId 设置，确保为 0

```cpp
int32_t deviceId = 0;  // 必须为 0
CHECK_ACL(aclrtSetDevice(deviceId));
```

---

### Q2: 编译成功但仿真运行报错

**原因**：可能未正确设置 LD_LIBRARY_PATH

**解决方案**：
```bash
export LD_LIBRARY_PATH=$(pwd)/lib:$LD_LIBRARY_PATH
```

---

### Q3: 无法生成性能报告

**原因**：未添加 `--gen-report` 参数

**解决方案**：
```bash
cannsim record ./ascendc_kernels_bbit -s Ascend950 --gen-report
```

---

### Q4: 编译选项错误

**错误信息**：
```
error: unrecognized command line option
```

**解决方案**：
检查编译选项是否正确：
```cmake
target_compile_options(ascendc_kernels_bbit PRIVATE
    -O2 -std=c++17 -D_GLIBCXX_USE_CXX11_ABI=0
)
```

---

### Q5: 改用 RegAPI（VF MicroAPI）优化后编译报错

应用 VECTOR Bound 的 RegAPI 优化（见 [performance-issues-aiv.md](performance-issues-aiv.md) §1.1）后常见。

**错误信息**（例）：
```
no member named 'MicroAPI' in namespace 'AscendC'
unknown type '__local_mem__'
```

**原因**：未包含 reg-compute 头文件，或使用了当前 SDK 不暴露的命名空间别名。`AscendC::Reg::*` 与 `AscendC::MicroAPI::*` 是同一组 VF-safe API 的**版本相关别名**；`__local_mem__` 是 `__ubuf__` 的别名，**只有包含 reg-compute 公共头后才会被定义**。两类报错通常都源于缺少这个 `#include`。

**解决方案**：
1. 确认包含了 reg-compute 头文件（典型路径，以安装的 SDK 为准）：
```cpp
#include "kernel_operator.h"
#include "platform/platform_ascendc.h"
#include "basic_api/reg_compute/kernel_reg_compute_utils.h"   // 提供 AscendC::Reg::*、掩码、LoadDist/StoreDist，以及 __local_mem__ 别名
```
2. 使用当前 SDK 暴露的命名空间（多数为 `AscendC::Reg::*`）；**不要靠猜测**在 `Reg` 与 `MicroAPI`、`__local_mem__` 与 `__ubuf__` 之间切换——以安装的 SDK 头文件或参考实现为准。

---

## 日志分析

### 日志位置

```
build/cannsim_*/cannsim.log
```

### 常用分析命令

```bash
# 查看完整日志
cat cannsim_*/cannsim.log

# 查看错误信息
grep -i "error" cannsim_*/cannsim.log

# 查看警告信息
grep -i "warning" cannsim_*/cannsim.log
```

---

## 权限问题

### 文件权限要求

- 输入文件要求 other 用户不可写
- 高安全场景需确保 group 用户不可写

### 修复权限

```bash
# 移除 other 写权限
chmod o-w input_file.bin

# 移除 group 写权限（高安全场景）
chmod g-w input_file.bin
```

---

## 获取帮助

如果以上方法无法解决问题：

1. 检查 CANN 版本是否支持当前芯片型号
2. 确认系统架构为 X86_64、ARM，不支持其他架构
3. 查看 CANN 官方文档获取最新信息
