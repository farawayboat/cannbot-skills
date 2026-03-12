#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试覆盖率验证脚本

验证每个分支是否都有至少3个测试用例，并覆盖不同场景
"""

import os
import sys
import json
import struct
from pathlib import Path


def extract_branches_from_design(design_doc_path):
    """从设计文档中提取所有分支"""
    branches = []
    
    if not os.path.exists(design_doc_path):
        return branches
    
    with open(design_doc_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    import re
    pattern = r'####\s+\d+\.\d+\.\d+\s+(.+?分支)'
    matches = re.findall(pattern, content)
    
    for match in matches:
        branch_name = match.strip()
        branches.append(branch_name)
    
    return branches


def extract_test_cases(operator_dir):
    """提取所有测试用例"""
    test_cases = []
    
    test_dirs = sorted(Path(operator_dir).glob('test_case_*'))
    
    for test_dir in test_dirs:
        tiling_file = test_dir / 'tiling.bin'
        if tiling_file.exists():
            tiling = load_tiling(tiling_file)
            test_cases.append({
                'dir': str(test_dir.name),
                'tiling': tiling
            })
    
    return test_cases


def load_tiling(tiling_file):
    """加载 tiling 数据"""
    tiling = {}
    with open(tiling_file, 'rb') as f:
        for key in ['A1', 'R', 'A0', 'axis', 'dtype', 'branch']:
            tiling[key] = struct.unpack('I', f.read(4))[0]
    return tiling


def analyze_test_coverage(test_cases, branches):
    """分析测试覆盖率"""
    coverage = {}
    
    branch_map = {
        0: 'AR-全载分支',
        1: 'AR-分载分支',
        2: 'ARA-全载分支',
        3: 'ARA-分载分支'
    }
    
    for i, branch_name in enumerate(branch_map.values()):
        if i < len(branches):
            branch_name = branches[i]
        
        coverage[branch_name] = {
            'count': 0,
            'test_cases': [],
            'shapes': set(),
            'dtypes': set(),
            'alignments': set()
        }
    
    for test_case in test_cases:
        branch_idx = test_case['tiling']['branch']
        if branch_idx in branch_map:
            branch_name = branch_map[branch_idx]
            
            if branch_name not in coverage:
                coverage[branch_name] = {
                    'count': 0,
                    'test_cases': [],
                    'shapes': set(),
                    'dtypes': set(),
                    'alignments': set()
                }
            
            coverage[branch_name]['count'] += 1
            coverage[branch_name]['test_cases'].append(test_case['dir'])
            
            R = test_case['tiling']['R']
            A0 = test_case['tiling']['A0']
            dtype = test_case['tiling']['dtype']
            
            coverage[branch_name]['shapes'].add(R)
            coverage[branch_name]['dtypes'].add(dtype)
            
            if R * (4 if dtype == 0 else 2) % 32 == 0:
                coverage[branch_name]['alignments'].add('对齐')
            else:
                coverage[branch_name]['alignments'].add('非对齐')
    
    return coverage


def print_coverage_report(coverage, branches):
    """打印覆盖率报告"""
    print("=" * 80)
    print("测试覆盖率报告")
    print("=" * 80)
    
    all_passed = True
    
    for branch_name in branches:
        if branch_name in coverage:
            info = coverage[branch_name]
            count = info['count']
            
            print(f"\n### {branch_name}")
            print(f"测试用例数量：{count}")
            
            if count < 3:
                print(f"❌ 不通过：至少需要3个测试用例")
                all_passed = False
            else:
                print(f"✅ 通过")
            
            print(f"测试用例：{', '.join(info['test_cases'])}")
            print(f"覆盖 Shape：{sorted(info['shapes'])}")
            print(f"覆盖 Dtype：{sorted(info['dtypes'])}")
            print(f"覆盖对齐：{sorted(info['alignments'])}")
            
            if len(info['shapes']) < 2:
                print(f"⚠️ 建议：覆盖更多不同的 shape")
            if len(info['dtypes']) < 2:
                print(f"⚠️ 建议：覆盖 FP32 和 FP16")
            if len(info['alignments']) < 2:
                print(f"⚠️ 建议：覆盖对齐和非对齐情况")
        else:
            print(f"\n### {branch_name}")
            print(f"❌ 没有测试用例")
            all_passed = False
    
    print("\n" + "=" * 80)
    if all_passed:
        print("✅ 所有分支测试覆盖率通过")
        return 0
    else:
        print("❌ 部分分支测试覆盖率不足")
        return 1


def main():
    if len(sys.argv) < 2:
        print("用法: python verify_test_coverage.py <算子目录>")
        print("示例: python verify_test_coverage.py cannbot_generated/softmax0305")
        return 1
    
    operator_dir = sys.argv[1]
    design_doc = os.path.join(operator_dir, 'docs', 'design.md')
    
    if not os.path.exists(operator_dir):
        print(f"错误：算子目录不存在：{operator_dir}")
        return 1
    
    print(f"算子目录：{operator_dir}")
    print(f"设计文档：{design_doc}")
    
    branches = extract_branches_from_design(design_doc)
    print(f"\n设计文档中的分支：{branches}")
    
    test_cases = extract_test_cases(operator_dir)
    print(f"\n找到的测试用例：{len(test_cases)} 个")
    
    coverage = analyze_test_coverage(test_cases, branches)
    
    return print_coverage_report(coverage, branches)


if __name__ == '__main__':
    sys.exit(main())
