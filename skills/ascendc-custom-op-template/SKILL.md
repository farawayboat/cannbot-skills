---
name: ascendc-custom-op-template
description: |
  完整自定义算子工程模板。提供工程结构、代码模板、UT/ST、多芯片架构示例参考。
  触发条件：用户明确提及"自定义算子工程样例"、"自定义算子工程模板"或者直接使用本skill名称
---

# Ascend C 自定义算子增强

知识库类技能，为算子开发者提供高级开发技术和完整示例参考。

## 核心能力

- **完整示例参考** - 提供完整的、独立自包含的 AddExample 算子实现（ascend910b/ascend910_93/ascend950等多芯片架构支持、UT/ST完整测试用例）
- **高级开发技巧** - Tiling模板编程、多架构隔离
- **开发指南精要** - 从基础到进阶的开发流程和最佳实践

## 使用场景

| 场景 | 推荐资源 |
|------|----------|
| 首次开发算子 | `references/basic-guide.md` + `references/add_example/` |
| 实现复杂算子 | `references/advanced-guide.md` |
| 多架构适配 | `references/advanced-guide.md` → 代际隔离章节 |
| Tiling模板编程 | `references/advanced-guide.md` → Tiling模板编程章节 |
| 编译部署 | `references/build-deploy-guide.md` |
| 编写UT测试 | `references/basic-guide.md` → UT验证章节 |
| 编写ST测试 | `references/st-test-guide.md` + `references/add_example/tests/st/` |
| 查阅完整代码 | `references/add_example/` |

## 资源导航

### references/add_example/

完整的 AddExample 算子实现，包含：

```
add_example/
├── build.sh            # 构建脚本
├── CMakeLists.txt      # CMake配置
├── op_host/            # Host侧实现
│   ├── add_example_def.cpp       # 算子定义
│   ├── add_example_infershape.cpp # Shape推导
│   ├── arch32/                    # Ascend910B Tiling
│   └── arch35/                    # Ascend950 Tiling
├── op_kernel/          # Kernel侧实现
│   ├── add_example_arch32.cpp    # Ascend910B Kernel
│   ├── add_example_arch35.cpp    # Ascend950 Kernel
│   ├── arch32/                    # Ascend910B 实现头文件
│   └── arch35/                    # Ascend950 实现头文件
├── op_graph/           # 图模式适配
└── tests/              # UT/ST测试
    ├── ut/             # 单元测试
    └── st/             # 系统测试
```

### references/basic-guide.md

基础开发指南精要：
- 工程创建与目录结构
- 算子定义（OpDef）
- Tiling实现基础
- Kernel实现基础
- 编译部署流程
- UT验证方法

### references/advanced-guide.md

高级开发指南精要：
- 核心概念与术语表
- 算子原型高级配置
- Tiling模板编程
- 多硬件平台差异化注册
- 代际隔离（arch32/arch35）
- 图模式适配
- aclnn接口配置
- 常见问题与约束条件

### references/build-deploy-guide.md

编译部署指南，包含：
- build.sh 脚本使用
- CMakeLists.txt 配置
- 构建产物说明
- 安装/卸载/升级流程
- 常见问题

### references/st-test-guide.md

ST 测试开发指南，包含：
- 目录结构规范
- 完整代码模板（基于 add_example 样例）
- Mock/Real 模式切换
- CPU Golden 实现
- 精度比对函数
- 开发流程与完成标准

### references/aclnn-programming-paradigm.template

ACLNN 接口编程范式（精简版），包含：
- 两段式接口标准模板
- GetWorkspaceSize 实现模板
- 参数检查模板
- 常见计算流程（二元运算、规约运算、单目运算、转换运算）
- 常用工具速查（Executor操作、L0算子、检查宏、数据类型）
- 平台适配与性能优化要点

## 快速参考

### 算子开发流程

```
算子设计 → 算子定义 → Tiling实现 → Kernel实现 → 测试验证 → 编译部署
```

### 关键交付件

| 阶段 | 交付件 | 位置 |
|------|--------|------|
| 算子定义 | `{op}_def.cpp` | `op_host/` |
| Tiling | `{op}_tiling.cpp` | `op_host/arch{32,35}/` |
| TilingData | `{op}_tiling_data.h` | `op_kernel/arch{32,35}/` |
| TilingKey | `{op}_tiling_key.h` | `op_kernel/arch{32,35}/` |
| Kernel | `{op}.cpp` / `{op}_apt.cpp` | `op_kernel/` |
| 图模式 | `{op}_proto.h` | `op_graph/` |
| UT测试 | `test_{op}_*.cpp` | `tests/ut/` |

### 芯片架构映射
参见skill：`ascendc-npu-arch`

### 核函数参数顺序（固定）

```c++
__global__ __aicore__ void {op_name}(
    GM_ADDR input1,   // 输入参数
    GM_ADDR input2,
    GM_ADDR output,   // 输出参数
    GM_ADDR workspace, // workspace（固定）
    GM_ADDR tiling     // tiling（固定）
)
```

## 相关技能

- `ascendc-tiling-design` - Tiling 设计指南
- `ascendc-api-best-practices` - API使用最佳实践
- `ascendc-npu-arch` - NPU架构知识
