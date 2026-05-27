#!/usr/bin/env python3
"""STC 用例格式验证脚本

检查 Python 字典格式的 STC 用例文件是否符合规范。

用法：
    python validate_stc_cases.py <用例文件路径>

检查项：
    1. 所有参数值是否用列表包裹
    2. 列表类参数是否用双层列表包裹
    3. GQA 场景 N1%N2 是否整除
    4. TND 场景是否缺少 cu_seqlens
    5. PA 场景是否缺少 block_size/seqused_kv
    6. cu_seqlens 长度是否等于 B+1
    7. seqused 长度是否等于 B
    8. mask_mode 值是否在有效范围内
    9. Dtype 值是否为字符串格式
"""

import ast
import sys
import os
import importlib.util


LIST_PARAMS = {
    'cu_seqlens_q', 'cu_seqlens_kv', 'seqused_q', 'seqused_kv',
    'block_table_shape',
}

VALID_MASK_MODES = {0, 1, 2, 3, 4, 5, 6, 7, 8}

VALID_DTYPES = {'fp16', 'bf16', 'float32', 'float16', 'bfloat16', 'int32', 'int8'}

VALID_LAYOUT_Q = {'BNSD', 'BSND', 'TND'}
VALID_LAYOUT_KV = {'BNSD', 'BSND', 'TND', 'PA_BBND', 'PA_BNBD', 'PA_NZ'}
VALID_LAYOUT_OUT = {'BNSD', 'BSND', 'TND'}


def validate_stc_cases(cases_dict):
    errors = []
    warnings = []

    for name, case in cases_dict.items():
        # 1. 列表包裹检查
        for key, val in case.items():
            if not isinstance(val, list):
                errors.append(f"[{name}] {key}={val} 未用列表包裹")

        # 2. 双层列表检查（列表类参数）
        for param in LIST_PARAMS:
            if param in case:
                val = case[param]
                if isinstance(val, list) and len(val) > 0:
                    if not isinstance(val[0], list):
                        errors.append(f"[{name}] {param} 未用双层列表包裹（应为 [[...]]）")

        # 3. GQA 整除检查
        n1 = case.get('N1', [None])
        n2 = case.get('N2', [None])
        if isinstance(n1, list) and isinstance(n2, list):
            n1_val = n1[0]
            n2_val = n2[0] if n2[0] is not None else n1_val
            if n1_val is not None and n2_val is not None and n2_val < n1_val:
                if n1_val % n2_val != 0:
                    errors.append(f"[{name}] GQA 不整除: N1={n1_val} N2={n2_val}, N1%N2={n1_val%n2_val}")

        # 4. TND 联动检查
        layout_q = case.get('layout_q', [''])
        if isinstance(layout_q, list) and layout_q[0] == 'TND':
            if 'cu_seqlens_q' not in case:
                errors.append(f"[{name}] TND 缺少 cu_seqlens_q")
            if 'cu_seqlens_kv' not in case:
                errors.append(f"[{name}] TND 缺少 cu_seqlens_kv")
            if 'B' in case:
                warnings.append(f"[{name}] TND 场景不应手动指定 B（从 cu_seqlens 推导）")

        # 5. PA 联动检查
        layout_kv = case.get('layout_kv', [''])
        if isinstance(layout_kv, list) and isinstance(layout_kv[0], str) and layout_kv[0].startswith('PA_'):
            if 'block_size' not in case:
                errors.append(f"[{name}] PA 缺少 block_size")
            if 'seqused_kv' not in case:
                errors.append(f"[{name}] PA 缺少 seqused_kv")
            if 'block_table_shape' not in case:
                warnings.append(f"[{name}] PA 缺少 block_table_shape")

        # 6. cu_seqlens 长度检查
        if 'cu_seqlens_q' in case:
            cu = case['cu_seqlens_q']
            if isinstance(cu, list) and len(cu) > 0 and isinstance(cu[0], list):
                b = case.get('B', [None])
                if isinstance(b, list) and b[0] is not None:
                    if len(cu[0]) != b[0] + 1:
                        errors.append(f"[{name}] cu_seqlens_q 长度 {len(cu[0])} != B+1={b[0]+1}")

        if 'cu_seqlens_kv' in case:
            cu = case['cu_seqlens_kv']
            if isinstance(cu, list) and len(cu) > 0 and isinstance(cu[0], list):
                b = case.get('B', [None])
                if isinstance(b, list) and b[0] is not None:
                    if len(cu[0]) != b[0] + 1:
                        errors.append(f"[{name}] cu_seqlens_kv 长度 {len(cu[0])} != B+1={b[0]+1}")

        # 7. seqused 长度检查
        for param in ('seqused_q', 'seqused_kv'):
            if param in case:
                val = case[param]
                if isinstance(val, list) and len(val) > 0 and isinstance(val[0], list):
                    b = case.get('B', [None])
                    if isinstance(b, list) and b[0] is not None:
                        if len(val[0]) != b[0]:
                            errors.append(f"[{name}] {param} 长度 {len(val[0])} != B={b[0]}")

        # 8. mask_mode 值检查
        mask = case.get('mask_mode', [None])
        if isinstance(mask, list) and mask[0] is not None:
            if mask[0] not in VALID_MASK_MODES:
                errors.append(f"[{name}] mask_mode={mask[0]} 不在有效范围 {VALID_MASK_MODES} 内")

        # 9. Dtype 格式检查
        dtype = case.get('Dtype', [None])
        if isinstance(dtype, list) and dtype[0] is not None:
            if not isinstance(dtype[0], str):
                errors.append(f"[{name}] Dtype={dtype[0]} 应为字符串（如 'fp16'、'bf16'），而非 torch 类型")

        # 10. layout 格式检查
        for param, valid_set in [('layout_q', VALID_LAYOUT_Q), ('layout_kv', VALID_LAYOUT_KV), ('layout_out', VALID_LAYOUT_OUT)]:
            if param in case:
                val = case[param]
                if isinstance(val, list) and val[0] is not None:
                    if val[0] not in valid_set:
                        errors.append(f"[{name}] {param}={val[0]} 不在有效范围 {valid_set} 内")

        # 11. mask_mode=0(BAND) 时需 winLeft/winRight
        if isinstance(mask, list) and mask[0] == 0:
            if 'winLeft' not in case or 'winRight' not in case:
                warnings.append(f"[{name}] mask_mode=0(BAND) 缺少 winLeft/winRight")

        # 12. shape 合理性检查
        b_val = case.get('B', [None])
        n1_val = case.get('N1', [None])
        s1_val = case.get('S1', [None])
        d_val = case.get('D', [None])
        if all(isinstance(v, list) and v[0] is not None for v in [b_val, n1_val, s1_val, d_val]):
            total_elements = b_val[0] * n1_val[0] * s1_val[0] * d_val[0]
            if s1_val[0] > 1 and total_elements > 50_000_000:
                warnings.append(f"[{name}] Prefill 总元素量 {total_elements/1e6:.1f}M > 50M 建议上限")
            elif s1_val[0] == 1 and total_elements > 100_000:
                warnings.append(f"[{name}] Decode 总元素量 {total_elements} > 100K/batch 建议上限")

    return errors, warnings


def load_cases_from_file(filepath):
    """从 Python 文件加载 STC 用例字典"""
    spec = importlib.util.spec_from_file_location("stc_cases", filepath)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    # 尝试多种变量名
    for var_name in ('TestCases', 'TestCasesFIA', 'TestCasesFA', 'TestCasesFIA_BNSD_D64'):
        if hasattr(module, var_name):
            return getattr(module, var_name)

    # 搜索模块中的字典属性
    for attr_name in dir(module):
        attr = getattr(module, attr_name)
        if isinstance(attr, dict) and attr_name.startswith('Test'):
            return attr

    raise ValueError(f"文件 {filepath} 中未找到 TestCases 相关变量")


def main():
    if len(sys.argv) < 2:
        print("用法: python validate_stc_cases.py <用例文件路径>")
        sys.exit(1)

    filepath = sys.argv[1]
    if not os.path.exists(filepath):
        print(f"文件不存在: {filepath}")
        sys.exit(1)

    try:
        cases = load_cases_from_file(filepath)
    except Exception as e:
        print(f"加载文件失败: {e}")
        sys.exit(1)

    print(f"加载 {len(cases)} 个用例，开始验证...\n")

    errors, warnings = validate_stc_cases(cases)

    if errors:
        print(f"❌ 发现 {len(errors)} 个错误:")
        for err in errors:
            print(f"  {err}")
        print()

    if warnings:
        print(f"⚠️  发现 {len(warnings)} 个警告:")
        for warn in warnings:
            print(f"  {warn}")
        print()

    if not errors and not warnings:
        print("✅ 所有用例格式合规，无错误无警告")
    elif not errors:
        print(f"✅ 无错误，有 {len(warnings)} 个警告建议修正")

    sys.exit(0 if not errors else 1)


if __name__ == '__main__':
    main()