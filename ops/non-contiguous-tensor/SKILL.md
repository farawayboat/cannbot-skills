---
name: non-contiguous-tensor
description: 非连续Tensor用例生成技能。必须先使用ascendc-st-design技能生成基础用例，然后从CSV中提取view_shape生成非连续场景的Tensor用例。支持transpose、broadcast、slice、asstrided四种场景，输出storage_shape、offsets、strides等参数。当需要以下任务时使用：(1) 生成非连续Tensor测试用例；(2) 构造transpose/broadcast/slice/asstrided场景；(3) 获取Tensor的storage_shape、offsets、strides参数。
---

# 非连续 Tensor 用例生成

本技能用于生成各种非连续 Tensor 场景的测试用例，配合 aclnn 接口用例生成非连续 Tensor 测试场景。

## ⚠️ 重要前提

**本技能依赖 ascendc-st-design 技能生成的基础用例，不能独立使用。必须先使用 ascendc-st-design 技能生成基础用例后，才能使用本技能。**

## 核心工作流程

### 步骤1：生成基础 aclnn 接口用例【必须】

**必须先使用 `ascendc-st-design` 技能生成 aclnn 接口的基础连续 Tensor 用例。**

```
使用 ascendc-st-design 技能生成基础用例
基础用例中包含 tensor_view_shape 参数
```

**注意**：如果已有基础用例，可以跳过此步骤。

### 步骤2：读取 CSV 中的 tensor_view_shape【必须】

**必须从基础用例 CSV 文件中提取 view_shape，不能手动指定。**

```
CSV 文件位置：用例目录下的 test_data.csv
关键字段：tensor_view_shape（如 [2,3]、[4,5,6] 等）
```

### 步骤3：生成非连续 Tensor 参数

根据从 CSV 中提取的 view_shape 生成四种场景的非连续 Tensor 参数：
- `tensor_storage_shapes`：存储形状
- `tensor_view_offsets`：偏移量
- `tensor_view_strides`：步长

### 步骤4：生成新用例

将非连续 Tensor 参数注入基础用例，生成新的非连续 Tensor 测试用例。

## 非连续 Tensor 场景

### A. Transpose 场景

**原理**：构造存储形状为 view_shape 转置的 Tensor，然后进行转置操作。

**示例**：生成 view_shape=[2,3] 的非连续 Tensor
```python
# 1. 构造 storage_shape=[3,2] 的连续 Tensor
storage_tensor = torch.randn(3, 2)

# 2. 转置得到 view_shape=[2,3] 的非连续 Tensor
non_contiguous_tensor = storage_tensor.transpose(0, 1)

# 3. 提取参数
storage_shape = list(storage_tensor.shape)  # [3, 2]
offsets = non_contiguous_tensor.storage_offset()  # 0
strides = list(non_contiguous_tensor.stride())  # [1, 2]
```

**特点**：
- storage_shape 与 view_shape 维度顺序相反
- strides 不满足连续条件

### B. Broadcast 场景

**原理**：使用 torch.as_strided 方法，强制 stride 参数为 [0]*len(view_shape)。

**示例**：生成 view_shape=[2,3] 的广播非连续 Tensor
```python
# 1. 构造单个元素作为存储
storage_tensor = torch.randn(1)

# 2. 使用 as_strided 构造广播 Tensor
non_contiguous_tensor = torch.as_strided(
    storage_tensor, 
    size=[2, 3], 
    stride=[0, 0]
)

# 3. 提取参数
storage_shape = [1]
offsets = 0
strides = [0, 0]
```

**特点**：
- strides 全为 0
- 所有元素指向同一存储位置

### C. Slice 场景

**原理**：通过切片操作生成非连续 Tensor，覆盖不同的起始点和步长组合。

**场景覆盖**：

| 起始点 | 步长 | 示例 | 连续性 |
|-------|------|------|--------|
| 0 | 1 | `a[0:6:1]` | 连续（需保留） |
| 0 | 2 | `a[0:6:2]` | 非连续 |
| 非0 | 1 | `a[2:8:1]` | 连续（需保留） |
| 非0 | 2 | `a[2:8:2]` | 非连续 |

**示例**：生成 view_shape=[3] 的切片非连续 Tensor
```python
# 1. 构造足够大的 storage_tensor
storage_tensor = torch.randn(10)

# 2. 切片生成非连续 Tensor（步长=2）
non_contiguous_tensor = storage_tensor[0:6:2]  # view_shape=[3]

# 3. 提取参数
storage_shape = [10]
offsets = 0
strides = [2]
```

**重要说明**：
- 步长为 1 时生成的是连续 Tensor，但这也是有效场景，不判断为失败
- 起始点为 0 和非 0 都需要覆盖
- 步长为 1 和非 1 都需要覆盖

### D. AsStrided 场景

**原理**：使用 torch.as_strided 方法随机构造指定 view_shape 的非连续 Tensor。

**示例**：生成 view_shape=[2,3] 的 as_strided 非连续 Tensor
```python
# 1. 构造足够大的存储空间
storage_tensor = torch.randn(20)

# 2. 使用 as_strided 构造非连续 Tensor
non_contiguous_tensor = torch.as_strided(
    storage_tensor,
    size=[2, 3],
    stride=[5, 2]  # 随机选择合理 stride
)

# 3. 提取参数
storage_shape = [20]
offsets = 0
strides = [5, 2]
```

**特点**：
- strides 随机生成但需满足合理性约束
- 可生成各种复杂的非连续模式

## 使用脚本工具

### generate_non_contiguous_tensor.py

**功能**：根据 view_shape 生成四种场景的非连续 Tensor 参数

**⚠️ 重要**：脚本必须使用 `--csv` 参数从基础用例 CSV 文件读取 view_shape，不建议直接使用 `--view-shape` 参数。

#### 推荐用法：从 CSV 文件批量生成

```bash
# 从 ascendc-st-design 生成的基础用例 CSV 文件读取，生成非连续Tensor用例CSV

# 模式1：输入和输出都使用非连续Tensor（默认）
python scripts/generate_non_contiguous_tensor.py \
    --csv inputs/{operator_name}/tests/st/testcases/{operator_name}_L0_test_cases.csv \
    --operator-name {operator_name} \
    --mode input_output \
    --output-dir result/

# 模式2：仅输入使用非连续Tensor，输出保持连续
python scripts/generate_non_contiguous_tensor.py \
    --csv inputs/{operator_name}/tests/st/testcases/{operator_name}_L0_test_cases.csv \
    --operator-name {operator_name} \
    --mode input_only \
    --output-dir result/
```

**输出文件**：
- 默认输出：`{operator_name}_non_contiguous_test_cases.csv`
- 所有场景统一命名，不区分mode、tensor_index、specified_scene
- 可通过`--output`参数自定义输出路径

#### 指定场景用法

```bash
# 仅生成 transpose 场景用例
python scripts/generate_non_contiguous_tensor.py \
    --csv inputs/aclnnAdd/tests/st/testcases/aclnnAdd_L0_test_cases.csv \
    --operator-name aclnnAdd \
    --output result/aclnnAdd_transpose_test_cases.csv

# 仅生成 slice 场景用例
python scripts/generate_non_contiguous_tensor.py \
    --csv inputs/aclnnAdd/tests/st/testcases/aclnnAdd_L0_test_cases.csv \
    --operator-name aclnnAdd \
    --output result/aclnnAdd_slice_test_cases.csv
```

#### 指定tensor使用特定场景

```bash
# 指定第2个tensor（索引1）使用slice_s0_step2场景
python scripts/generate_non_contiguous_tensor.py \
    --csv inputs/aclnnAdd/tests/st/testcases/aclnnAdd_L0_test_cases.csv \
    --operator-name aclnnAdd \
    --tensor-index 1 \
    --specified-scene slice_s0_step2 \
    --output result/aclnnAdd_tensor1_slice_test_cases.csv

# 指定第1个tensor（索引0）使用transpose场景
python scripts/generate_non_contiguous_tensor.py \
    --csv inputs/aclnnAdd/tests/st/testcases/aclnnAdd_L0_test_cases.csv \
    --operator-name aclnnAdd \
    --tensor-index 0 \
    --specified-scene transpose \
    --output result/aclnnAdd_tensor0_transpose_test_cases.csv

# 指定输出tensor使用broadcast场景（配合input_only模式）
python scripts/generate_non_contiguous_tensor.py \
    --csv inputs/aclnnAdd/tests/st/testcases/aclnnAdd_L0_test_cases.csv \
    --operator-name aclnnAdd \
    --mode input_output \
    --tensor-index 2 \
    --specified-scene broadcast \
    --output result/aclnnAdd_output_broadcast_test_cases.csv
```

**参数说明**：
- `--csv`：**【必填】** 基础用例CSV文件路径（来自 ascendc-st-design 生成的 L0/L1/L2 测试用例）
- `--operator-name`：**【必填】** 算子名称
- `--tensor-config-file`：**【可选】** Tensor场景配置文件（JSON格式）
  - 支持细粒度配置每个tensor的场景参数
  - 配置优先级最高，优先于`--tensor-index`和`--specified-scene`
  - 支持自定义transpose_axes、slice参数、storage_shape、strides
  - 详细配置格式见下文"配置文件使用"章节
- `--md-file`：**【可选】** 接口文档MD文件路径（用于预查非连续Tensor支持情况）
  - 不指定时自动查找：`inputs/{operator_name}/docs/{operator_name}.md`
  - 从文档中读取"非连续Tensor"列，判断每个tensor是否支持非连续
  - 支持：√（支持）、×（不支持）、-（不适用，scalar参数）
- `--skip-support-check`：**【可选】** 跳过预查，默认所有tensor都支持非连续
- `--mode`：**【可选】** 生成模式（默认input_output）
  - `input_output`：输入和输出都使用非连续Tensor
  - `input_only`：仅输入使用非连续Tensor，输出保持连续
- `--tensor-index`：**【可选】** 指定tensor索引（例如：1表示第2个tensor使用指定场景）
  - 需配合`--specified-scene`使用
  - 索引从0开始：0=第1个tensor，1=第2个tensor，2=第3个tensor...
  - 注意：如果同时使用`--tensor-config-file`，此参数将被忽略
- `--specified-scene`：**【可选】** 指定场景（需配合`--tensor-index`使用）
  - `transpose`：转置场景
  - `broadcast`：广播场景
  - `slice_s0_step1`：slice场景（起始点0，步长1）
  - `slice_s0_step2`：slice场景（起始点0，步长2）
  - `slice_s2_step1`：slice场景（起始点2，步长1）
  - `slice_s2_step2`：slice场景（起始点2，步长2）
  - `asstrided`：自定义步长场景
  - 注意：如果同时使用`--tensor-config-file`，此参数将被忽略
- `--output`：输出CSV文件路径（可选，默认输出到output-dir）
- `--output-dir`：输出目录（默认result）

**输入输出判断**：
- 根据`output_tensor_indexes`字段判断哪些tensor是输出
- 例如：`output_tensor_indexes=(2,)` 表示索引2的tensor是输出，其他是输入
- 输入tensor：索引0、1的tensor（应用非连续场景）
- 输出tensor：索引2的tensor（根据mode决定是否非连续）

**预查非连续Tensor支持情况**：

脚本会自动从接口文档MD文件中预查每个tensor是否支持非连续Tensor，采用**保守策略（默认不支持）**：

1. **预查机制**：
   - 读取MD文件中的参数表格
   - 解析"非连续Tensor"列（最后一列）
   - 识别标记：`√`（支持）、`×`（不支持）、`-`（不适用，scalar参数）
   - **重要**：只有明确标记`√`的tensor才支持非连续

2. **默认策略**：
   
   **保守策略（默认，推荐）**：
   - **找不到接口文档**：默认所有tensor不支持非连续
   - **文档中未明确描述**：默认所有tensor不支持非连续
   - **"非连续Tensor"列无内容**：默认不支持非连续
   
   这是**保守策略**，确保安全性：只有接口文档明确声明支持，才会生成非连续用例。
   
   **激进策略（需手动启用）**：
   - 使用 `--skip-support-check` 参数
   - 默认所有tensor支持非连续
   - 适用于测试阶段或明确知道接口支持的场景

3. **四种处理场景**：

   **场景1：部分输入不支持非连续**
   ```
   预查接口文档: inputs/aclnnXXX/docs/aclnnXXX.md
   非连续Tensor支持情况:
     - tensor0: [N] 不支持
     - tensor1: [Y] 支持
     - tensor2: [Y] 支持
   以下输入tensor不支持非连续:
     - tensor0 (第1个参数)
   这些tensor将使用连续参数（不生成非连续场景）
   
   生成 2 条非连续Tensor用例
   支持非连续的输入tensor数量: 2/3
   ```
   - 显示警告信息
   - 不支持非连续的tensor使用连续参数
   - 支持非连续的tensor正常生成非连续用例
   - 继续生成用例

   **场景2：所有输入都不支持非连续**
   ```
   ============================================================
   错误: 该接口的所有输入tensor都不支持非连续Tensor
   ============================================================
   接口名称: aclnnNoNonContiguous
   不支持非连续的输入tensor: ['tensor0', 'tensor1']
   建议: 该接口无需生成非连续用例，或检查接口文档是否有误
   ============================================================
   ```
   - 显示错误提示
   - 退出脚本，不生成用例
   - 建议：该接口无需生成非连续用例

   **场景3：未找到接口文档或未明确描述**
   ```
   警告: 未找到接口文档
   默认策略: 所有tensor不支持非连续
   建议: 使用 --md-file 参数指定接口文档路径，或使用 --skip-support-check 跳过检查
   ```
   - 显示警告信息
   - 默认所有tensor不支持非连续
   - **不生成非连续用例**（除非使用--skip-support-check）

**场景4：指定tensor不支持非连续**
   ```
   错误: tensor0 不支持非连续Tensor
   无法为该tensor生成指定的非连续场景: transpose
   建议: 选择其他支持非连续的tensor，或使用连续参数
   ```
   - 当使用`--tensor-index`指定tensor且该tensor不支持非连续时
   - 显示错误提示
   - 退出脚本，不生成用例

4. **两种策略对比**：

| 策略 | 参数 | 默认值 | 适用场景 | 安全性 |
|------|------|--------|---------|--------|
| **保守策略** | 无需参数 | 不支持 | 生产环境、正式测试 | ✓ 高 |
| **激进策略** | `--skip-support-check` | 支持 | 开发测试、明确知道支持 | ⚠ 低 |

**推荐使用保守策略**，确保生成的用例符合接口实际支持情况。

5. **预查参数**：
   - `--md-file`：手动指定接口文档路径
     ```bash
     python scripts/generate_non_contiguous_tensor.py \
         --csv test_cases.csv \
         --operator-name aclnnXXX \
         --md-file inputs/aclnnXXX/docs/aclnnXXX.md \
         --mode input_only
     ```
   - 不指定时自动查找标准路径：`inputs/{operator_name}/docs/{operator_name}.md`
   
   - `--skip-support-check`：跳过预查，使用激进策略（默认支持）
     ```bash
     # 使用激进策略（默认支持非连续）
     python scripts/generate_non_contiguous_tensor.py \
         --csv test_cases.csv \
         --operator-name aclnnXXX \
         --skip-support-check \
         --mode input_only
     ```
   
   - 无参数（默认）：使用保守策略（默认不支持）
     ```bash
     # 使用保守策略（默认不支持非连续）
     python scripts/generate_non_contiguous_tensor.py \
         --csv test_cases.csv \
         --operator-name aclnnXXX \
         --mode input_only
     ```
   - 当使用`--tensor-index`指定tensor且该tensor不支持非连续时
   - 显示错误提示
   - 退出脚本，不生成用例

4. **两种策略对比**：

| 策略 | 参数 | 默认值 | 适用场景 | 安全性 |
|------|------|--------|---------|--------|
| **保守策略** | 无需参数 | 不支持 | 生产环境、正式测试 | ✓ 高 |
| **激进策略** | `--skip-support-check` | 支持 | 开发测试、明确知道支持 | ⚠ 低 |

**推荐使用保守策略**，确保生成的用例符合接口实际支持情况。

5. **预查参数**：

3. **预查参数**：
   - `--md-file`：手动指定接口文档路径
     ```bash
     python scripts/generate_non_contiguous_tensor.py \
         --csv test_cases.csv \
         --operator-name aclnnXXX \
         --md-file inputs/aclnnXXX/docs/aclnnXXX.md \
         --mode input_only
     ```
   - 不指定时自动查找标准路径：`inputs/{operator_name}/docs/{operator_name}.md`
   
   - `--skip-support-check`：跳过预查，默认所有tensor都支持非连续
     ```bash
     python scripts/generate_non_contiguous_tensor.py \
         --csv test_cases.csv \
         --operator-name aclnnXXX \
         --skip-support-check \
         --mode input_only
     ```

**配置文件使用**：

使用`--tensor-config-file`参数可以细粒度配置每个tensor的场景参数，支持自定义transpose_axes、slice参数、storage_shape、strides等。

1. **配置文件格式**：

   JSON格式配置文件示例：
   ```json
   {
     "tensor_configs": [
       {
         "tensor_index": 0,
         "scene": "transpose",
         "transpose_axes": [0, 2],
         "storage_shape": [10, 20, 30]
       },
       {
         "tensor_index": 1,
         "scene": "slice",
         "slice_axis": 0,
         "slice_start": 2,
         "slice_step": 3,
         "storage_shape": [100]
       },
       {
         "tensor_index": 2,
         "scene": "asstrided",
         "storage_shape": [50, 60],
         "strides": [5, 2]
       },
       {
         "tensor_index": 3,
         "scene": "broadcast",
         "storage_shape": [1]
       }
     ]
   }
   ```

2. **场景配置参数详解**：

**transpose场景**：
- `transpose_axes`: 指定转置的轴，支持以下格式：
  - `[0, 2]`: 转置第0轴和第2轴（互换位置）
  - `"last_two"`: 自动转置最后两根轴（适用于多维tensor）
  - `[0, 1, 2, 3]`: 全反转（所有轴互换）
  - 不指定：默认全转置（所有轴反转）
- `storage_shape`: 自定义storage_shape（可选）

**重要说明（transpose场景维度要求）**：
- transpose场景要求tensor维度必须>=2
- **随机生成时**：如果tensor维度<2，自动fallback到asstrided场景
- **配置指定时**：如果tensor维度<2，该基础用例会被**自动跳过**，不生成非连续用例
- 输出统计会显示跳过的用例数量

**slice场景**：
- `slice_axis`: 切分的轴（默认0）
  - 注意：slice_axis必须在view_shape维度范围内（0 <= slice_axis < len(view_shape))
  - 如果slice_axis超出范围，该基础用例会被**跳过**，不生成非连续用例
  - 示例：view_shape=[2,3,4,5], slice_axis=2 表示在第2轴切片
- `slice_start`: 起始点（默认随机）
  - 示例：slice_start=2表示从storage的第2个元素开始
- `slice_step`: 步长（默认随机）
  - 示例：slice_step=3表示每隔3个元素取一个
  - 注意：step>1才会生成非连续tensor
- `storage_shape`: 自定义storage_shape（可选）
  - 需要足够大：至少为 slice_start + view_size * slice_step

**重要说明**：
- 如果配置文件中的场景参数不满足条件（如slice_axis超出维度范围），该基础用例会被**自动跳过**
- 输出统计会显示跳过的用例数量
- 只生成满足配置条件的基础用例的非连续版本

   **asstrided场景**：
   - `storage_shape`: 自定义storage_shape（可选）
     - 不指定：自动生成足够大的storage
   - `strides`: 自定义strides（可选）
     - 不指定：自动生成合理的strides
     - 指定后：需确保兼容性（max_index不超过storage_size）

   **broadcast场景**：
   - `storage_shape`: 自定义storage_shape（可选，默认[1]）
     - 注意：strides始终为[0, 0, ...]（所有元素指向同一位置）

3. **使用示例**：

   ```bash
   # 使用配置文件生成用例（配置文件可放在任意临时位置）
   python scripts/generate_non_contiguous_tensor.py \
       --csv inputs/aclnnBatchNorm/tests/st/testcases/aclnnBatchNorm_l0_test_cases.csv \
       --operator-name aclnnBatchNorm \
       --tensor-config-file /tmp/tensor_config.json \
       --mode input_only \
       --output-dir inputs/aclnnBatchNorm/tests/st/testcases
   
   # 注意：配置文件是临时文件，建议放在/tmp或其他临时目录
   # testcases目录下只应包含CSV测试用例文件，不应放置配置文件
   ```

   **配置文件位置建议**：
   - 配置文件是临时性的输入参数，不应放在testcases输出目录
   - 建议位置：`/tmp/`、`temp/`、或任意临时目录
   - testcases目录只存放：基础用例CSV + 非连续用例CSV

4. **配置优先级**：

   配置文件参数优先级最高，覆盖以下参数：
   - 如果使用`--tensor-config-file`，`--tensor-index`和`--specified-scene`参数将被忽略
   - 配置文件中的tensor配置会应用到每个基础用例
   - 未配置的tensor使用随机场景生成

5. **典型配置场景**：

   **场景1：确保特定tensor非连续**
   ```json
   {
     "tensor_configs": [
       {
         "tensor_index": 1,
         "scene": "asstrided",
         "storage_shape": [100],
         "strides": [3]
       }
     ]
   }
   ```
   - tensor1使用stride=3，确保非连续（跳步访问）
   - 其他tensor随机生成场景

   **场景2：控制transpose转置轴**
   ```json
   {
     "tensor_configs": [
       {
         "tensor_index": 0,
         "scene": "transpose",
         "transpose_axes": [0, 2]
       }
     ]
   }
   ```
   - tensor0仅转置第0轴和第2轴，其他轴保持不变
   - 适用于部分维度需要保持连续的场景

   **场景3：自定义slice切分**
   ```json
   {
     "tensor_configs": [
       {
         "tensor_index": 1,
         "scene": "slice",
         "slice_start": 5,
         "slice_step": 4,
         "storage_shape": [200]
       }
     ]
   }
   ```
   - tensor1从第5个元素开始，每隔4个元素取一个
   - 手动指定storage_shape为200，确保足够大

   **场景4：多tensor细粒度配置**
   ```json
   {
     "tensor_configs": [
       {
         "tensor_index": 0,
         "scene": "transpose",
         "transpose_axes": [0, 1]
       },
       {
         "tensor_index": 1,
         "scene": "asstrided",
         "strides": [2]
       },
       {
         "tensor_index": 2,
         "scene": "broadcast"
       }
     ]
   }
   ```
   - tensor0: transpose全转置
   - tensor1: stride=2非连续
   - tensor2: broadcast场景（所有元素相同）
   - 其他tensor: 随机场景

**指定场景的限制**：
- `slice`场景仅支持1维tensor，多维tensor会fallback到`asstrided`
- 其他场景支持任意维度tensor

### 输出格式

生成的 CSV 文件格式，与基础用例CSV格式兼容：

**CSV字段列表**：
- `testcase_name`：测试用例名称（基于基础用例名+非连续场景）
- `api_name`：算子接口名称
- `tensor_view_shapes`：张量视图形状（从基础用例继承）
- `tensor_dtypes`：张量数据类型（从基础用例继承）
- `scalar_dtypes`：标量数据类型（从基础用例继承）
- `tensor_stroage_shapes`：张量存储形状（非连续参数）
- `tensor_view_offsets`：张量偏移量（非连续参数）
- `tensor_view_strides`：张量步长（非连续参数）
- `attributes`：属性参数（从基础用例继承）
- `output_tensor_indexes`：输出张量索引（从基础用例继承）
- 其他字段（precision_tolerances、absolute_precision等）

**CSV示例（input_only模式）**：
```csv
testcase_name,api_name,tensor_view_shapes,tensor_dtypes,scalar_dtypes,tensor_stroage_shapes,tensor_view_offsets,tensor_view_strides,attributes,output_tensor_indexes,...
aclnnAdd_L0_Scalar_non_contiguous_mixed_input_only_001,aclnnAdd,"(((),),(1,1,1,2,6,),(1,1,1,2,6,),)","('float16','float16','float32',)","('uint64',)","((14,),(2,6,3,1,1,),(1,1,1,2,6,),)","(0,0,0,)","((2,),(75,53,48,16,2,),(12,12,12,6,1,),)","{""alpha"": 0}","(2,)",...
```

**CSV示例（input_output模式）**：
```csv
testcase_name,api_name,tensor_view_shapes,tensor_dtypes,scalar_dtypes,tensor_stroage_shapes,tensor_view_offsets,tensor_view_strides,attributes,output_tensor_indexes,...
aclnnAdd_L0_Scalar_non_contiguous_mixed_001,aclnnAdd,"(((),),(1,1,1,2,6,),(1,1,1,2,6,),)","('float16','float16','float32',)","('uint64',)","((14,),(6,2,1,1,1,),(5,3,1,1,1,),)","(0,0,0,)","((2,),(1,1,1,1,2,),(39,28,25,8,1,),)","{""alpha"": 0}","(2,)",...
```

**关键说明**：
- `tensor_view_offsets`：tuple格式，每个tensor一个offset值
  - 一个输入：(0,)
  - 两个输入：(x,x,)
  - 三个输入：(0,0,0,)
- `output_tensor_indexes=(2,)`：表示索引2的tensor是输出
- **input_only模式**：输出tensor的storage_shape=view_shape，strides连续
- **input_output模式**：输出tensor也可以是非连续场景

**用例生成规则**：
- 每个基础用例生成1条非连续用例
- **输入tensor**：独立选择非连续场景（可以是不同场景）
- **输出tensor**：根据mode决定
  - `input_output模式`：输出tensor也独立选择非连续场景
  - `input_only模式`：输出tensor保持连续（storage_shape=view_shape, offset=0, strides连续）
- 场景类型：transpose、broadcast、slice（4种）、asstrided
- slice场景包括：slice_s0_step1、slice_s0_step2、slice_s2_step1、slice_s2_step2
- testcase_name格式：`{原始用例名}_non_contiguous_{场景名}`
  - 原始用例名完整保留（包括编号）
  - 场景名简化：slice、transpose、broadcast、asstrided、mixed、continuous
  - 不添加_input_only、_configured、tensor{index}等额外字段
  - 示例：
    - `aclnnAdds_L0_001` → `aclnnAdds_L0_001_non_contiguous_slice`
    - `aclnnAdds_L0_002` → `aclnnAdds_L0_002_non_contiguous_transpose`
    - `aclnnAdds_L0_003` → `aclnnAdds_L0_003_non_contiguous_mixed`
- 继承基础用例的所有参数，仅修改非连续相关字段

**输出统计**：
- 生成的非连续用例数 ≤ 基础用例数（不满足配置条件的用例会被跳过）
- 输出统计会显示跳过的用例数量
- 两种模式生成不同数量的非连续tensor覆盖

## 参考文件

### 技能文档

- **[non-contiguous-scenarios.md](references/non-contiguous-scenarios.md)** - 非连续 Tensor 场景详细说明
- **[tensor_config_example.json](references/tensor_config_example.json)** - Tensor场景配置文件示例（JSON格式）

### 自动化工具

- **[scripts/generate_non_contiguous_tensor.py](scripts/generate_non_contiguous_tensor.py)** - 非连续 Tensor 参数生成脚本