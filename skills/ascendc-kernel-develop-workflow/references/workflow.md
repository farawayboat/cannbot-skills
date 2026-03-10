# Ascend C 算子开发详细工作流程

本文档详细说明 Ascend C 算子开发的完整工作流程。

---

## 阶段 -1：环境准备（必须）

### 目的
确保开发环境正确配置，避免后续编译/运行问题。

### 环境变量检查

**必须检查的环境变量**：

| 环境变量 | 用途 | 验证方法 |
|---------|------|---------|
| `ASCEND_HOME_PATH` | CANN 安装路径（✅ 官方示例使用） | `echo $ASCEND_HOME_PATH` |
| `ASCEND_OPP_PATH` | OPP 路径 | `echo $ASCEND_OPP_PATH` |

**常见错误**：
- ❌ 使用 `ASCEND_HOME`（部分文档使用，但官方示例用 `ASCEND_HOME_PATH`）
- ✅ 参考 `asc-devkit/examples` 中的 CMakeLists.txt

**验证脚本**：
\`\`\`bash
# 检查关键环境变量
echo "ASCEND_HOME_PATH: $ASCEND_HOME_PATH"
echo "ASCEND_OPP_PATH: $ASCEND_OPP_PATH"

# 验证 CANN 安装
ls $ASCEND_HOME_PATH/bin/bisheng  # 编译器
ls $ASCEND_HOME_PATH/lib64/cmake  # CMake 配置
\`\`\`

### 参考官方示例原则

**核心原则**：遇到配置/环境问题时，先查阅 `asc-devkit/examples` 中的官方示例

**示例**：
\`\`\`bash
# 查看官方 CMakeLists 如何配置
cat asc-devkit/examples/02_features/09_unalign/abs_unpad/CMakeLists.txt

# 关键行：
# find_package(ASC REQUIRED HINTS $ENV{ASCEND_HOME_PATH}/lib64/cmake)
# project(kernel_samples LANGUAGES ASC CXX)
# target_compile_options(demo PRIVATE $<$<COMPILE_LANGUAGE:ASC>:--npu-arch=dav-2201>)
\`\`\`

### 准出条件
- [ ] `ASCEND_HOME_PATH` 环境变量已设置
- [ ] CANN 工具链可用（bisheng 编译器存在）
- [ ] asc-devkit 目录存在

---

## 阶段 0：模式选择

### 目的
根据是否需要"开发优化"，自动选择合适的工作流模式。

### 模式对比

| 模式 | 默认选择 | 触发条件 | 流程 |
|-----|---------|---------|------|
| **快速模式** | ✓ 默认 | 不包含"开发优化" | 直接开发 |
| **标准模式** | - | 包含"开发优化" | 需求检查 → Plan → 开发 |

### 判断逻辑

```
1. 默认推荐「快速模式」

2. 检查用户需求是否包含"开发优化"四个字

3. 如果包含 → 推荐切换到「标准模式」
   - 流程：需求检查 → Plan 模式 → 开发实现 → 测试验证

4. 如果不包含 → 保持「快速模式」推荐
   - 流程：开发实现 → 测试验证

5. 使用 AskUserQuestion 工具让用户确认
```

### 确认方式

不包含"开发优化"（默认情况）：
```python
AskUserQuestion(
    questions=[
        {
            "question": "推荐使用【快速模式】。是否确认？",
            "header": "模式确认",
            "options": [
                {"label": "确认（推荐）", "description": "使用快速模式：直接开发，跳过需求检查和 Plan"},
                {"label": "切换到标准模式", "description": "完整流程：需求检查 + Plan 制定"}
            ],
            "multiSelect": False
        }
    ]
)
```

包含"开发优化"时：
```python
AskUserQuestion(
    questions=[
        {
            "question": "检测到您提到"开发优化"，推荐切换到【标准模式】。是否确认？",
            "header": "模式确认",
            "options": [
                {"label": "切换到标准模式（推荐）", "description": "完整流程：需求检查 + Plan 制定"},
                {"label": "保持快速模式", "description": "直接开发，跳过需求检查和 Plan"}
            ],
            "multiSelect": False
        }
    ]
)
```

### 分支逻辑
- 用户确认推荐 → 进入对应模式流程
- 用户切换模式 → 进入另一种模式流程

---

## 工作流程概览

```
┌─────────────┐    ┌─────────────┐
│ 用户需求    │ -> │ 模式选择    │
└─────────────┘    └─────────────┘
                         │
          ┌──────────────┴──────────────┐
          │                             │
    含"开发优化"                   不含"开发优化"
          │                             │
      标准模式                        快速模式
          │                             │
          ▼                             │
┌─────────────┐                 ┌─────────────┐
│ 需求检查    │                 │ (跳过)       │
└─────────────┘                 └─────────────┘
          │                             │
          ▼                             │
┌─────────────┐                 ┌─────────────┐
│ 环境准备    │ ───────────────▶│ 开发实现    │
└─────────────┘                 └─────────────┘
          │                             │
          ▼                             ▼
┌─────────────┐                 ┌─────────────┐
│ Plan 模式   │                 │ 测试验证    │
└─────────────┘                 └─────────────┘
          │
          ▼
┌─────────────┐
│ 计划确认    │
└─────────────┘
          │
          ▼
┌─────────────┐
│ 开发实现    │
└─────────────┘
          │
          ▼
┌─────────────┐
│ 测试验证    │
└─────────────┘
```

---

## 阶段一：需求充分性检查

### 目的
确保收集到足够的开发信息，避免中途返工。

**适用模式**：标准模式（快速模式跳过此阶段）

### 必需信息清单

| 信息项 | 说明 | 示例 |
|--------|------|------|
| **算子名称** | 算子的标准名称 | `Sin`、`CustomAdd` |
| **数学公式** | 算子的数学定义 | `y = sin(x)` |
| **输入规格** | 输入张量的 shape、dtype | `shape=[1024], dtype=float16` |
| **输出规格** | 输出张量的 shape、dtype | `shape=[1024], dtype=float16` |
| **支持数据类型** | 支持的 dtype 列表 | `float16, float32` |
| **精度要求** | 计算精度标准 | `误差 < 1e-5` |
| **服务器类型** | 目标部署服务器 | `A3` |

### Interview 模式

**触发条件**：缺少上述任一必需信息

**执行方式**：
使用 `AskUserQuestion` 工具，一次提问 1-3 个相关联的问题。

**提问模板示例**：
```python
AskUserQuestion(
    questions=[
        {
            "question": "算子需要支持哪些数据类型？",
            "header": "数据类型",
            "options": [
                {"label": "float16", "description": "16位浮点，内存占用小"},
                {"label": "float32", "description": "32位浮点，精度高"},
                {"label": "两者都支持", "description": "同时支持 float16 和 float32"}
            ],
            "multiSelect": True
        }
    ]
)
```

---

## 阶段二：环境准备

### 目的
确保开发环境就绪，避免开发过程中发现环境缺失。

### 检查步骤

#### 1. 检查 asc-devkit 是否存在

```bash
# 检查命令
[ -d "asc-devkit" ] && echo "存在" || echo "不存在"
```

**如果不存在**：
```bash
git clone https://gitcode.com/cann/asc-devkit
```

#### 2. 验证克隆成功

```bash
# 验证关键目录存在
ls asc-devkit/docs/api/context/    # 应有约 1022 个 API 文档
ls asc-devkit/examples/            # 应有示例代码
```

#### 3. 确保 docs 目录存在

```bash
mkdir -p docs
```

### 执行检查命令

```bash
# 一键环境检查和准备
if [ ! -d "asc-devkit" ]; then
    echo "asc-devkit 不存在，开始克隆..."
    git clone https://gitcode.com/cann/asc-devkit
    echo "克隆完成"
else
    echo "asc-devkit 已存在"
fi

mkdir -p docs
echo "环境准备完成"
```

**重要**：环境准备未完成前，不得进入 Plan 模式或开始编码。

---

## 阶段三：Plan 模式

### 适用模式
**标准模式**：必须执行此阶段
**快速模式**：跳过此阶段

### Plan 内容结构

```markdown
# {算子名称} 开发计划

## 1. 算子设计方案

### 1.1 数学公式
[公式描述]

### 1.2 API 映射
公式 → API 的映射关系

### 1.3 数据流
输入 → 处理 → 输出的数据流向

### 1.4 内存管理
- Global Memory → Local Memory 搬运策略
- Local Memory 分配方案

## 2. NPU 优化方案

### 2.1 SIMD
- 使用哪些矢量 API
- 数据处理宽度

### 2.2 Tiling
- Tiling 策略
- Block 大小选择

### 2.3 双缓冲
- 是否使用双缓冲
- 缓冲区大小

### 2.4 流水线
- 数据搬运与计算重叠策略

## 3. 开发步骤

| 步骤 | 任务 | 验证方法 |
|------|------|----------|
| 1 | 创建算子目录 | 目录存在 |
| 2 | 编写 kernel 代码 | 编译通过 |
| 3 | 编写 Tiling 代码 | 编译通过 |
| 4 | 构建测试 | 运行成功 |
| 5 | 性能验证 | 符合要求 |
```

### 保存位置

```
docs/{算子名称}.md
```

### 用户确认

计划保存后，必须等待用户确认后再开始开发实现。

---

## 阶段四：开发实现

### 开发原则

1. **遇问题先探索 asc-devkit，不简化代码**
    - 搜索相关实现
    - 综合审视代码，查阅官方示例
    - 定位问题点后修复
    - 禁止：凭直觉实现、遇到错误就推翻重写

2. **充分了解后再决策**
   - 查阅资料、搜索代码、理解原理
   - 不要轻易下结论

3. **持续探索更优方案**
   - 方案走通后，继续搜索是否有更优实现

4. **环境兼容性验证**
   - 确认 API 适用于 A3 服务器，CANN 8.5.0

### 开发顺序

**核心原则：并行分支 + 逐步增强**

#### 基础开发流程

```
1. 创建算子目录结构
2. 编写 Tiling 代码
3. 【并行】编写各分支 kernel 代码（P0 优先）
4. 编写 CMakeLists.txt
5. 编写测试代码
```

**详细开发策略和步骤**请参考 [design-template.md](design-template.md#4-实施计划)。

---

## 阶段五：测试验证

### 测试类型

| 测试类型 | 说明 | 命令 |
|---------|------|------|
| 编译测试 | 代码编译通过 | `cmake && make` |
| 单元测试 | 基本功能正确 | `pytest` 或自定义测试 |
| 性能测试 | 性能符合要求 | 性能测试脚本 |
| 精度测试 | 精度符合要求 | 精度验证脚本 |

### 测试执行

```bash
# 直接在宿主机执行
cd docs/{算子名称} && \
mkdir -p build && cd build && \
cmake .. && make -j && \
./test_{算子名称}
```

---

## 常见问题处理

### 问题：API 找不到

**处理流程**：
```
1. 搜索 asc-devkit/docs/api/
   └─ 找到 → 查阅文档使用
   └─ 找不到 → 下一步
2. 搜索 asc-devkit/examples/
   └─ 找到 → 参考示例实现
   └─ 找不到 → 下一步
3. 搜索 asc-devkit/impl/
   └─ 找到 → 参考实现代码
   └─ 找不到 → 下一步
4. 使用 ascendc-docs-search 技能查询在线文档
```

### 问题：编译错误

**处理流程**：
```
1. 仔细阅读错误信息
2. 搜索类似错误的处理
3. 查阅 API 文档的 Restriction 章节
4. 检查数据类型和对齐要求
```

### 问题：运行时错误

**处理流程**：
```
1. 使用 printf 调试（参考 asc-devkit/examples/01_utilities/00_printf/）
2. 检查数据搬运是否正确
3. 检查内存分配是否足够
4. 检查 API 调用顺序
```

---

## 相关资源

- [需求检查清单](requirements-checklist.md)
- [Plan 模式详细规范](plan-mode.md)
