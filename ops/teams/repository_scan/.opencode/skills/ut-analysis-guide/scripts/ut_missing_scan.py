#!/usr/bin/env python3
"""
UT 缺失扫描脚本

用法:
    python ut_missing_scan.py --repo ops-nn --output reports/ops-nn_ut_missing_report.json
    python ut_missing_scan.py --repo ops-math --op-list reports/op_list/ops-math_operator_list.md
"""

import os
import re
import json
import argparse
from pathlib import Path
from collections import defaultdict

OPS_NN_CATEGORY_ORDER = [
    'activation', 'control', 'conv', 'foreach', 'hash', 'index', 'loss',
    'matmul', 'norm', 'optim', 'pooling', 'quant', 'rnn', 'vfusion',
]

OPS_MATH_CATEGORY_ORDER = ['array_ops', 'comparison', 'math', 'unary']

OPS_TRANSFORMER_CATEGORY_ORDER = ['attention', 'ffn', 'mc2', 'moe', 'posembedding']

OPS_CV_CATEGORY_ORDER = ['detection', 'image', 'objdetect', 'video']


def get_category_order(repo_type):
    if repo_type == 'ops-nn':
        return OPS_NN_CATEGORY_ORDER
    elif repo_type == 'ops-math':
        return OPS_MATH_CATEGORY_ORDER
    elif repo_type == 'ops-transformer':
        return OPS_TRANSFORMER_CATEGORY_ORDER
    elif repo_type == 'ops-cv':
        return OPS_CV_CATEGORY_ORDER
    else:
        return []


def get_category_sort_key(cat, repo_type):
    order = get_category_order(repo_type)
    if cat.startswith('experimental/'):
        subcat = cat.split('/')[1]
        base_order = order.index(subcat) if subcat in order else 999
        return (1, base_order, cat)
    elif cat in order:
        return (0, order.index(cat), cat)
    else:
        return (2, 999, cat)


def parse_operator_list(op_list_file):
    ops = []
    with open(op_list_file, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line.startswith('|') and not line.startswith('| 序号') and not line.startswith('|---'):
                parts = [p.strip() for p in line.split('|')]
                if len(parts) >= 5 and parts[1].isdigit():
                    ops.append({
                        'idx': int(parts[1]),
                        'category': parts[2],
                        'name': parts[3],
                        'path': parts[4].strip('`')
                    })
    return ops


def check_infershape(op_dir):
    op_host_dir = os.path.join(op_dir, 'op_host')
    ut_host_dir = os.path.join(op_dir, 'tests/ut/op_host')
    
    if not os.path.exists(op_host_dir):
        return False, False
    
    sources = []
    if os.path.isdir(op_host_dir):
        for f in os.listdir(op_host_dir):
            if f.endswith('_infershape.cpp') and '_arch' not in f:
                sources.append(os.path.join(op_host_dir, f))
    
    for arch in ['arch20', 'arch32', 'arch35']:
        arch_dir = os.path.join(op_host_dir, arch)
        if os.path.exists(arch_dir) and os.path.isdir(arch_dir):
            for f in os.listdir(arch_dir):
                if '_infershape' in f and f.endswith('.cpp'):
                    sources.append(os.path.join(arch_dir, f))
    
    if os.path.isdir(op_host_dir):
        for f in os.listdir(op_host_dir):
            if '_infershape_arch' in f and f.endswith('.cpp'):
                sources.append(os.path.join(op_host_dir, f))
    
    uts = []
    if os.path.exists(ut_host_dir) and os.path.isdir(ut_host_dir):
        for f in os.listdir(ut_host_dir):
            if f.startswith('test_') and '_infershape' in f and f.endswith('.cpp'):
                uts.append(os.path.join(ut_host_dir, f))
        for arch in ['arch20', 'arch32', 'arch35']:
            arch_ut_dir = os.path.join(ut_host_dir, arch)
            if os.path.exists(arch_ut_dir) and os.path.isdir(arch_ut_dir):
                for f in os.listdir(arch_ut_dir):
                    if f.startswith('test_') and '_infershape' in f and f.endswith('.cpp'):
                        uts.append(os.path.join(arch_ut_dir, f))
    
    return len(sources) > 0, len(uts) > 0


def check_tiling(op_dir):
    op_host_dir = os.path.join(op_dir, 'op_host')
    ut_host_dir = os.path.join(op_dir, 'tests/ut/op_host')
    
    if not os.path.exists(op_host_dir):
        return False, False
    
    public_sources = []
    arch_sources = []
    
    if os.path.isdir(op_host_dir):
        for f in os.listdir(op_host_dir):
            if f.endswith('_tiling.cpp'):
                if '_arch' not in f:
                    public_sources.append(os.path.join(op_host_dir, f))
                else:
                    arch_sources.append(os.path.join(op_host_dir, f))
    
    for arch in ['arch20', 'arch32', 'arch35']:
        arch_dir = os.path.join(op_host_dir, arch)
        if os.path.exists(arch_dir) and os.path.isdir(arch_dir):
            for f in os.listdir(arch_dir):
                if '_tiling' in f and f.endswith('.cpp'):
                    arch_sources.append(os.path.join(arch_dir, f))
    
    sources = public_sources + arch_sources
    
    public_uts = []
    arch_uts = []
    
    if os.path.exists(ut_host_dir) and os.path.isdir(ut_host_dir):
        for f in os.listdir(ut_host_dir):
            if f.startswith('test_') and '_tiling' in f and f.endswith('.cpp'):
                if '_arch' not in f:
                    public_uts.append(os.path.join(ut_host_dir, f))
                else:
                    arch_uts.append(os.path.join(ut_host_dir, f))
        for arch in ['arch20', 'arch32', 'arch35']:
            arch_ut_dir = os.path.join(ut_host_dir, arch)
            if os.path.exists(arch_ut_dir) and os.path.isdir(arch_ut_dir):
                for f in os.listdir(arch_ut_dir):
                    if f.startswith('test_') and '_tiling' in f and f.endswith('.cpp'):
                        arch_uts.append(os.path.join(arch_ut_dir, f))
    
    uts = public_uts + arch_uts
    
    has_src = len(sources) > 0
    has_ut = len(uts) > 0
    
    return has_src, has_ut


def check_kernel(op_dir):
    op_kernel_dir = os.path.join(op_dir, 'op_kernel')
    ut_kernel_dir = os.path.join(op_dir, 'tests/ut/op_kernel')
    
    if not os.path.exists(op_kernel_dir):
        return False, False
    
    sources = []
    if os.path.isdir(op_kernel_dir):
        for root, dirs, files in os.walk(op_kernel_dir):
            for f in files:
                if f.endswith('.cpp') and '_def.cpp' not in f and 'tilingdata' not in f:
                    sources.append(os.path.join(root, f))
    
    uts = []
    if os.path.exists(ut_kernel_dir):
        for root, dirs, files in os.walk(ut_kernel_dir):
            for f in files:
                if f.startswith('test_') and f.endswith('.cpp'):
                    uts.append(os.path.join(root, f))
    
    return len(sources) > 0, len(uts) > 0


def check_api(op_dir):
    op_api_dir = os.path.join(op_dir, 'op_api')
    op_host_api_dir = os.path.join(op_dir, 'op_host/op_api')
    ut_api_dir = os.path.join(op_dir, 'tests/ut/op_api')
    ut_host_api_dir = os.path.join(op_dir, 'tests/ut/op_host/op_api')
    
    sources = []
    if os.path.exists(op_api_dir) and os.path.isdir(op_api_dir):
        for f in os.listdir(op_api_dir):
            if f.startswith('aclnn_') and f.endswith('.cpp'):
                sources.append(os.path.join(op_api_dir, f))
    if os.path.exists(op_host_api_dir) and os.path.isdir(op_host_api_dir):
        for f in os.listdir(op_host_api_dir):
            if f.startswith('aclnn_') and f.endswith('.cpp'):
                sources.append(os.path.join(op_host_api_dir, f))
    
    uts = []
    if os.path.exists(ut_api_dir) and os.path.isdir(ut_api_dir):
        for f in os.listdir(ut_api_dir):
            if f.startswith('test_aclnn_') and f.endswith('.cpp'):
                uts.append(os.path.join(ut_api_dir, f))
    if os.path.exists(ut_host_api_dir) and os.path.isdir(ut_host_api_dir):
        for f in os.listdir(ut_host_api_dir):
            if f.startswith('test_aclnn_') and f.endswith('.cpp'):
                uts.append(os.path.join(ut_host_api_dir, f))
    
    return len(sources) > 0, len(uts) > 0


def scan_repository(repo_root, op_list_file, repo_type):
    operators = parse_operator_list(op_list_file)
    print(f"解析到 {len(operators)} 个算子")
    
    results = []
    stats = {
        'infershape': {'has_source': 0, 'missing': 0},
        'tiling': {'has_source': 0, 'missing': 0},
        'kernel': {'has_source': 0, 'missing': 0},
        'api': {'has_source': 0, 'missing': 0}
    }
    category_stats = defaultdict(lambda: defaultdict(lambda: {'has_source': 0, 'missing': 0}))
    
    for i, op in enumerate(operators):
        op_dir = os.path.join(repo_root, op['path'])
        if not os.path.exists(op_dir):
            continue
        
        result = {'name': op['name'], 'category': op['category'], 'path': op['path'], 'missing': []}
        
        has_src, has_ut = check_infershape(op_dir)
        if has_src:
            stats['infershape']['has_source'] += 1
            category_stats[op['category']]['infershape']['has_source'] += 1
            if not has_ut:
                stats['infershape']['missing'] += 1
                category_stats[op['category']]['infershape']['missing'] += 1
                result['missing'].append('infershape')
        
        has_src, has_ut = check_tiling(op_dir)
        if has_src:
            stats['tiling']['has_source'] += 1
            category_stats[op['category']]['tiling']['has_source'] += 1
            if not has_ut:
                stats['tiling']['missing'] += 1
                category_stats[op['category']]['tiling']['missing'] += 1
                result['missing'].append('tiling')
        
        has_src, has_ut = check_kernel(op_dir)
        if has_src:
            stats['kernel']['has_source'] += 1
            category_stats[op['category']]['kernel']['has_source'] += 1
            if not has_ut:
                stats['kernel']['missing'] += 1
                category_stats[op['category']]['kernel']['missing'] += 1
                result['missing'].append('kernel')
        
        has_src, has_ut = check_api(op_dir)
        if has_src:
            stats['api']['has_source'] += 1
            category_stats[op['category']]['api']['has_source'] += 1
            if not has_ut:
                stats['api']['missing'] += 1
                category_stats[op['category']]['api']['missing'] += 1
                result['missing'].append('api')
        
        results.append(result)
        
        if (i + 1) % 100 == 0:
            print(f"进度: {i+1}/{len(operators)}")
    
    sorted_results = sorted(results, key=lambda x: (get_category_sort_key(x['category'], repo_type), x['name']))
    
    report_data = {
        'stats': stats,
        'category_stats': dict(category_stats),
        'results': sorted_results,
        'repo_type': repo_type
    }
    
    return report_data


def main():
    parser = argparse.ArgumentParser(description='UT 缺失扫描脚本')
    parser.add_argument('--repo', required=True, choices=['ops-math', 'ops-nn', 'ops-transformer', 'ops-cv'],
                        help='仓库类型')
    parser.add_argument('--repo-root', default=None,
                        help='仓库根目录（默认根据 repo 类型推断）')
    parser.add_argument('--op-list', default=None,
                        help='算子列表文件路径（默认根据 repo 类型推断）')
    parser.add_argument('--output', default=None,
                        help='输出 JSON 文件路径（默认根据 repo 类型推断）')
    
    args = parser.parse_args()
    
    work_dir = os.getcwd()
    
    if args.repo_root:
        repo_root = args.repo_root
    else:
        repo_root = os.path.join(work_dir, args.repo)
    
    if args.op_list:
        op_list_file = args.op_list
    else:
        op_list_file = os.path.join(work_dir, f'reports/op_list/{args.repo}_operator_list.md')
    
    if args.output:
        output_file = args.output
    else:
        output_file = os.path.join(work_dir, f'reports/{args.repo}_ut_missing_report.json')
    
    print(f"仓库类型: {args.repo}")
    print(f"仓库根目录: {repo_root}")
    print(f"算子列表: {op_list_file}")
    print(f"输出文件: {output_file}")
    print()
    
    report_data = scan_repository(repo_root, op_list_file, args.repo)
    
    os.makedirs(os.path.dirname(output_file), exist_ok=True)
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(report_data, f, indent=2, ensure_ascii=False)
    
    print(f"\n扫描完成，结果已保存: {output_file}")
    
    stats = report_data['stats']
    print("\n统计摘要:")
    print("| UT 类型 | 有源文件 | 缺失 UT | 缺失比例 |")
    print("|---------|----------|---------|----------|")
    for t in ['infershape', 'tiling', 'kernel', 'api']:
        s = stats[t]
        ratio = s['missing'] / s['has_source'] * 100 if s['has_source'] > 0 else 0
        print(f"| {t} | {s['has_source']} | {s['missing']} | {ratio:.1f}% |")


if __name__ == '__main__':
    main()