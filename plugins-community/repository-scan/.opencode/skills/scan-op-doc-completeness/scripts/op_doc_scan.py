#!/usr/bin/env python3
"""
算子文档完备性扫描脚本

功能：
- 扫描算子目录，检查 README.md 是否缺失
- 检查 ACLNNTYPE 参数
- 检查 op_api 目录是否有 aclnn_xxx 文件
- 检查 aclnn 文档是否缺失
- 生成 Markdown 报告

用法：
    python op_doc_scan.py --repo ops-cv
"""

import os
import sys
import re
import argparse
from pathlib import Path
from datetime import datetime

# 从 repo_detector 导入仓库路径检测函数和 reports 输出目录函数
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'scripts'))
from repo_detector import get_repo_root as detect_get_repo_root
from repo_detector import get_reports_output_dir as detect_get_reports_output_dir
from repo_discovery import RepoDiscovery
from config_loader import get_structure_dirs

STRUCTURE = get_structure_dirs()


def parse_args():
    parser = argparse.ArgumentParser(description='算子文档完备性扫描')
    parser.add_argument('--repo', type=str, default='ops-cv',
                        help='仓库类型（支持任意 ops-* 仓库）')
    parser.add_argument('--repo-root', type=str, default=None,
                        help='仓库根目录')
    parser.add_argument('--output', type=str, default=None,
                        help='输出报告文件路径')
    return parser.parse_args()


def get_repo_root(repo_type, repo_root_arg):
    """获取仓库根目录（委托 repo_detector 实现）"""
    return detect_get_repo_root(repo_type, repo_root_arg)


def get_output_path(repo_type, output_arg):
    """获取输出报告路径
    
    使用 repo_detector 的 get_reports_output_dir 函数确保输出到正确的位置。
    检测优先级：repository_scan 目录 → ops-* 仓库根目录 → 当前目录
    
    Returns:
        Path: 报告输出路径
    """
    if output_arg:
        return Path(output_arg)
    
    date_str = datetime.now().strftime('%Y%m%d')
    time_str = datetime.now().strftime('%H%M%S')
    command_name = 'op-doc-completeness'
    
    reports_dir, method = detect_get_reports_output_dir(repo_type=repo_type)
    return reports_dir / date_str / repo_type / f'{command_name}_report_{time_str}.md'


def find_operator_dirs(repo_root):
    operator_dirs = []
    
    categories = RepoDiscovery.discover_categories(repo_root)
    
    for category in categories:
        category_path = repo_root / category
        if not category_path.exists():
            continue
        
        for op_dir in category_path.iterdir():
            if op_dir.is_dir():
                excluded_dirs = ['tests', 'examples', 'docs', 'framework', 'config', 'arch35', 'arch32', 'arch20', 'common', 'utils', 'shared']
                if op_dir.name in excluded_dirs or '_utils' in op_dir.name or '_common' in op_dir.name:
                    continue
                operator_dirs.append(op_dir)
    
    return sorted(operator_dirs)


def get_aclnn_type(op_dir):
    """获取 ACLNNTYPE 参数"""
    aclnn_type = None
    
    # 检查顶层 CMakeLists.txt
    top_cmake = op_dir / 'CMakeLists.txt'
    if top_cmake.exists():
        content = top_cmake.read_text()
        match = re.search(r'ACLNNTYPE\s+(\w+)', content)
        if match:
            aclnn_type = match.group(1)
    
    host_cmake = op_dir / STRUCTURE['host'] / 'CMakeLists.txt'
    if host_cmake.exists() and not aclnn_type:
        content = host_cmake.read_text()
        match = re.search(r'ACLNNTYPE\s+(\w+)', content)
        if match:
            aclnn_type = match.group(1)
    
    return aclnn_type


def has_aclnn_manual(op_dir):
    op_api_dir = op_dir / STRUCTURE['api']
    if op_api_dir.exists():
        for f in op_api_dir.iterdir():
            if f.name.startswith('aclnn_') and (f.suffix == '.cpp' or f.suffix == '.h'):
                return True
    
    host_op_api_dir = op_dir / STRUCTURE['host'] / STRUCTURE['api']
    if host_op_api_dir.exists():
        for f in host_op_api_dir.iterdir():
            if f.name.startswith('aclnn_') and (f.suffix == '.cpp' or f.suffix == '.h'):
                return True
    
    return False


def has_readme(op_dir):
    """检查是否有 README.md"""
    readme_path = op_dir / 'README.md'
    return readme_path.exists()


def has_aclnn_docs(op_dir):
    """检查是否有 aclnn 文档"""
    docs_dir = op_dir / 'docs'
    if not docs_dir.exists():
        return False
    
    for f in docs_dir.iterdir():
        if f.name.startswith('aclnn') and f.suffix == '.md':
            return True
    
    return False


def is_placeholder_doc_in_progress(op_dir):
    """检查是否为整改中的占位文档
    
    整改中的占位文档判定条件（满足任一即可）：
    
    条件1：文档内容包含占位关键词
    - "本文档内容正按全新接口模板整改中"
    - "将陆续上线"
    - "整改中"
    - "正在建设中"
    - "敬请期待"
    - "即将上线"
    - "文档待完善"
    - "内容待更新"
    - "待上线"
    
    条件2：文档很短（<=10行）且包含跳转链接
    - 表示接口未上线，跳转到其他文档查看
    
    Args:
        op_dir: 算子目录
    
    Returns:
        tuple: (bool, str) - 是否为整改中占位文档, 匹配到的特征描述
    """
    docs_dir = op_dir / 'docs'
    if not docs_dir.exists():
        return False, None
    
    placeholder_keywords = [
        '本文档内容正按全新接口模板整改中',
        '将陆续上线',
        '整改中',
        '正在建设中',
        '敬请期待',
        '即将上线',
        '文档待完善',
        '内容待更新',
        '待上线',
        '建设中',
        '开发中',
        '待完善',
        '待更新',
    ]
    
    external_link_patterns = [
        'hiascend.com/document',
        '请访问昇腾社区',
        '访问昇腾社区',
        'AOL算子加速库接口',
    ]
    
    for f in docs_dir.iterdir():
        if f.name.startswith('aclnn') and f.suffix == '.md':
            try:
                content = f.read_text(encoding='utf-8')
                lines = content.split('\n')
                line_count = len([l for l in lines if l.strip()])
                
                if any(keyword in content for keyword in placeholder_keywords):
                    matched_keyword = next((k for k in placeholder_keywords if k in content), None)
                    return True, f'关键词匹配: "{matched_keyword}"'
                
                if line_count <= 10:
                    if any(pattern in content for pattern in external_link_patterns):
                        matched_link = next((p for p in external_link_patterns if p in content), None)
                        return True, f'短文档+跳转链接: "{matched_link}"'
            except Exception:
                pass
    
    return False, None


def has_operator_source(op_dir):
    op_host_dir = op_dir / STRUCTURE['host']
    if op_host_dir.exists():
        cpp_files = list(op_host_dir.glob('*.cpp'))
        if cpp_files:
            return True
    
    op_kernel_dir = op_dir / STRUCTURE['kernel']
    if op_kernel_dir.exists():
        cpp_files = list(op_kernel_dir.glob('*.cpp'))
        if cpp_files:
            return True
    
    return False


def analyze_operator(op_dir, repo_root):
    op_name = op_dir.name
    op_path = str(op_dir.relative_to(repo_root.parent))
    
    aclnn_type = get_aclnn_type(op_dir)
    aclnn_manual = has_aclnn_manual(op_dir)
    readme_exists = has_readme(op_dir)
    aclnn_docs_exists = has_aclnn_docs(op_dir)
    placeholder_in_progress, placeholder_reason = is_placeholder_doc_in_progress(op_dir)
    has_source = has_operator_source(op_dir)
    
    readme_needed = True
    readme_status = 'complete' if readme_exists else 'missing'
    
    aclnn_docs_needed = False
    aclnn_docs_source = ''
    
    if aclnn_type in ['aclnn', 'aclnn_inner']:
        aclnn_docs_needed = True
        aclnn_docs_source = 'auto'
    elif aclnn_manual:
        aclnn_docs_needed = True
        aclnn_docs_source = 'manual'
    
    aclnn_docs_status = 'complete' if aclnn_docs_exists else 'missing'
    if not aclnn_docs_needed:
        aclnn_docs_status = 'not_needed'
    
    placeholder_doc = False
    if aclnn_docs_exists and not aclnn_docs_needed:
        if placeholder_in_progress:
            aclnn_docs_status = 'in_progress_placeholder'
        else:
            placeholder_doc = True
    
    return {
        'name': op_name,
        'path': op_path,
        'aclnn_type': aclnn_type or 'unknown',
        'aclnn_manual': aclnn_manual,
        'readme_exists': readme_exists,
        'readme_needed': readme_needed,
        'readme_status': readme_status,
        'has_source': has_source,
        'aclnn_docs_exists': aclnn_docs_exists,
        'aclnn_docs_needed': aclnn_docs_needed,
        'aclnn_docs_source': aclnn_docs_source,
        'aclnn_docs_status': aclnn_docs_status,
        'placeholder_doc': placeholder_doc,
        'placeholder_in_progress': placeholder_in_progress,
        'placeholder_reason': placeholder_reason,
    }


def generate_report(results, repo_type, output_path):
    """生成 Markdown 报告"""
    date_str = datetime.now().strftime('%Y-%m-%d')
    
    readme_missing = [r for r in results if r['readme_status'] == 'missing']
    readme_complete = [r for r in results if r['readme_status'] == 'complete']
    
    aclnn_missing = [r for r in results if r['aclnn_docs_status'] == 'missing']
    aclnn_complete = [r for r in results if r['aclnn_docs_status'] == 'complete']
    aclnn_not_needed = [r for r in results if r['aclnn_docs_status'] == 'not_needed']
    aclnn_in_progress = [r for r in results if r['aclnn_docs_status'] == 'in_progress_placeholder']
    placeholder_docs = [r for r in results if r['placeholder_doc']]
    
    report = f"""# {repo_type} 仓库算子文档完备性分析报告

**扫描时间**: {date_str}  
**仓库路径**: `{repo_type}/`  
**扫描范围**: 单算子-资料完备性（README.md + aclnn API文档）

---

## 一、判断规则

### 1.1 README.md 判断规则

每个算子目录都应有 `README.md`（必选）：

| 场景 | README内容要求 |
|-----|---------------|
| 有算子源码（存在 op_host/op_kernel 等目录） | 介绍算子规格：功能说明、输入输出、数据类型支持等 |
| 无算子源码（仅有空目录结构） | 固定一句话引导用户贡献算子源码 |

### 1.2 aclnn API文档判断规则

**核心判断依据**：仅看 `ACLNNTYPE` 和 `op_api` 目录

| 判断条件 | aclnn来源 | 是否需要docs/aclnn*.md |
|---------|----------|----------------------|
| `ACLNNTYPE=aclnn` 或 `aclnn_inner` | CMake自动生成 | ✅ 必须有 |
| `ACLNNTYPE=aclnn_exclude` + `op_api`目录有`aclnn_xxx.cpp/h` | 手动实现 | ✅ 必须有 |
| `ACLNNTYPE=aclnn_exclude` + `op_api`目录无`aclnn_xxx` | 无aclnn接口 | ❌ 无需 |

**关键区分**：
- `aclnn_xxx.cpp/h`：aclnn 接口实现文件 → 需要文档
- `xxx.cpp/h`（无 aclnn_ 前缀）：L0 接口实现 → 不是 aclnn，无需文档

**注意**：`ascendc_config.json` 中的 `auto_sync` 字段**不决定** aclnn 是否生成，仅控制二进制包同步行为。

---

## 二、扫描统计

### 2.1 总体统计

| 检查项 | 算子总数 | 完备数 | 缺失数 | 无需数 | 整改中 |
|-------|---------|--------|--------|--------|--------|
| README.md | {len(results)} | {len(readme_complete)} | {len(readme_missing)} | 0 | 0 |
| aclnn API文档 | {len(results)} | {len(aclnn_complete)} | {len(aclnn_missing)} | {len(aclnn_not_needed)} | {len(aclnn_in_progress)} |

### 2.2 问题分布

| 问题类型 | 数量 | 严重程度 |
|---------|------|---------|
| README.md缺失 | {len(readme_missing)} | 中等 |
| aclnn API文档缺失 | {len(aclnn_missing)} | 严重 |
| 不应存在的占位文档 | {len(placeholder_docs)} | 低（待清理） |

---

## 三、README.md 完备性详情

### 3.1 缺失列表（{len(readme_missing)}个）

| 序号 | 算子路径 | 有算子源码 | 需补充内容 |
|-----|---------|-----------|----------|
"""
    
    for i, r in enumerate(readme_missing, 1):
        source_status = '有' if r['has_source'] else '无'
        supplement = '算子功能说明、输入输出规格' if r['has_source'] else '引导用户贡献算子源码'
        report += f"| {i} | `{r['path']}` | {source_status} | {supplement} |\n"
    
    report += f"""
### 3.2 完备列表（{len(readme_complete)}个）

以下算子 README.md 完备，略。

---

## 四、aclnn API文档完备性详情

### 4.1 缺失列表（{len(aclnn_missing)}个）

**判定依据**：需要 aclnn 文档但缺少

| 序号 | 算子路径 | ACLNNTYPE | aclnn来源 | 建议文档路径 |
|-----|---------|-----------|----------|-------------|
"""
    
    for i, r in enumerate(aclnn_missing, 1):
        # 生成建议文档名（PascalCase）
        doc_name = r['name'].replace('_', ' ').title().replace(' ', '')
        doc_name = f'aclnn{doc_name}.md'
        source = '自动生成' if r['aclnn_docs_source'] == 'auto' else '手动实现'
        report += f"| {i} | `{r['path']}` | {r['aclnn_type']} | {source} | `docs/{doc_name}` |\n"
    
    if placeholder_docs:
        report += f"""
### 4.2 不应存在的占位文档（{len(placeholder_docs)}个）

**判定依据**：无需 aclnn 文档但存在占位文档（内容为空或无实际意义）

| 序号 | 算子路径 | ACLNNTYPE | op_api/aclnn | 问题 |
|-----|---------|-----------|-------------|-----|
"""
        for i, r in enumerate(placeholder_docs, 1):
            manual_status = '有' if r['aclnn_manual'] else '无'
            report += f"| {i} | `{r['path']}` | {r['aclnn_type']} | {manual_status} | 不应存在占位文档 |\n"
    
    if aclnn_in_progress:
        report += f"""
### 4.3 整改中的占位文档（{len(aclnn_in_progress)}个）✅ 非问题

**判定依据**：文档内容包含占位关键词，或文档很短且有跳转链接，表示接口还未上线

| 序号 | 算子路径 | ACLNNTYPE | 匹配特征 |
|-----|---------|-----------|---------|
"""
        for i, r in enumerate(aclnn_in_progress, 1):
            reason = r.get('placeholder_reason', '未知')
            report += f"| {i} | `{r['path']}` | {r['aclnn_type']} | {reason} |\n"
    
    report += f"""
### 4.4 完备列表（{len(aclnn_complete)}个）

以下算子 aclnn API文档完备，略。

### 4.5 无需aclnn文档列表（{len(aclnn_not_needed)}个）

**判定依据**：`ACLNNTYPE=aclnn_exclude` + 无 `op_api/aclnn_xxx`

| 序号 | 算子路径 | ACLNNTYPE | 说明 |
|-----|---------|-----------|-----|
"""
    
    for i, r in enumerate(aclnn_not_needed, 1):
        report += f"| {i} | `{r['path']}` | {r['aclnn_type']} | 无aclnn实现 |\n"
    
    report += """
---

## 五、修复建议

### 5.1 README.md 补充模板

有源码算子应包含：
- 算子功能说明
- 输入/输出规格
- 支持的数据类型
- 支持的平台

### 5.2 aclnn API文档补充模板

参考现有完备文档格式，包含：
1. 功能说明
2. 产品支持情况
3. 函数原型
4. 参数说明
5. 返回值说明
6. 约束与限制
7. 调用示例

---

**报告路径**: `reports/{date}/{repo}/op-doc-completeness_report_{time}.md`
""".format(date=datetime.now().strftime('%Y%m%d'), repo=repo_type, time=datetime.now().strftime('%H%M%S'))
    
    # 写入文件
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(report)
    
    return report


def main():
    args = parse_args()
    
    repo_root, detection_method = get_repo_root(args.repo, args.repo_root)
    output_path = get_output_path(args.repo, args.output)
    
    print(f"仓库类型: {args.repo}")
    print(f"仓库根目录: {repo_root}")
    print(f"检测方法: {detection_method}")
    print(f"输出文件: {output_path}")
    print()
    
    # 扫描算子目录
    operator_dirs = find_operator_dirs(repo_root)
    print(f"找到 {len(operator_dirs)} 个算子目录")
    print()
    
    # 分析每个算子
    results = []
    for op_dir in operator_dirs:
        result = analyze_operator(op_dir, repo_root)
        results.append(result)
    
    # 生成报告
    report = generate_report(results, args.repo, output_path)
    
    print("扫描完成！")
    print()
    print("统计摘要:")
    
    readme_missing = [r for r in results if r['readme_status'] == 'missing']
    aclnn_missing = [r for r in results if r['aclnn_docs_status'] == 'missing']
    aclnn_not_needed = [r for r in results if r['aclnn_docs_status'] == 'not_needed']
    aclnn_in_progress = [r for r in results if r['aclnn_docs_status'] == 'in_progress_placeholder']
    placeholder_docs = [r for r in results if r['placeholder_doc']]
    
    print(f"| 检查项 | 算子总数 | 完备数 | 缺失数 | 无需数 | 整改中 |")
    print(f"|-------|---------|--------|--------|--------|--------|")
    print(f"| README.md | {len(results)} | {len(results) - len(readme_missing)} | {len(readme_missing)} | 0 | 0 |")
    print(f"| aclnn API文档 | {len(results)} | {len(results) - len(aclnn_missing) - len(aclnn_not_needed) - len(aclnn_in_progress)} | {len(aclnn_missing)} | {len(aclnn_not_needed)} | {len(aclnn_in_progress)} |")
    print()
    print(f"README 缺失: {len(readme_missing)} 个")
    print(f"aclnn 文档缺失: {len(aclnn_missing)} 个")
    print(f"整改中的占位文档: {len(aclnn_in_progress)} 个 ✅ 非问题")
    print(f"不应存在的占位文档: {len(placeholder_docs)} 个")
    print()
    print(f"报告已生成: {output_path}")


if __name__ == '__main__':
    main()