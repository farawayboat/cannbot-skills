---
name: ascendc-kernel-project
description: 根据开发需求文档创建 Ascend C 算子工程脚手架。读取需求文档的 YAML 元数据（project_name、ops_name 等），基于模板创建完整的算子工程目录，包括 CMakeLists、main.cpp、kernel 接口文件、golden/compare 脚本等，并自动适配需求特定的参数。创建的工程包含完整的构建配置和测试框架,kernel 实现留空待开发。当用户说"创建算子工程"、"搭建开发环境"、"基于需求文档创建项目"、"初始化算子脚手架"、"新建xxx算子工程"时使用。
---

# Ascend C 算子工程创建 Skill

## 功能说明

本 Skill 用于根据开发需求文档自动创建算子开发的工程脚手架，包括：

- ✅ 工程目录结构（基于模板复制）
- ✅ CMake 构建配置
- ✅ 主程序框架（根据需求自动适配）
- ✅ Kernel 接口文件（实现留空）
- ✅ Golden 数据生成脚本（根据需求实现）
- ✅ 结果比较脚本

## 触发时机

- 用户提供开发需求文档,要求创建算子工程时
- 用户说"创建算子工程"、"搭建开发环境"、"初始化算子项目"时

## 使用方式

```bash
# 直接提供需求文档路径
/ascendc-kernel-project DevelopmentRequirement/basic_matmul.md
```

---

## 工作流程

### 步骤 1：提取元数据并创建工程目录

**操作**：
1. 使用 `extract_metadata.py` 脚本提取需求文档的 YAML 元数据
2. 检查目标目录 `ops/{project_name}` 是否已存在
3. 直接复制 `template/` 目录到 `ops/{project_name}/`
4. 重命名 `kernel_{{OPS_NAME}}.cpp` 为 `kernel_{ops_name}.cpp`
5. 在 `ops/CMakeLists.txt` 中添加 `add_subdirectory({project_name})`

**元数据字段**：

| 字段 | 类型 | 说明 | 示例 |
|------|------|------|------|
| `requirement_name` | string | 需求名称 | `basic_matmul development` |
| `project_name` | string | 工程目录名 | `basic_matmul` |
| `ops_name` | string | 算子名称 | `basic_matmul` |
| `description` | string | 需求描述 | `基于昇腾 tensor api...` |

**命令**：
```bash
# 提取元数据
python3 scripts/extract_metadata.py DevelopmentRequirement/basic_matmul.md

# 复制模板
cp -r template/ ops/{project_name}/

# 重命名 kernel 文件
mv ops/{project_name}/kernel_{{OPS_NAME}}.cpp ops/{project_name}/kernel_{ops_name}.cpp

# 注册到 ops/CMakeLists.txt
echo "add_subdirectory({project_name})" >> ops/CMakeLists.txt
```

**验证点**：
- 元数据提取成功且包含所有必需字段
- 目标目录不存在（避免覆盖）
- 模板文件已复制并重命名

**输出示例**：
```
[1/4] 提取元数据并创建工程 ✓
  - requirement_name: basic_matmul development
  - project_name: basic_matmul
  - ops_name: basic_matmul
  - description: 基于昇腾 tensor api 开发支持不同数据类型的matmul算子
  - 创建目录: ops/basic_matmul/
  - 注册到 ops/CMakeLists.txt
```

---

### 步骤 2：阅读需求文档并修改 C++ 代码

**操作**：
1. **详细阅读需求文档**，重点关注：
   - 算子接口定义（函数签名、参数类型）
   - 输入输出张量数量和形状
   - 算子计算公式

2. **修改 kernel 接口**：
   - 根据 `ops_name` 更新函数名
   - 根据接口定义调整参数列表
   - 保留实现为空（添加 TODO 注释）

3. **修改 main 函数**：
   - 根据输入张量数量加载数据文件
   - 根据接口定义调整参数解析逻辑
   - 更新 kernel launch 调用

**示例（basic_matmul）**：

需求文档说明：
```cpp
// 算子接口
void host_basic_matmul(bfloat16* a, bfloat16* b, bfloat16* c, int64_t m, int64_t n, int64_t k)
```

修改后的代码：

**a) kernel_basic_matmul.cpp**：
```cpp
int basic_matmulKernelLaunch(
    uint8_t* deviceInput0,  // 矩阵 A
    uint8_t* deviceInput1,  // 矩阵 B
    uint8_t* deviceOutput,  // 矩阵 C
    int m, int k, int n,    // m×k × k×n = m×n
    void* stream
) {
    // TODO: 实现算子逻辑
    return 0;
}
```

**b) main.cpp**：
```cpp
// 1. 加载 2 个输入张量
std::vector<float> hostInput0(m * k);  // 矩阵 A
std::vector<float> hostInput1(k * n);  // 矩阵 B
std::vector<float> hostOutput(m * n);  // 矩阵 C

LoadBinFile("input_0.bin", hostInput0, m * k);
LoadBinFile("input_1.bin", hostInput1, k * n);

// 2. 调用 kernel（m, k, n 顺序）
basic_matmulKernelLaunch(
    deviceInput0, deviceInput1, deviceOutput,
    m, k, n, stream
);
```

**验证点**：
- kernel 函数名正确
- 参数顺序和类型符合需求文档
- main 函数加载的输入数量正确
- kernel launch 调用参数正确

**输出示例**：
```
[2/4] 阅读 nd需并修改 C++ 代码 ✓
  - kernel 接口: basic_matmulKernelLaunch(m, k, n)
  - 输入张量: 2 个（A: m×k, B: k×n）
  - 输出张量: 1 个（C: m×n）
  - 参数解析: m k n
```

---

### 步骤 3：实现 golden 并验证

**操作**：
1. **阅读需求文档的算子描述**，理解计算逻辑
2. **实现 golden 计算逻辑**
3. **验证 golden 实现**（使用小规模数据测试）

**示例（basic_matmul）**：

需求文档说明：
```markdown
## 算子原型
实现基本的矩阵计算:
    c = a · b
```

实现 golden.py：
```python
def generate_golden(m, k, n, seed=None, output_dir="."):
    # 生成随机输入
    matrix_a = rng.uniform(-2.0, 2.0, size=(m, k)).astype(np.float32)
    matrix_b = rng.uniform(-2.0, 2.0, size=(k, n)).astype(np.float32)
    
    # 实现 golden 计算（矩阵乘法）
    golden = np.matmul(matrix_a, matrix_b).astype(np.float32)
    
    # 保存文件
    matrix_a.tofile("input_0.bin")
    matrix_b.tofile("input_1.bin")
    golden.tofile("golden.bin")
```

验证：
```bash
cd ops/basic_matmul
python3 scripts/golden.py 4 3 2 --seed 42
```

**常见 golden 实现参考**：
- **Matmul**: `golden = np.matmul(A, B)`
- **Add**: `golden = A + B`
- **ReLU**: `golden = np.maximum(0, A)`
- **Sigmoid**: `golden = 1 / (1 + np.exp(-A))`

**验证点**：
- golden 计算逻辑符合需求文档的算子描述
- 输入输出文件数量正确
- 生成的数据可以正常加载

**输出示例**：
```
[3/4] 实现 golden 并验证 ✓
  - 算子描述: c = a · b（矩阵乘法）
  - golden 实现: np.matmul(matrix_a, matrix_b)
  - 输入文件: input_0.bin, input_1.bin
  - 输出文件: golden.bin
  - 验证: 4×3×2 测试通过
```

---

### 步骤 4：修改 CMake 并编译验证

**操作**：
1. **替换所有占位符**：
   - `{{PROJECT_NAME}}` → `{project_name}`
   - `{{OPS_NAME}}` → `{ops_name}`
   - `{{DESCRIPTION}}` → `{description}`

2. **修改 ops/CMakeLists.txt**：
   - 添加 `add_subdirectory({project_name})`

3. **编译验证**：
   - 从项目根目录运行 CMake
   - 编译新算子
   - 验证可执行文件生成

**命令**：
```bash
# 1. 替换占位符（所有 .cpp, .txt, .py 文件）
cd ops/{project_name}
find . -type f \( -name "*.cpp" -o -name "*.txt" -o -name "*.py" -o -name "*.md" \) \
  -exec sed -i 's/{{PROJECT_NAME}}/{project_name}/g' {} \; \
  -exec sed -i 's/{{OPS_NAME}}/{ops_name}/g' {} \; \
  -exec sed -i 's/{{DESCRIPTION}}/{description}/g' {} \;

# 2. 编译（从项目根目录）
cd ../../
cmake -B build -S .
cmake --build build --target {project_name}

# 3. 验证
./build/ops/{project_name}/{project_name} 4 3 2
```

**预期结果**：
- ✅ CMake 配置成功
- ✅ 项目编译成功（即使 kernel 实现为空）
- ✅ 可执行文件生成

**输出示例**：
```
[4/4] 修改 CMake 并编译验证 ✓
  - 替换占位符: PROJECT_NAME=basic_matmul, OPS_NAME=basic_matmul
  - CMake 配置: 成功
  - 编译: 成功
  - 可执行文件: build/ops/basic_matmul/basic_matmul
```

---

## 完整示例：basic_matmul

**输入**：
```
用户: /ascendc-kernel-project DevelopmentRequirement/basic_matmul.md
```

**执行日志**：
```
[1/4] 提取元数据并创建工程 ✓
  - requirement_name: basic_matmul development
  - project_name: basic_matmul
  - ops_name: basic_matmul
  - description: 基于昇腾 tensor api 开发支持不同数据类型的matmul算子
  - 创建目录: ops/basic_matmul/
  - 注册到 ops/CMakeLists.txt

[2/4] 阅读需求并修改 C++ 代码 ✓
  - kernel 接口: basic_matmulKernelLaunch(m, k, n)
  - 输入张量: 2 个（A: m×k, B: k×n）
  - 输出张量: 1 个（C: m×n）
  - 参数解析: m k n

[3/4] 实现 golden 并验证 ✓
  - 算子描述: c = a · b（矩阵乘法）
  - golden 实现: np.matmul(matrix_a, matrix_b)
  - 输入文件: input_0.bin, input_1.bin
  - 输出文件: golden.bin
  - 验证: 4×3×2 测试通过

[4/4] 修改 CMake 并编译验证 ✓
  - 替换占位符: PROJECT_NAME=basic_matmul, OPS_NAME=basic_matmul
  - CMake 配置: 成功
  - 编译: 成功
  - 可执行文件: build/ops/basic_matmul/basic_matmul

✅ 工程脚手架创建完成！
📁 位置: ops/basic_matmul/
📝 下一步: 
   1. 实现 kernel_basic_matmul.cpp 中的算子逻辑
   2. 运行完整测试验证功能

💡 提示：使用 /ascendc-kernel-develop-workflow 开始 kernel 开发
```

---

## 错误处理

### 1. 元数据缺失
```
❌ 错误：元数据字段缺失
缺少必需字段: project_name
请在文档头部添加完整的 YAML 元数据
```

### 2. 目标目录已存在
```
❌ 错误：目标目录已存在
路径: ops/basic_matmul
为避免覆盖已有工作,请先删除或重命名该目录
命令: rm -rf ops/basic_matmul
```

### 3. 编译失败
```
❌ 编译失败
错误信息: [编译器错误信息]
建议：
1. 检查 kernel 文件语法
2. 检查 main.cpp 中的函数调用
3. 查看 build/CMakeFiles/*.log 获取详细错误
```

---

## 元数据格式规范

### 完整示例

```yaml
---
requirement_name: basic_matmul development
project_name: basic_matmul
ops_name: basic_matmul
description: 基于昇腾 tensor api 开发支持不同数据类型的matmul算子
---
```

### 字段说明

#### 必需字段（共4个）

| 字段 | 类型 | 说明 | 示例 |
|------|------|------|------|
| `requirement_name` | string | 需求名称（用于显示和日志） | `basic_matmul development` |
| `project_name` | string | 工程目录名（在 ops/ 下创建） | `basic_matmul` |
| `ops_name` | string | 算子名称（用于 kernel 函数命名） | `basic_matmul` |
| `description` | string | 需求描述 | `基于昇腾 tensor api...` |

**说明**：
- 元数据仅用于快速获取开发需求的核心信息
- 详细的算子接口、约束、实现方案等需要阅读需求文档正文

---

## 后续开发指导

工程创建完成后，用户需要完成以下开发任务：

### 1. 实现 kernel 代码
编辑 `kernel_{ops_name}.cpp`，实现算子的 NPU 代码：
```cpp
// 参考 AGENTS.md 中的开发规范
// 使用 ascendc-kernel-develop-workflow skill 进行开发
```

### 2. 测试验证
```bash
# 生成测试数据
python3 scripts/golden.py <shape>

# 运行算子（从项目根目录）
./build/ops/{project_name}/{project_name} <shape>

# 比较结果
python3 scripts/compare.py <shape> output.bin golden.bin
```

---

## 与其他 Skill 的协作

- **ascendc-kernel-develop-workflow**: 完成 kernel 代码开发
- **ascendc-api-best-practices**: 查询 API 使用方法
- **ascendc-precision-debug**: 调试精度问题
- **ascendc-runtime-debug**: 调试运行时错误

---

## 注意事项

1. **目录冲突**：如果目标目录已存在,会报错停止
2. **占位符完整替换**：确保所有 `{{PLACEHOLDER}}` 都被替换
3. **kernel 实现留空**：创建的 kernel 文件只包含接口声明
4. **golden 需要手动实现**：golden.py 需要根据需求文档手动实现
5. **编译验证必需**：确保项目可以编译，验证脚手架正确性

---

## 参考

- **模板位置**: `template/`
- **元数据规范**: `references/metadata-schema.md`
- **工作流详细说明**: `references/workflow-detailed.md`
