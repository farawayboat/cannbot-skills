#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Kernel 直调工程初始化脚本

用法:
    python3 init_project.py --name <project_name> --operator <operator_name> [options]

示例:
    python3 init_project.py --name my_add --operator add
    python3 init_project.py --name my_mul --operator mul --dtype half
"""

import argparse
import os
import shutil
from pathlib import Path


# 数据类型映射
DTYPE_MAP = {
    "float": {"numpy": "np.float32", "cpp": "float", "ascendc": "float"},
    "half": {"numpy": "np.float16", "cpp": "half", "ascendc": "half"},
    "int32": {"numpy": "np.int32", "cpp": "int32_t", "ascendc": "int32_t"},
}


def create_project(name, operator, dtype="float", num_blocks=8, tile_length=4096):
    """
    创建 Kernel 直调工程项目
    
    Args:
        name: 项目名称
        operator: 算子名称
        dtype: 数据类型
        num_blocks: 使用的 Core 数量
        tile_length: 单次搬运的数据长度
    """
    # 获取模板目录
    script_dir = Path(__file__).parent.parent
    template_dir = script_dir / "templates"
    
    # 创建项目目录
    project_dir = Path(name)
    if project_dir.exists():
        print(f"Error: Directory '{name}' already exists")
        return False
    
    project_dir.mkdir()
    (project_dir / "scripts").mkdir()
    (project_dir / "input").mkdir()
    (project_dir / "output").mkdir()
    
    print(f"Creating project: {name}")
    print(f"Operator: {operator}")
    print(f"Data type: {dtype}")
    
    # 获取数据类型信息
    dtype_info = DTYPE_MAP.get(dtype, DTYPE_MAP["float"])
    
    # 生成替换字典
    replacements = {
        "{operator_name}": operator,
        "{OperatorClass}": operator.capitalize(),
        "{kernel_name}": f"{operator}_custom",
        "{operator_description}": f"{operator.upper()} operator kernel launch example",
        "{data_type}": dtype_info["ascendc"],
        "{cpp_data_type}": dtype_info["cpp"],
        "{numpy_dtype}": dtype_info["numpy"],
        "{num_blocks}": str(num_blocks),
        "{tile_length}": str(tile_length),
        "{data_length}": f"{tile_length} * 9 * {num_blocks}",
        "{elements_per_core}": f"{tile_length} * 9",
    }
    
    # 1. 复制 data_utils.h
    shutil.copy(template_dir / "data_utils.h", project_dir / "data_utils.h")
    print(f"  Created: data_utils.h")
    
    # 2. 生成 CMakeLists.txt
    cmake_template = (template_dir / "CMakeLists.txt.template").read_text()
    cmake_content = cmake_template.format(**replacements)
    (project_dir / "CMakeLists.txt").write_text(cmake_content)
    print(f"  Created: CMakeLists.txt")
    
    # 3. 生成算子实现文件
    asc_template = (template_dir / "operator.asc.template").read_text()
    # 替换占位符
    for key, value in replacements.items():
        asc_template = asc_template.replace(key, value)
    (project_dir / f"{operator}.asc").write_text(asc_template)
    print(f"  Created: {operator}.asc")
    
    # 4. 生成测试脚本
    scripts_template_dir = template_dir / "scripts"
    
    # gen_data.py
    gen_data_template = (scripts_template_dir / "gen_data.py.template").read_text()
    for key, value in replacements.items():
        gen_data_template = gen_data_template.replace(key, value)
    (project_dir / "scripts" / "gen_data.py").write_text(gen_data_template)
    print(f"  Created: scripts/gen_data.py")
    
    # verify_result.py
    verify_template = (scripts_template_dir / "verify_result.py.template").read_text()
    for key, value in replacements.items():
        verify_template = verify_template.replace(key, value)
    (project_dir / "scripts" / "verify_result.py").write_text(verify_template)
    print(f"  Created: scripts/verify_result.py")
    
    # 5. 创建 README.md
    readme_content = f"""# {operator.upper()} 算子直调样例

## 概述

本样例演示 {operator.upper()} 算子的 Kernel 直调实现。

## 算子规格

- 算子类型: {operator.upper()}
- 数据类型: {dtype}
- 使用 Core 数: {num_blocks}
- Tile 长度: {tile_length}

## 编译运行

```bash
# 1. 配置环境变量
source /usr/local/Ascend/cann/set_env.sh

# 2. 编译工程
mkdir -p build && cd build
cmake ..
make -j

# 3. 生成测试数据
cd ..
python3 scripts/gen_data.py

# 4. 运行算子
cd build
./{operator}

# 5. 验证结果
python3 ../scripts/verify_result.py output/output.bin output/golden.bin
```

## 目录结构

```
{name}/
├── {operator}.asc          # Ascend C 算子实现
├── data_utils.h            # 数据读写工具
├── CMakeLists.txt          # 编译配置
├── README.md               # 本文件
├── scripts/
│   ├── gen_data.py         # 生成测试数据
│   └── verify_result.py    # 验证结果
├── input/                  # 输入数据目录
└── output/                 # 输出数据目录
```
"""
    (project_dir / "README.md").write_text(readme_content)
    print(f"  Created: README.md")
    
    print(f"\nProject '{name}' created successfully!")
    print(f"\nNext steps:")
    print(f"  1. cd {name}")
    print(f"  2. Edit {operator}.asc to implement your operator logic")
    print(f"  3. Edit scripts/gen_data.py to generate proper test data")
    print(f"  4. Follow the instructions in README.md to build and test")
    
    return True


def main():
    parser = argparse.ArgumentParser(
        description="Initialize an Ascend C Kernel Launch project"
    )
    parser.add_argument(
        "--name",
        required=True,
        help="Project name (e.g., my_add, mul_kernel)"
    )
    parser.add_argument(
        "--operator",
        required=True,
        help="Operator name (e.g., add, mul, sub)"
    )
    parser.add_argument(
        "--dtype",
        default="float",
        choices=["float", "half", "int32"],
        help="Data type (default: float)"
    )
    parser.add_argument(
        "--num-blocks",
        type=int,
        default=8,
        help="Number of AI Cores to use (default: 8)"
    )
    parser.add_argument(
        "--tile-length",
        type=int,
        default=4096,
        help="Tile length for data copy (default: 4096)"
    )
    
    args = parser.parse_args()
    
    create_project(
        name=args.name,
        operator=args.operator,
        dtype=args.dtype,
        num_blocks=args.num_blocks,
        tile_length=args.tile_length
    )


if __name__ == "__main__":
    main()
