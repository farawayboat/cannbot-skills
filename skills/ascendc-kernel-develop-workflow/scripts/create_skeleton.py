#!/usr/bin/env python3
"""
骨架创建脚本 - 根据 plan.md 自动创建算子文件骨架

用法:
    python create_skeleton.py <operator_dir> <plan_md_path>

功能:
    1. 解析 plan.md 中的文件清单（支持 TABLE 格式和 LIST 格式）
    2. 创建所有文件骨架
    3. 根据文件类型生成对应的骨架内容

输出:
    - 创建的文件列表
    - 优先级统计
"""

import os
import re
import sys
from pathlib import Path
from typing import List, Dict, Tuple


def parse_file_list_from_table(content: str) -> List[Dict]:
    """解析表格格式的文件清单"""
    files = []
    
    lines = content.split('\n')
    in_file_list = False
    
    for line in lines:
        if '<!-- FILE_LIST' in line:
            in_file_list = True
            continue
        if '<!-- END_FILE_LIST' in line:
            in_file_list = False
            continue
        
        if not in_file_list:
            continue
        
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        
        parts = [p.strip() for p in line.split('|') if p.strip()]
        if len(parts) < 3:
            continue
        
        if parts[0] in ['序号', '---', '文件路径']:
            continue
        
        if len(parts) >= 4:
            idx = parts[0]
            path = parts[1]
            priority = parts[2] if len(parts) > 3 else 'P0'
            desc = parts[3] if len(parts) > 3 else parts[2]
        else:
            path = parts[0]
            priority = 'P0'
            desc = parts[1] if len(parts) > 1 else ''
        
        path = path.replace('`', '').replace('{算子名}', '{op_name}')
        
        if path.endswith('.md') or path.startswith('docs/'):
            continue
            
        files.append({
            'path': path,
            'priority': priority,
            'description': desc
        })
    
    return files


def parse_file_list_simple(content: str) -> List[Dict]:
    """解析简单列表格式的文件清单"""
    files = []
    
    pattern = r'[-*]\s*`([^`]+)`\s*[-:–]\s*(.+)'
    for match in re.finditer(pattern, content):
        path = match.group(1).replace('{算子名}', '{op_name}')
        desc = match.group(2).strip()
        
        if path.endswith('.md') or path.startswith('docs/'):
            continue
            
        files.append({
            'path': path,
            'priority': 'P0',
            'description': desc
        })
    
    return files


def parse_plan_md(plan_path: str) -> Tuple[str, List[Dict]]:
    """解析 plan.md 文件，提取算子名和文件清单"""
    with open(plan_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    op_name_match = re.search(r'#\s*(\w+)\s+开发计划', content)
    if not op_name_match:
        op_name_match = re.search(r'cannbot_generated/(\w+)/', content)
    
    op_name = op_name_match.group(1) if op_name_match else 'unknown_operator'
    
    files = parse_file_list_from_table(content)
    
    if not files:
        files = parse_file_list_simple(content)
    
    if not files:
        section_match = re.search(r'##\s*3\.\s*文件清单(.+?)(?=##|$)', content, re.DOTALL)
        if section_match:
            section = section_match.group(1)
            files = parse_file_list_from_table(section)
            if not files:
                files = parse_file_list_simple(section)
    
    return op_name, files


def get_skeleton_content(file_path: str, op_name: str, description: str) -> str:
    """根据文件类型生成骨架内容"""
    ext = Path(file_path).suffix.lower()
    
    if ext == '.h':
        guard_name = re.sub(r'[^A-Za-z0-9]', '_', file_path.upper())
        namespace = op_name.lower()
        
        if '_common' in file_path:
            return f'''#ifndef {guard_name}_
#define {guard_name}_

#include "kernel_operator.h"

namespace {namespace} {{

// TODO: Tiling 参数结构体定义
struct {op_name.capitalize()}TilingData {{
    uint32_t totalLength;
    uint32_t tileLength;
    uint32_t blockDim;
}};

// TODO: 常量定义
constexpr uint32_t BUFFER_NUM = 2;
constexpr uint32_t UB_SIZE = 192 * 1024;

}}  // namespace {namespace}

#endif  // {guard_name}_
'''
        elif '_ar_fullload' in file_path or '_ara_fullload' in file_path:
            branch_name = file_path.split('/')[-1].replace('.h', '').replace(op_name + '_', '')
            return f'''#ifndef {guard_name}_
#define {guard_name}_

#include "kernel_operator.h"
#include "{op_name}_common.h"

namespace {namespace} {{

// TODO: 实现 {branch_name} 分支

template<typename T>
class Kernel{op_name.capitalize()}{branch_name.upper()} {{
public:
    __aicore__ inline Kernel{op_name.capitalize()}{branch_name.upper()}() {{}}
    
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, const {op_name.capitalize()}TilingData& tiling) {{
        // TODO: 初始化实现
    }}
    
    __aicore__ inline void Process() {{
        // TODO: 计算流程实现
    }}

private:
    // TODO: 成员变量定义
}};

}}  // namespace {namespace}

#endif  // {guard_name}_
'''
        else:
            branch_name = Path(file_path).stem.replace(f'{op_name}_', '')
            return f'''#ifndef {guard_name}_
#define {guard_name}_

#include "kernel_operator.h"
#include "{op_name}_common.h"

namespace {namespace} {{

// TODO: 实现 {branch_name} 分支

template<typename T>
class Kernel{op_name.capitalize()}{branch_name.capitalize()} {{
public:
    __aicore__ inline Kernel{op_name.capitalize()}{branch_name.capitalize()}() {{}}
    
    __aicore__ inline void Init(GM_ADDR x, GM_ADDR y, const {op_name.capitalize()}TilingData& tiling) {{
        // TODO: 初始化实现
    }}
    
    __aicore__ inline void Process() {{
        // TODO: 计算流程实现
    }}

private:
    // TODO: 成员变量定义
}};

}}  // namespace {namespace}

#endif  // {guard_name}_
'''

    elif ext == '.asc':
        return f'''#include "acl/acl.h"
#include "kernel_operator.h"
#include "data_utils.h"
#include "{op_name}_common.h"

// TODO: 根据分支数量 include 各分支头文件
// #include "{op_name}_ar_fullload.h"
// #include "{op_name}_ar_colsplit.h"

using namespace AscendC;
using namespace {op_name.lower()};

extern "C" __global__ __aicore__ void {op_name}_custom(GM_ADDR x, GM_ADDR y, GM_ADDR tiling) {{
    // TODO: 分支判断逻辑
    // 根据 tiling 参数选择对应分支 kernel
}}

int32_t main(int32_t argc, char* argv[]) {{
    // TODO: 主函数实现
    return 0;
}}
'''

    elif ext == '.py':
        if 'golden' in file_path.lower():
            return f'''#!/usr/bin/env python3
"""
{op_name} Golden 数据生成脚本

用法:
    python gen_golden.py

生成:
    output/input.bin  - 输入数据
    output/golden.bin - 期望输出
"""

import numpy as np
import torch
import torch.nn.functional as F
import os

def generate_golden():
    # TODO: 实现 golden 数据生成逻辑
    shape = (4, 100)
    
    x = np.random.randn(*shape).astype(np.float32)
    
    # TODO: 替换为实际算子计算
    y = F.softmax(torch.from_numpy(x), dim=-1).numpy()
    
    os.makedirs('output', exist_ok=True)
    x.tofile('output/input.bin')
    y.tofile('output/golden.bin')
    
    print(f"Generated: shape={{shape}}, dtype=float32")
    print(f"  input.bin: {{x.shape}}, range=[{{x.min():.4f}}, {{x.max():.4f}}]")
    print(f"  golden.bin: {{y.shape}}, range=[{{y.min():.4f}}, {{y.max():.4f}}]")

if __name__ == '__main__':
    generate_golden()
'''
        elif 'verify' in file_path.lower() or 'test' in file_path.lower():
            return f'''#!/usr/bin/env python3
"""
{op_name} 验证脚本

用法:
    python verify.py

检查:
    - 输出文件存在
    - 精度符合要求
"""

import numpy as np
import os

def verify():
    # TODO: 实现验证逻辑
    golden = np.fromfile('output/golden.bin', dtype=np.float32)
    output = np.fromfile('output/output.bin', dtype=np.float32)
    
    if golden.shape != output.shape:
        print(f"Shape mismatch: golden={{golden.shape}}, output={{output.shape}}")
        return False
    
    rtol = 1e-3
    atol = 1e-5
    
    if np.allclose(golden, output, rtol=rtol, atol=atol):
        print(f"✓ Verification passed!")
        print(f"  max_diff={{np.abs(golden - output).max():.6e}}")
        return True
    else:
        print(f"✗ Verification failed!")
        print(f"  max_diff={{np.abs(golden - output).max():.6e}}")
        return False

if __name__ == '__main__':
    success = verify()
    exit(0 if success else 1)
'''
        else:
            return f'''#!/usr/bin/env python3
"""
{description}
"""

# TODO: 实现脚本逻辑
'''

    elif ext == '.sh':
        return f'''#!/bin/bash
# {op_name} 编译运行脚本

set -e

# TODO: 根据实际情况修改
cmake -S . -B build
cd build
make -j$(nproc)

echo "Build complete!"

# 运行测试
# ./{op_name}
'''

    elif ext == '.txt' or 'cmakelists' in file_path.lower():
        return f'''# {op_name} CMakeLists.txt
# TODO: 根据实际情况修改

cmake_minimum_required(VERSION 3.16)
project({op_name})

set(CMAKE_CXX_STANDARD 17)

# 添加 Ascend C 编译支持
# find_package(ASCENDC REQUIRED)

add_executable({op_name} {op_name}.asc)
'''

    else:
        return f'// TODO: 实现 - {description}\n'


def create_skeleton(op_name: str, files: List[Dict], base_dir: str = 'cannbot_generated'):
    """创建文件骨架"""
    created = []
    skipped = []
    priority_stats = {'P0': 0, 'P1': 0, 'P2': 0}
    
    for file_info in files:
        path_template = file_info['path']
        priority = file_info.get('priority', 'P0')
        description = file_info.get('description', '')
        
        actual_path = path_template.replace('{op_name}', op_name)
        actual_path = actual_path.replace('{算子名}', op_name)
        
        if not actual_path.startswith(base_dir):
            actual_path = os.path.join(base_dir, op_name, actual_path)
        
        full_path = Path(actual_path)
        
        if full_path.exists():
            skipped.append(str(full_path))
            continue
        
        full_path.parent.mkdir(parents=True, exist_ok=True)
        
        content = get_skeleton_content(str(full_path), op_name, description)
        
        with open(full_path, 'w', encoding='utf-8') as f:
            f.write(content)
        
        created.append({
            'path': str(full_path),
            'priority': priority,
            'description': description
        })
        
        if priority in priority_stats:
            priority_stats[priority] += 1
        else:
            priority_stats['P0'] += 1
    
    return created, skipped, priority_stats


def main():
    if len(sys.argv) < 3:
        print("用法: python create_skeleton.py <operator_dir> <plan_md_path>")
        print("示例: python create_skeleton.py softmax cannbot_generated/softmax/docs/plan.md")
        sys.exit(1)
    
    operator_dir = sys.argv[1]
    plan_path = sys.argv[2]
    
    if not os.path.exists(plan_path):
        print(f"错误: plan.md 文件不存在: {plan_path}")
        sys.exit(1)
    
    print(f"解析 plan.md: {plan_path}")
    op_name, files = parse_plan_md(plan_path)
    
    print(f"算子名称: {op_name}")
    print(f"解析到 {len(files)} 个文件")
    print()
    
    if not files:
        print("警告: 未解析到文件清单，请检查 plan.md 格式")
        print("期望格式:")
        print("  <!-- FILE_LIST_COMPLEX -->")
        print("  | 序号 | 文件路径 | 优先级 | 说明 |")
        print("  <!-- END_FILE_LIST -->")
        sys.exit(1)
    
    base_dir = 'cannbot_generated'
    if operator_dir.startswith(base_dir):
        base_dir = str(Path(operator_dir).parent)
        op_name = Path(operator_dir).name
    
    print("创建骨架...")
    created, skipped, priority_stats = create_skeleton(op_name, files, base_dir)
    
    print()
    print("=" * 60)
    print("骨架创建完成")
    print("=" * 60)
    print(f"创建文件: {len(created)}")
    print(f"跳过文件: {len(skipped)} (已存在)")
    print()
    
    print("优先级统计:")
    for p in ['P0', 'P1', 'P2']:
        if priority_stats[p] > 0:
            print(f"  {p}: {priority_stats[p]} 个文件")
    print()
    
    if created:
        print("创建的文件:")
        for f in created:
            print(f"  [{f['priority']}] {f['path']}")
    
    if skipped:
        print()
        print("跳过的文件 (已存在):")
        for s in skipped:
            print(f"  {s}")
    
    print()
    print("下一步: 按优先级实现各文件中的 TODO")


if __name__ == '__main__':
    main()
