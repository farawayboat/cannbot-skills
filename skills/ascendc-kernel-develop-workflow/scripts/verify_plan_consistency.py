#!/usr/bin/env python3
"""
Plan 一致性验证脚本 - 验证实现与 plan.md 的一致性

用法:
    python verify_plan_consistency.py <operator_dir> <plan_md_path>

检查项:
    1. plan.md 列出的所有文件是否存在
    2. 实现文件是否超出 plan.md 规划（警告，非错误）
    3. 每个文件的 TODO 完成度统计
    4. 优先级实现进度统计

退出码:
    0 - 所有检查通过
    1 - 有缺失文件
"""

import os
import re
import sys
from pathlib import Path
from typing import List, Dict, Tuple, Optional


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
            path = parts[1]
            priority = parts[2] if len(parts) > 3 else 'P0'
            desc = parts[3] if len(parts) > 3 else parts[2]
        else:
            path = parts[0]
            priority = 'P0'
            desc = parts[1] if len(parts) > 1 else ''
        
        path = path.replace('`', '').replace('{算子名}', '{op_name}')
        
        if path.endswith('.md') and not path.endswith('_common.h'):
            continue
            
        files.append({
            'path': path,
            'priority': priority,
            'description': desc
        })
    
    return files


def parse_plan_md(plan_path: str) -> Tuple[str, List[Dict]]:
    """解析 plan.md 文件"""
    with open(plan_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    op_name_match = re.search(r'#\s*(\w+)\s+开发计划', content)
    if not op_name_match:
        op_name_match = re.search(r'cannbot_generated/(\w+)/', content)
    
    op_name = op_name_match.group(1) if op_name_match else 'unknown_operator'
    
    files = parse_file_list_from_table(content)
    
    return op_name, files


def count_todos(file_path: str) -> Dict:
    """统计文件中的 TODO 数量和完成情况"""
    if not os.path.exists(file_path):
        return {'total': 0, 'remaining': 0, 'completed': 0}
    
    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
        content = f.read()
    
    todo_pattern = r'//\s*TODO:|#\s*TODO:|/\*\s*TODO:'
    todos = re.findall(todo_pattern, content, re.IGNORECASE)
    total_todos = len(todos)
    
    meaningful_lines = 0
    for line in content.split('\n'):
        stripped = line.strip()
        if stripped and not stripped.startswith('//') and not stripped.startswith('#'):
            if stripped not in ['{', '}', '};', '};']:
                meaningful_lines += 1
    
    has_implementation = meaningful_lines > 20 and total_todos < meaningful_lines * 0.5
    
    return {
        'total': total_todos,
        'remaining': total_todos,
        'completed': 1 if has_implementation and total_todos == 0 else 0
    }


def get_actual_files(operator_dir: str, extensions: Optional[List[str]] = None) -> List[str]:
    """获取算子目录下的实际文件"""
    if extensions is None:
        extensions = ['.asc', '.h', '.cpp', '.py', '.sh', '.txt']
    
    actual_files = []
    operator_path = Path(operator_dir)
    
    if not operator_path.exists():
        return actual_files
    
    for ext in extensions:
        for f in operator_path.rglob(f'*{ext}'):
            if 'build' in str(f) or '.git' in str(f):
                continue
            actual_files.append(str(f))
    
    return actual_files


def normalize_path(path: str, op_name: str, operator_dir: str) -> str:
    """标准化路径以便比较"""
    path = path.replace('{op_name}', op_name)
    path = path.replace('{算子名}', op_name)
    
    if not path.startswith('cannbot_generated'):
        path = os.path.join('cannbot_generated', op_name, os.path.basename(path))
    
    return path


def verify_consistency(operator_dir: str, plan_path: str) -> Dict:
    """验证一致性"""
    op_name, planned_files = parse_plan_md(plan_path)
    
    planned_paths = set()
    planned_info = {}
    
    for f in planned_files:
        normalized = normalize_path(f['path'], op_name, operator_dir)
        planned_paths.add(normalized)
        planned_info[normalized] = {
            'priority': f.get('priority', 'P0'),
            'description': f.get('description', ''),
            'original': f['path']
        }
    
    actual_files = get_actual_files(operator_dir)
    actual_paths = set(actual_files)
    
    missing_files = []
    for path in planned_paths:
        if not os.path.exists(path):
            missing_files.append({
                'path': path,
                'priority': planned_info[path]['priority'],
                'description': planned_info[path]['description']
            })
    
    extra_files = []
    for path in actual_paths:
        if path not in planned_paths:
            extra_files.append(path)
    
    file_status = []
    for path in sorted(planned_paths):
        info = planned_info[path]
        exists = os.path.exists(path)
        todo_info = count_todos(path) if exists else {'total': 0, 'remaining': 0}
        
        status = '✓' if exists and todo_info['total'] == 0 else ('◐' if exists else '✗')
        
        file_status.append({
            'path': path,
            'priority': info['priority'],
            'description': info['description'],
            'exists': exists,
            'todos': todo_info['total'],
            'status': status
        })
    
    priority_progress = {'P0': {'total': 0, 'done': 0}, 'P1': {'total': 0, 'done': 0}, 'P2': {'total': 0, 'done': 0}}
    for f in file_status:
        p = f['priority']
        if p in priority_progress:
            priority_progress[p]['total'] += 1
            if f['exists'] and f['todos'] == 0:
                priority_progress[p]['done'] += 1
    
    return {
        'op_name': op_name,
        'missing_files': missing_files,
        'extra_files': extra_files,
        'file_status': file_status,
        'priority_progress': priority_progress,
        'all_exist': len(missing_files) == 0
    }


def print_report(result: Dict):
    """打印验证报告"""
    print("=" * 70)
    print(f"Plan 一致性验证报告 - {result['op_name']}")
    print("=" * 70)
    print()
    
    print("优先级实现进度:")
    for p in ['P0', 'P1', 'P2']:
        progress = result['priority_progress'][p]
        if progress['total'] > 0:
            pct = progress['done'] / progress['total'] * 100
            bar = '█' * int(pct / 10) + '░' * (10 - int(pct / 10))
            print(f"  {p}: [{bar}] {progress['done']}/{progress['total']} ({pct:.0f}%)")
    print()
    
    print("文件状态:")
    print(f"  {'状态':<4} {'优先级':<4} {'TODO':<6} {'文件路径'}")
    print(f"  {'-'*4} {'-'*4} {'-'*6} {'-'*50}")
    
    for f in result['file_status']:
        todos_str = str(f['todos']) if f['exists'] else '-'
        print(f"  {f['status']:<4} {f['priority']:<4} {todos_str:<6} {Path(f['path']).name}")
    print()
    
    if result['missing_files']:
        print("❌ 缺失文件:")
        for f in result['missing_files']:
            print(f"  [{f['priority']}] {f['path']}")
        print()
    
    if result['extra_files']:
        print("⚠️  额外文件 (不在 plan.md 中):")
        for f in result['extra_files']:
            print(f"  {f}")
        print()
    
    print("=" * 70)
    if result['all_exist']:
        print("✓ 所有规划文件已创建")
        total_todos = sum(f['todos'] for f in result['file_status'])
        if total_todos == 0:
            print("✓ 所有 TODO 已完成")
        else:
            print(f"◐ 还有 {total_todos} 个 TODO 待完成")
    else:
        print(f"✗ 缺失 {len(result['missing_files'])} 个规划文件")
    print("=" * 70)


def main():
    if len(sys.argv) < 3:
        print("用法: python verify_plan_consistency.py <operator_dir> <plan_md_path>")
        print("示例: python verify_plan_consistency.py cannbot_generated/softmax cannbot_generated/softmax/docs/plan.md")
        sys.exit(1)
    
    operator_dir = sys.argv[1]
    plan_path = sys.argv[2]
    
    if not os.path.exists(plan_path):
        print(f"错误: plan.md 文件不存在: {plan_path}")
        sys.exit(1)
    
    if not os.path.exists(operator_dir):
        print(f"错误: 算子目录不存在: {operator_dir}")
        sys.exit(1)
    
    result = verify_consistency(operator_dir, plan_path)
    print_report(result)
    
    sys.exit(0 if result['all_exist'] else 1)


if __name__ == '__main__':
    main()
