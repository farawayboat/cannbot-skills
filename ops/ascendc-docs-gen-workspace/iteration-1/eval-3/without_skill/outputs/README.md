# Ascend C 算子模板

## 算子简介

本算子用于 [简要描述算子的功能和应用场景]。

### 算子功能

- 功能点1：描述算子的主要功能
- 功能点2：描述算子的辅助功能
- 功能点3：描述算子的特殊处理（如有）

### 适用场景

- 场景1：适用场景描述
- 场景2：适用场景描述

### 算子规格

| 属性 | 说明 |
|------|------|
| 算子名称 | xxx |
| 算子类型 | Ascend C |
| 输入描述 | 输入张量的维度、类型说明 |
| 输出描述 | 输出张量的维度、类型说明 |
| 属性描述 | 算子属性（可选） |

---

## 环境依赖

### 硬件环境

- Ascend 处理器（具体型号，如 Ascend 310/910）
- 至少 XX GB 显存

### 软件环境

- **CANN 版本**：CANN X.X.X 及以上
- **驱动版本**：驱动版本要求
- **Toolkit**：Ascend C-Toolkit

### 开发环境

- 操作系统：Ubuntu 20.04 / CentOS 7.6 及以上
- 编译器：GCC 9.3.0 及以上
- Python：Python 3.7 及以上（用于编译脚本）

### 依赖库

- acllite（ACL 调用库）
- 其他依赖库（如有）

---

## 使用方法

### 1. 编译算子

```bash
# 进入算子源码目录
cd /path/to/operator

# 执行编译脚本
bash build.sh
```

编译成功后，会在 `out/` 目录下生成 `xxx.ops` 算子包文件。

### 2. 部署算子

```bash
# 将算子包部署到算子库目录
cp out/xxx.ops /usr/local/Ascend/ascend-toolkit/latest/opp/op_impl/built-in/ai_core/<chip_name>/

# 重新加载算子
# 方法一：重启框架服务
# 方法二：执行命令重新加载（根据实际环境）
```

### 3. 调用算子

#### Python 调用示例

```python
import acl

# 初始化 ACL
acl.init()

# 加载模型或准备输入数据
# ... (根据实际情况编写)

# 调用算子（通过 ACL API 或 MindSpore 等框架）
# 示例：通过算子名称调用
# result = acl.op.execute("xxx", input_tensor, output_tensor)

# 释放资源
acl.finalize()
```

#### C++ 调用示例

```cpp
#include "acl/acl.h"
#include <vector>

int main() {
    // 初始化 ACL
    aclInit(nullptr);

    // 准备输入数据
    std::vector<float> input_data = {/* 输入数据 */};

    // 创建 Tensor
    aclTensor* input_tensor = nullptr;
    // ... (创建输入输出 Tensor)

    // 执行算子
    aclError ret = aclopExecute("xxx", &input_tensor, 1, &output_tensor, 1, nullptr, nullptr);

    // 处理输出
    // ... (处理输出数据)

    // 释放资源
    // ... (销毁 Tensor 和相关资源)

    aclFinalize();
    return 0;
}
```

### 4. 验证算子

```bash
# 运行测试脚本
python test_xxx_operator.py
```

---

## 注意事项

### 编译注意事项

1. 确保 CANN 环境和交叉编译工具链已正确配置
2. 编译前检查 `CMakeLists.txt` 中的路径配置是否正确
3. 编译选项需与目标芯片型号匹配

### 运行注意事项

1. **内存限制**：确保设备显存充足，输入数据大小不能超过可用显存
2. **数据类型**：确保输入数据类型与算子支持的数据类型一致（如 float32、int8 等）
3. **数据排布**：注意输入张量的数据排布格式（如 NCHW、NHWC 等）
4. **批量大小**：根据实际硬件资源和算子规格设置合理的批量大小
5. **异步执行**：某些场景下算子为异步执行，需注意同步点

### 常见问题排查

| 问题现象 | 可能原因 | 解决方案 |
|----------|----------|----------|
| 编译失败 | CANN 环境变量未配置 | 检查 CANN 安装路径和环境变量 |
| 运行时崩溃 | 输入数据大小不匹配 | 检查输入 Tensor 维度 |
| 精度不达标 | 计算精度问题 | 检查数据类型和计算逻辑 |
| 性能不佳 | 未启用优化选项 | 检查编译优化选项和运行配置 |

### 安全注意事项

1. 避免输入数据越界
2. 合理处理异常情况
3. 遵循 CANN 开发规范

---

## 目录结构

```
xxx_operator/
├── CMakeLists.txt          # CMake 配置文件
├── build.sh                # 编译脚本
├── src/
│   ├── xxx_kernel.cpp      # 算子核心实现
│   ├── xxx_kernel.h        # 算子头文件
│   └── main.cpp            # 入口文件（可选）
├── inc/
│   └── xxx_operator.h      # 算子公共头文件
├── test/
│   ├── test_xxx_operator.py # Python 测试脚本
│   └── golden/             # 参考输出数据
├── scripts/
│   └── run_test.sh         # 测试运行脚本
└── README.md               # 本文件
```

---

## 参考资料

- [Ascend C 算子开发文档](https://www.hiascend.com/document)
- [CANN 开发指南](https://www.hiascend.com/document)
- [算子迁移指南](https://www.hiascend.com/document)

---

## 版本信息

| 版本 | 日期 | 修改内容 |
|------|------|----------|
| 1.0.0 | 2024-XX-XX | 初始版本 |

---

## 联系方式

如有问题，请通过以下方式联系：
- 邮箱：example@company.com
- GitHub Issue：https://github.com/example/xxx/issues