#!/usr/bin/env python3
"""
3D 卷积反向算子 TTK CSV → 标准 aclnn 52 列 xlsx 模板转换器

修复了官方 format_conversionpy_ttktoaclnn.py 的若干 bug：
- attr 含逗号的列表值不再被截断为 [1
- output_mask 可强制覆盖（--force-output-mask）
- 输出列名不再带 .1/.2 后缀
- output_tensor_format 拼写按官方模板对齐为 output_tensor_formate

适用：3D 卷积反向算子（NCDHW × 3 input + NCDHW + NCDHW + ND output + 9 attrs）

用法：
    python convert_to_xlsx_template.py \
        --testcases-dir tests/st/testcases/ \
        --aclnn-name aclnnConvolutionBackward \
        --output tests/st/testcases/aclnnConvolutionBackward_3D.xlsx \
        --bin-dir /npu/traindata/aclnnConvolutionBackward/Conv3DBackward \
        --force-output-mask "False,True,False"
"""
import argparse
import ast
import csv
import json
import re
import sys
from pathlib import Path

try:
    from openpyxl import Workbook
except ImportError:
    print("[ERROR] openpyxl 未安装，请先 pip install openpyxl", file=sys.stderr)
    sys.exit(1)

DTYPE_MAP = {
    'float16': 'fp16', 'float32': 'fp32', 'bfloat16': 'bf16', 'float': 'fp32',
    'int64': 'int64', 'int32': 'int32', 'int8': 'int8', 'uint8': 'uint8',
    'bool': 'bool',
}

# 精度容忍度配置（来源：aclnn标准用例模板.xlsx）
# key = (输出dtype简写, cubeMathType)
# fp32 + cubeMathType=3 (hfloat32) 走低精度计算，容忍度与 fp16 一致
PRECISION_TOLERANCE_MAP = {
    ('fp16', 0): '((0.001,0.001,999999,0.001,0),)',
    ('fp16', 1): '((0.001,0.001,999999,0.001,0),)',
    ('fp16', 2): '((0.001,0.001,999999,0.001,0),)',
    ('bf16', 0): '((0.001,0.001,999999,0.001,0),)',
    ('bf16', 1): '((0.001,0.001,999999,0.001,0),)',
    ('bf16', 2): '((0.001,0.001,999999,0.001,0),)',
    ('fp32', 0): '((0.0001,0.0001,999999,0.001,1),)',
    ('fp32', 1): '((0.0001,0.0001,999999,0.001,1),)',
    ('fp32', 2): '((0.0001,0.0001,999999,0.001,1),)',
    ('fp32', 3): '((0.001,0.001,999999,0.001,0),)',
}

# 标准 54 列模板表头（与 aclnn标准用例模板.xlsx 严格对齐；含 red_range / output_tensor_range 两列占位）
HEADER = [
    'aclnn_name', 'case_name', 'bin_dir', 'genetic', 'precision_mode', 'precision_tolerance',
    'red_range',
    'input_tensor_shape', 'input_tensor_range', 'input_tensor_dtype', 'input_tensor_format',
    'input_tensor_type', 'input_tensor_index',
    'output_tensor_shape', 'output_tensor_range',
    'output_tensor_dtype', 'output_tensor_formate', 'output_tensor_type',
    'attr1_name', 'attr1_type', 'attr1_dtype', 'attr1_value',
    'attr2_name', 'attr2_type', 'attr2_dtype', 'attr2_value',
    'attr3_name', 'attr3_type', 'attr3_dtype', 'attr3_value',
    'attr4_name', 'attr4_type', 'attr4_dtype', 'attr4_value',
    'attr5_name', 'attr5_type', 'attr5_dtype', 'attr5_value',
    'attr6_name', 'attr6_type', 'attr6_dtype', 'attr6_value',
    'attr7_name', 'attr7_type', 'attr7_dtype', 'attr7_value',
    'attr8_name', 'attr8_type', 'attr8_dtype', 'attr8_value',
    'attr9_name', 'attr9_type', 'attr9_dtype', 'attr9_value',
]

# 9 个 attr 的固定顺序（卷积反向标准）
ATTR_SPEC = [
    ('bias_sizes',     'int_array',  None),
    ('stride',         'int_array',  None),
    ('dilation',       'int_array',  None),
    ('padding',        'int_array',  None),
    ('transposed',     'buildins',   'bool'),
    ('output_padding', 'int_array',  None),
    ('groups',         'buildins',   'int64_t'),
    ('output_mask',    'bool_array', None),
    ('cube_math_type', 'buildins',   'int8_t'),
]


def parse_tuple(s):
    """解析 python tuple 字符串（含尾逗号、float("nan") 占位符）。"""
    s2 = re.sub(r'float\("([^"]+)"\)', r'"\1"', s)
    s2 = re.sub(r',\s*\)', ')', s2)
    return ast.literal_eval(s2)


def parse_attrs(s):
    """解析 attributes 字段（json-like，含 nan / Python bool）。"""
    s2 = s.replace('False', 'false').replace('True', 'true').replace('nan', 'null')
    return json.loads(s2)


def parse_ranges(s):
    """解析 input_data_ranges。"""
    if not s:
        return []
    s2 = re.sub(r'float\("([^"]+)"\)', r'"\1"', s)
    s2 = re.sub(r',\s*\)', ')', s2)
    try:
        t = ast.literal_eval(s2)
    except Exception:
        return []
    out = []
    for r in t:
        nr = []
        for v in r:
            nr.append("'%s'" % v if isinstance(v, str) else v)
        out.append(nr)
    return out


def fmt_shape_list(shapes):
    parts = []
    for s in shapes:
        if isinstance(s, (list, tuple)):
            parts.append('[' + ','.join(str(x) for x in s) + ']')
        elif isinstance(s, int):
            parts.append('[' + str(s) + ']')
        else:
            parts.append(repr(s))
    return '[' + ','.join(parts) + ']'


def fmt_range_list(ranges):
    parts = []
    for r in ranges:
        items = []
        for v in r:
            if isinstance(v, str) and v.startswith("'"):
                items.append(v)
            else:
                items.append(str(v))
        parts.append('(' + ','.join(items) + ')')
    return '[' + ','.join(parts) + ']'


def fmt_dtype_list(dts):
    return '[' + ','.join("'%s'" % DTYPE_MAP.get(d, d) for d in dts) + ']'


def fmt_fmt_list(fs):
    return '[' + ','.join("'%s'" % f for f in fs) + ']'


def fmt_type_list(n):
    return '[' + ','.join(["'tensor'"] * n) + ']'


def fmt_intarr(v):
    if v is None:
        return '[]'
    return '[' + ','.join(str(x) for x in v) + ']'


def convert_row(row, aclnn_name, bin_dir, force_output_mask=None):
    """单条 TTK CSV 行 → 52 列模板行。"""
    name = row['testcase_name']
    shapes = parse_tuple(row['tensor_view_shapes'])
    dtypes = parse_tuple(row['tensor_dtypes'])
    fmts = parse_tuple(row['tensor_formats'])
    attrs = parse_attrs(row['attributes'])
    ranges = parse_ranges(row.get('input_data_ranges', '') or '')
    prec_t = row.get('precision_tolerances', '') or ''

    in_shapes = shapes[0:3]
    out_shapes = shapes[3:6]
    in_dtypes = dtypes[0:3]
    out_dtypes = dtypes[3:6]
    # 3D 卷积反向：输入恒为 NCDHW×3，输出 = NCDHW + NCDHW + ND
    in_fmts = ['NCDHW', 'NCDHW', 'NCDHW']
    out_fmts = ['NCDHW', 'NCDHW', 'ND']

    # 根据输出 dtype + cubeMathType 查表确定精度容忍度
    cmt = int(attrs.get('cubeMathType') if attrs.get('cubeMathType') is not None else 0)
    if not prec_t or prec_t.strip() in ('()', '((),)', ''):
        out_dt_short = DTYPE_MAP.get(out_dtypes[0], out_dtypes[0])
        prec_t = PRECISION_TOLERANCE_MAP.get(
            (out_dt_short, cmt),
            '((0.001,0.001,999999,0.001,0),)',
        )

    if force_output_mask is not None:
        attrs['outputMask'] = force_output_mask

    out = {h: '' for h in HEADER}
    out['aclnn_name'] = aclnn_name
    out['case_name'] = name
    out['bin_dir'] = bin_dir
    out['precision_mode'] = '0'
    out['precision_tolerance'] = prec_t
    out['input_tensor_shape'] = fmt_shape_list(in_shapes)
    out['input_tensor_range'] = fmt_range_list(ranges) if ranges else ''
    out['input_tensor_dtype'] = fmt_dtype_list(in_dtypes)
    out['input_tensor_format'] = fmt_fmt_list(in_fmts)
    out['input_tensor_type'] = fmt_type_list(3)
    out['output_tensor_shape'] = fmt_shape_list(out_shapes)
    out['output_tensor_dtype'] = fmt_dtype_list(out_dtypes)
    out['output_tensor_formate'] = fmt_fmt_list(out_fmts)
    out['output_tensor_type'] = fmt_type_list(3)

    attr_src = {
        'bias_sizes': attrs.get('biasSizes'),
        'stride': attrs.get('stride'),
        'dilation': attrs.get('dilation'),
        'padding': attrs.get('padding'),
        'transposed': attrs.get('transposed'),
        'output_padding': attrs.get('outputPadding'),
        'groups': attrs.get('groups') if attrs.get('groups') is not None else 1,
        'output_mask': attrs.get('outputMask'),
        'cube_math_type': attrs.get('cubeMathType') if attrs.get('cubeMathType') is not None else 0,
    }
    for i, (nm, tp, dt) in enumerate(ATTR_SPEC, 1):
        v = attr_src[nm]
        if nm == 'transposed':
            val = 'TRUE' if v else 'FALSE'
        elif nm == 'groups':
            val = str(int(v))
        elif nm == 'cube_math_type':
            val = str(int(v))
        elif nm == 'output_mask':
            val = '[' + ','.join('True' if x else 'False' for x in v) + ']'
        else:
            val = fmt_intarr(v)
        out[f'attr{i}_name'] = nm
        out[f'attr{i}_type'] = tp
        out[f'attr{i}_dtype'] = dt if dt is not None else ''
        out[f'attr{i}_value'] = val
    return [out[h] for h in HEADER]


def find_csvs(testcases_dir):
    """查找目录下 L0/L1/L2 三个 CSV。"""
    p = Path(testcases_dir)
    csvs = {}
    for level in ('l0', 'l1', 'l2'):
        for f in p.glob(f'*_{level}_*.csv'):
            csvs[level.upper()] = f
            break
    return csvs


def main():
    ap = argparse.ArgumentParser(description='3D 卷积反向 TTK CSV → 标准 52 列 xlsx')
    ap.add_argument('--testcases-dir', required=True, help='含 L0/L1/L2 CSV 的目录')
    ap.add_argument('--aclnn-name', required=True,
                    help='算子接口名（本 skill 仅支持 aclnnConvolutionBackward）')
    ap.add_argument('--output', required=True, help='输出 xlsx 路径')
    ap.add_argument('--bin-dir', default='', help='写入 bin_dir 列的字符串')
    ap.add_argument('--force-output-mask', default=None,
                    help='强制覆盖所有用例的 output_mask，格式如 "False,True,False"。不传则保留原值')
    args = ap.parse_args()

    if not args.aclnn_name.startswith('aclnnConvolutionBackward'):
        print(f'[ERROR] 本 skill 仅支持 aclnnConvolutionBackward 接口，收到: {args.aclnn_name}\n'
              f'其它卷积反向接口请使用 ascendc-st-design 通用流程。',
              file=sys.stderr)
        sys.exit(2)

    force_mask = None
    if args.force_output_mask:
        force_mask = [s.strip().lower() == 'true' for s in args.force_output_mask.split(',')]
        assert len(force_mask) == 3, 'output_mask 长度必须为 3'

    csvs = find_csvs(args.testcases_dir)
    if not csvs:
        print(f'[ERROR] {args.testcases_dir} 下未找到 L0/L1/L2 CSV', file=sys.stderr)
        sys.exit(2)

    wb = Workbook()
    wb.remove(wb.active)
    total = 0
    for level in ('L0', 'L1', 'L2'):
        if level not in csvs:
            print(f'[WARN] 缺少 {level} CSV，跳过')
            continue
        csv_path = csvs[level]
        ws = wb.create_sheet(f'{args.aclnn_name}_{level}')
        ws.append(HEADER)
        cnt = 0
        with open(csv_path, 'r', encoding='utf-8') as f:
            for row in csv.DictReader(f):
                try:
                    ws.append(convert_row(row, args.aclnn_name, args.bin_dir, force_mask))
                    cnt += 1
                except Exception as e:
                    print(f'[WARN] {level} {row.get("testcase_name")}: {e}', file=sys.stderr)
        print(f'[INFO] {level} sheet 写入 {cnt} 条 (源: {csv_path.name})')
        total += cnt
    wb.save(args.output)
    print(f'[INFO] 已保存 {args.output}（共 {total} 条用例）')


if __name__ == '__main__':
    main()
