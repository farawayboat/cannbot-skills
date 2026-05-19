#!/usr/bin/env python3
"""
模板特化完整性检查脚本
用途：自动检查所有 dtype 是否有完整的模板特化

实战案例：
    matmulreducescatterv2 BF16精度问题根因是 BiasType<bfloat16_t> 特化缺失
    此脚本可在开发阶段自动发现此类问题

使用方法：
    python check_template_specialization.py [code_root_dir]

示例：
    python check_template_specialization.py ./ops-transformer/mc2/matmul_reduce_scatter_v2
"""

import os
import re
import glob
import sys
from typing import Dict, List, Set

SUPPORTED_DTYPES = [
    'half',
    'bfloat16_t',
    'float',
    'int8_t',
    'int32_t',
]

COMMON_TEMPLATES = [
    'BiasType',
    'OffsetType',
    'ScaleType',
    'DtypeTraits',
]


class TemplateSpecializationChecker:
    def __init__(self, code_root: str):
        self.code_root = code_root
        self.specializations: Dict[str, Dict[str, str]] = {}
        self.default_templates: Dict[str, str] = {}

    def scan_files(self) -> List[str]:
        patterns = [
            os.path.join(self.code_root, '**/*.h'),
            os.path.join(self.code_root, '**/*.cpp'),
        ]
        files = []
        for p in patterns:
            files.extend(glob.glob(p, recursive=True))
        return files

    def extract_specializations(self, file_path: str):
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()

        pattern = r'template\s*<>\s*struct\s+(\w+)\s*<\s*(\w+)\s*>'
        for template_name, dtype in re.findall(pattern, content):
            if template_name in COMMON_TEMPLATES and dtype in SUPPORTED_DTYPES:
                self.specializations.setdefault(template_name, {})
                self.specializations[template_name][dtype] = file_path

        default_pattern = r'template\s*<[^>]*>\s*struct\s+(\w+)\s*\{[^}]*using\s+type\s*='
        for template_name in re.findall(default_pattern, content):
            if template_name in COMMON_TEMPLATES:
                self.default_templates[template_name] = file_path

    def check_completeness(self) -> Dict[str, List[str]]:
        missing = {}
        for template_name in COMMON_TEMPLATES:
            if template_name not in self.specializations:
                missing[template_name] = SUPPORTED_DTYPES.copy()
                continue
            existing = set(self.specializations[template_name].keys())
            missing_dtypes = [dt for dt in SUPPORTED_DTYPES if dt not in existing]
            if missing_dtypes:
                missing[template_name] = missing_dtypes
        return missing

    def generate_fix(self, template_name: str, missing_dtypes: List[str]) -> str:
        fixes = []
        for dtype in missing_dtypes:
            fixes.append(f"""
template <>
struct {template_name}<{dtype}> {{
    using type = {dtype};
};
""")
        return '\n'.join(fixes)

    def run(self) -> bool:
        print("=" * 60)
        print("模板特化完整性检查")
        print("=" * 60)

        files = self.scan_files()
        print(f"\n扫描目录: {self.code_root}")
        print(f"找到文件: {len(files)} 个")

        for f in files:
            self.extract_specializations(f)

        print("\n已发现特化:")
        for template_name, dtype_files in self.specializations.items():
            print(f"\n{template_name}:")
            for dtype, file_path in dtype_files.items():
                rel = os.path.relpath(file_path, self.code_root)
                print(f"  {dtype}: {rel}")

        if self.default_templates:
            print("\n默认模板:")
            for template_name, file_path in self.default_templates.items():
                rel = os.path.relpath(file_path, self.code_root)
                print(f"  {template_name}: {rel}")

        missing = self.check_completeness()

        print("\n" + "=" * 60)
        print("检查结果")
        print("=" * 60)

        if not missing:
            print("所有模板特化完整")
            return True

        print("\n发现缺失:")
        for template_name, missing_dtypes in missing.items():
            print(f"\n{template_name} 缺少: {missing_dtypes}")
            print("\n修复建议:")
            print(self.generate_fix(template_name, missing_dtypes))

        if 'bfloat16_t' in str(missing):
            print("\n" + "=" * 60)
            print("重要提示: bfloat16_t 特化缺失")
            print("=" * 60)
            print("""
这是最常见的精度问题根因！
案例: matmulreducescatterv2 BF16精度问题
原因: BiasType<bfloat16_t> 特化缺失 -> 类型推导为 float
""")

        return False


def main():
    if len(sys.argv) < 2:
        code_root = os.getcwd()
    else:
        code_root = sys.argv[1]

    if not os.path.exists(code_root):
        print(f"错误: 目录不存在 {code_root}")
        sys.exit(1)

    checker = TemplateSpecializationChecker(code_root)
    success = checker.run()
    sys.exit(0 if success else 1)


if __name__ == '__main__':
    main()