#!/usr/bin/env python3
#
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
#
"""
TTK CSV格式转换为ACLNN Excel格式脚本

功能：
1. 单文件模式：转换单个CSV文件到Excel（支持L0/L1/L2级别）
2. 合并模式：读取目录下所有L0/L1/L2 CSV文件，合并到一个L3 Excel的多sheet（推荐）
3. 输出符合aclnn_operator_test_case_skill.md规范的Excel文件

级别说明：
    L0: 门槛用例（核心功能直通）
    L1: 功能/精度用例（参数组合测试）
    L2: 异常用例（边界和错误场景）
    L3: 合并输出（包含L0+L1+L2，aclnnfuzz框架使用）

推荐使用方式：
    python format_conversionpy_ttktoaclnn.py testcases_dir/ output.xlsx --merge --aclnn-name aclnnAddr

TTK CSV字段：
    testcase_name, api_name, tensor_view_shapes, tensor_dtypes, scalar_dtypes,
    attributes, output_tensor_indexes, precision_tolerances, absolute_precision,
    input_data_ranges, scalar_data_ranges, tensor_list_distribution

ACLNN Excel字段：
    aclnn_name, case_name, bin_dir, genetic, precision_mode, precision_tolerance, red_range,
    input_tensor_shape, input_tensor_range, input_tensor_dtype, input_tensor_format,
    input_tensor_type, input_tensor_index, output_tensor_shape, output_tensor_range,
    output_tensor_dtype, output_tensor_format, output_tensor_type,
    attr_name, attr_type, attr_dtype, attr_value（可能有多个编号）
"""

import argparse
import sys
import json
import re
import pandas as pd
from pathlib import Path
from ast import literal_eval
from typing import Dict, List, Any, Tuple, Optional
import glob


DTYPE_MAPPING = {
    'float32': 'fp32',
    'float16': 'fp16',
    'float64': 'fp64',
    'bfloat16': 'bf16',
    'int32': 'int32',
    'int64': 'int64',
    'int16': 'int16',
    'int8': 'int8',
    'uint8': 'uint8',
    'uint16': 'uint16',
    'uint32': 'uint32',
    'uint64': 'uint64',
    'bool': 'bool',
    'complex64': 'complex64',
    'complex128': 'complex128',
}


ATTR_TYPE_MAPPING = {
    'float': 'scalar',
    'float16': 'scalar',
    'bfloat16': 'scalar',
    'float32': 'scalar',
    'float64': 'scalar',
    'double': 'scalar',
    'int': 'buildins',
    'int8': 'buildins',
    'int16': 'buildins',
    'int32': 'buildins',
    'int64': 'buildins',
    'int8_t': 'buildins',
    'int16_t': 'buildins',
    'int32_t': 'buildins',
    'int64_t': 'buildins',
    'uint8': 'buildins',
    'uint16': 'buildins',
    'uint32': 'buildins',
    'uint64': 'buildins',
    'bool': 'buildins',
    'string': 'buildins',
}

SCALAR_PARAM_KEYWORDS = [
    'alpha', 'beta', 'gamma', 'value', 'scale', 'offset', 'fill_value',
    'min', 'max', 'threshold', 'tol', 'eps', 'delta', 'scalar',
    'weight', 'bias_scalar', 'momentum', 'damping', 'lr', 'learning_rate',
    'grad_scalar', 'output_scalar', 'input_scalar'
]

BUILDIN_PARAM_KEYWORDS = [
    'keepdim', 'keepdims', 'keep_dim', 'dim', 'axis', 'axes', 'dims',
    'mode', 'method', 'format', 'layout', 'dtype', 'data_type',
    'round_mode', 'reduction', 'padding_mode', 'sort', 'descending',
    'stable', 'exclusive', 'reverse', 'align_corners', 'ceil_mode',
    'minlength', 'maxlength', 'size', 'count', 'num'
]


def main():
    parser = argparse.ArgumentParser(
        description='TTK CSV格式转换为ACLNN Excel格式',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
示例:
    # 单文件模式：转换单个CSV文件
    python format_conversionpy_ttktoaclnn.py ttk_cases.csv output_dir/ --level L0
    python format_conversionpy_ttktoaclnn.py ttk_cases.csv output.xlsx --aclnn-name aclnnAbs --level L1
    
    # 合并模式：读取目录下所有L0/L1/L2 CSV，合并到一个L3 Excel的多sheet（推荐）
    python format_conversionpy_ttktoaclnn.py testcases_dir/ output.xlsx --merge --aclnn-name aclnnAddr
    python format_conversionpy_ttktoaclnn.py testcases_dir/ output_dir/ --merge --verbose
        '''
    )
    
    parser.add_argument('input', help='输入CSV文件路径或testcases目录路径（配合--merge使用）')
    parser.add_argument('output', help='输出Excel文件路径或输出目录')
    parser.add_argument('--merge', action='store_true', 
                        help='合并模式：读取目录下所有l0/l1/l2 CSV文件，合并到一个l3 Excel（推荐方式）')
    parser.add_argument('--level', default='l0', 
                        help='用例级别（单文件模式使用，支持l0/l1/l2，默认l0）。l3为合并模式输出结果。')
    parser.add_argument('--aclnn-name', help='算子名称（默认从CSV中提取api_name字段）')
    parser.add_argument('--bin-dir', default='', help='二进制文件存放目录')
    parser.add_argument('--verbose', action='store_true', help='详细输出模式')
    
    args = parser.parse_args()
    
    input_path = Path(args.input)
    
    if args.merge:
        process_merged_mode(input_path, args.output, args.aclnn_name, args.bin_dir, args.verbose)
    else:
        level = args.level.upper()
        if level == 'L3':
            print("[WARN] L3为合并模式输出结果，单文件模式不支持L3。请使用 --merge 参数或指定 L0/L1/L2")
            print("[INFO] 已自动切换为 L0 级别")
            level = 'L0'
        process_single_mode(input_path, args.output, level, args.aclnn_name, args.bin_dir, args.verbose)


def process_single_mode(input_csv: Path, output: str, level: str, 
                        aclnn_name: Optional[str], bin_dir: str, verbose: bool):
    df_ttk = pd.read_csv(input_csv)
    
    if verbose:
        print(f"[INFO] 加载TTK CSV: {input_csv} ({len(df_ttk)}条用例)")
    
    if not aclnn_name:
        if 'api_name' in df_ttk.columns:
            aclnn_name = df_ttk['api_name'].iloc[0]
        else:
            aclnn_name = 'UnknownOperator'
    
    if verbose:
        print(f"[INFO] 算子名称: {aclnn_name}")
        print(f"[INFO] 用例级别: {level}")
    
    df_aclnn = convert_ttk_to_aclnn(df_ttk, aclnn_name, bin_dir, verbose)
    
    output_path = resolve_output_path(output, aclnn_name, level)
    
    save_aclnn_excel(df_aclnn, output_path, verbose)


def process_merged_mode(testcases_dir: Path, output: str, 
                        aclnn_name: Optional[str], bin_dir: str, verbose: bool):
    csv_files = find_ttk_csv_files(testcases_dir, verbose)
    
    if not csv_files:
        print(f"[ERROR] 未找到任何TTK CSV文件: {testcases_dir}")
        return
    
    if not aclnn_name:
        first_csv = csv_files[0]['path']
        df_sample = pd.read_csv(first_csv, nrows=1)
        if 'api_name' in df_sample.columns:
            aclnn_name = df_sample['api_name'].iloc[0]
        else:
            aclnn_name = 'UnknownOperator'
    
    if verbose:
        print(f"[INFO] 算子名称: {aclnn_name}")
        print(f"[INFO] 找到 {len(csv_files)} 个CSV文件")
    
    dfs_aclnn = {}
    for csv_info in csv_files:
        level = csv_info['level']
        csv_path = csv_info['path']
        
        df_ttk = pd.read_csv(csv_path)
        
        if verbose:
            print(f"[INFO] 处理 {csv_path.name} ({level}, {len(df_ttk)}条用例)")
        
        df_aclnn = convert_ttk_to_aclnn(df_ttk, aclnn_name, bin_dir, verbose=False)
        
        dfs_aclnn[level] = df_aclnn
    
    output_path = Path(output)
    if output_path.suffix != '.xlsx':
        output_path.mkdir(parents=True, exist_ok=True)
        output_path = output_path / f"{aclnn_name}_l3_functional.xlsx"
    
    save_multi_sheet_excel(dfs_aclnn, output_path, aclnn_name, verbose)


def find_ttk_csv_files(testcases_dir: Path, verbose: bool) -> List[Dict]:
    csv_files = []
    
    patterns = [
        ('L0', '*_l0_functional.csv'),
        ('L1', '*_l1_functional.csv'),
        ('L2', '*_l2_exception.csv'),
        ('L2', '*_l2_functional.csv'),
    ]
    
    for level, pattern in patterns:
        matches = list(testcases_dir.glob(pattern))
        for match in matches:
            csv_files.append({
                'level': level,
                'path': match
            })
            if verbose:
                print(f"[INFO] 发现 {level} CSV: {match.name}")
    
    csv_files.sort(key=lambda x: x['level'])
    
    return csv_files


def resolve_output_path(output_arg: str, aclnn_name: str, level: str) -> Path:
    output_path = Path(output_arg)
    
    if output_path.suffix == '.xlsx':
        return output_path
    
    output_path.mkdir(parents=True, exist_ok=True)
    return output_path / f"{aclnn_name}_{level}_functional.xlsx"


def convert_ttk_to_aclnn(df_ttk: pd.DataFrame, aclnn_name: str, 
                          bin_dir: str, verbose: bool) -> pd.DataFrame:
    cases = []
    
    for idx, row in df_ttk.iterrows():
        case = build_aclnn_case(row, idx, aclnn_name, bin_dir)
        cases.append(case)
    
    if verbose:
        print(f"[INFO] 转换完成: {len(cases)}条用例")
    
    return build_aclnn_dataframe(cases)


def build_aclnn_case(row: pd.Series, idx: int, aclnn_name: str, bin_dir: str) -> Dict:
    case = create_base_case(row, idx, aclnn_name, bin_dir)
    
    shapes = parse_ttk_tuple_field(row.get('tensor_view_shapes', ''))
    dtypes = parse_ttk_dtype_field(row.get('tensor_dtypes', ''))
    ranges = parse_ttk_tuple_field(row.get('input_data_ranges', ''))
    output_indexes = parse_ttk_tuple_field(row.get('output_tensor_indexes', ''))
    scalar_dtypes = parse_ttk_tuple_str_field(row.get('scalar_dtypes', ''))
    attributes = parse_attributes_field(row.get('attributes', ''))
    tensor_list_dist = parse_ttk_tuple_field(row.get('tensor_list_distribution', ''))
    
    has_tensor_list = detect_tensor_list(shapes, dtypes)
    
    if has_tensor_list:
        input_shapes = shapes[0] if shapes and len(shapes) > 0 else []
        num_outputs = len(shapes) - 1 if shapes else 0
        if num_outputs == 1:
            output_shapes = shapes[1] if len(shapes) > 1 else []
            if isinstance(output_shapes, list) and len(output_shapes) > 0 and isinstance(output_shapes[0], list):
                is_output_tensor_list = True
            else:
                is_output_tensor_list = False
        else:
            output_shapes = shapes[1:] if len(shapes) > 1 else []
            is_output_tensor_list = False
        input_dtypes = dtypes[0] if dtypes and len(dtypes) > 0 else []
        num_output_dtypes = len(dtypes) - 1 if dtypes else 0
        if num_output_dtypes == 1:
            output_dtypes = dtypes[1] if len(dtypes) > 1 else []
        else:
            output_dtypes = dtypes[1:] if len(dtypes) > 1 else []
    else:
        if output_indexes and len(output_indexes) > 0:
            num_outputs = len(output_indexes)
            num_inputs = len(shapes) - num_outputs if shapes else 0
        else:
            num_outputs, num_inputs = infer_input_output_count(shapes, dtypes, aclnn_name)
        
        input_shapes = shapes[:num_inputs] if shapes else []
        output_shapes = shapes[num_inputs:] if shapes else []
        
        input_dtypes = dtypes[:num_inputs] if dtypes else []
        output_dtypes = dtypes[num_inputs:] if dtypes else []
        
        is_output_tensor_list = False
    
    input_ranges = ranges if ranges else []
    
    add_input_tensor_fields(case, input_shapes, input_ranges, input_dtypes, tensor_list_dist, has_tensor_list)
    add_output_tensor_fields(case, output_shapes, output_dtypes, tensor_list_dist, len(input_shapes) if not has_tensor_list else 1, is_output_tensor_list)
    add_precision_fields(case, row)
    add_attribute_fields(case, attributes, scalar_dtypes)
    
    return case


def infer_input_output_count(shapes: List, dtypes: List[str], aclnn_name: str) -> Tuple[int, int]:
    if not shapes:
        return (0, 0)
    
    num_tensors = len(shapes)
    num_dtypes = len(dtypes) if dtypes else num_tensors
    
    if num_tensors == num_dtypes:
        num_outputs = 1
        num_inputs = num_tensors - num_outputs
    elif num_tensors < num_dtypes:
        num_outputs = 1
        num_inputs = num_tensors - num_outputs
        if num_inputs < 0:
            num_inputs = 0
            num_outputs = num_tensors
    else:
        num_outputs = 1
        num_inputs = num_tensors - num_outputs
    
    return (num_outputs, num_inputs)


def create_base_case(row: pd.Series, idx: int, aclnn_name: str, bin_dir: str) -> Dict:
    testcase_name = row.get('testcase_name', f"{aclnn_name}_case_{idx:03d}")
    
    return {
        'aclnn_name': aclnn_name,
        'case_name': testcase_name,
        'bin_dir': bin_dir,
        'genetic': '',
        'precision_mode': '',
        'precision_tolerance': '',
        'red_range': ''
    }


def convert_special_value(val_str: str) -> Any:
    val_str = val_str.strip()
    if val_str.startswith('float("') and val_str.endswith('")'):
        inner = val_str[7:-2]
        return inner
    if val_str.startswith("'") and val_str.endswith("'"):
        inner = val_str[1:-1]
        if inner in ['nan', 'inf', '-inf', '+0', '-0']:
            return inner
        return val_str
    if val_str in ['+0', '-0']:
        return val_str
    if val_str.lstrip('-').lstrip('+').isdigit():
        return int(val_str)
    try:
        return float(val_str)
    except:
        return val_str

def parse_ttk_tuple_field(value: str) -> List:
    if pd.isna(value) or value == '' or value == '()':
        return []
    
    try:
        cleaned = value.strip()
        
        if not cleaned:
            return []
        
        try:
            parsed = literal_eval(cleaned)
            return _convert_parsed_to_list(parsed)
        except:
            pass
        
        if cleaned.startswith('(') and cleaned.endswith(',)'):
            cleaned = cleaned[1:-2]
        elif cleaned.startswith('(') and cleaned.endswith(')'):
            cleaned = cleaned[1:-1]
        
        if not cleaned:
            return []
        
        parts = split_tuple_parts(cleaned)
        
        result = []
        for part in parts:
            part = part.strip()
            if part.startswith('(') and part.endswith(',)'):
                inner = part[1:-2]
                sub_parts = split_tuple_parts(inner)
                inner_result = []
                for sp in sub_parts:
                    sp = sp.strip()
                    if sp.startswith('(') and sp.endswith(',)'):
                        inner_items = [convert_special_value(x.strip()) for x in sp[1:-2].split(',') if x.strip()]
                        inner_result.append(inner_items)
                    elif sp.startswith('(') and sp.endswith(')'):
                        inner_items = [convert_special_value(x.strip()) for x in sp[1:-1].split(',') if x.strip()]
                        inner_result.append(inner_items)
                    else:
                        inner_result.append(convert_special_value(sp))
                result.append(inner_result)
            elif part.startswith('(') and part.endswith(')'):
                inner = part[1:-1]
                sub_parts = split_tuple_parts(inner)
                if len(sub_parts) > 1 or (len(sub_parts) == 1 and sub_parts[0].strip().startswith('(')):
                    inner_result = []
                    for sp in sub_parts:
                        sp = sp.strip()
                        if sp.startswith('(') and sp.endswith(',)'):
                            inner_items = [convert_special_value(x.strip()) for x in sp[1:-2].split(',') if x.strip()]
                            inner_result.append(inner_items)
                        elif sp.startswith('(') and sp.endswith(')'):
                            inner_items = [convert_special_value(x.strip()) for x in sp[1:-1].split(',') if x.strip()]
                            inner_result.append(inner_items)
                        else:
                            inner_result.append(convert_special_value(sp))
                    result.append(inner_result)
                else:
                    items = [convert_special_value(x.strip()) for x in inner.split(',') if x.strip()]
                    result.append(items)
            elif part.startswith('[') and part.endswith(']'):
                try:
                    parsed = literal_eval(part)
                    if isinstance(parsed, list):
                        parsed = [convert_special_value(str(x)) if isinstance(x, str) else x for x in parsed]
                    result.append(parsed)
                except:
                    items = [convert_special_value(x) for x in part[1:-1].split(',') if x.strip()]
                    result.append(items)
            elif part.lstrip('-').lstrip('+').isdigit():
                result.append(int(part))
            else:
                try:
                    parsed = literal_eval(part)
                    if isinstance(parsed, str) and parsed in ['nan', 'inf', '-inf', '+0', '-0']:
                        result.append(parsed)
                    elif isinstance(parsed, (tuple, list)):
                        result.append(_convert_parsed_to_list(parsed))
                    else:
                        result.append(parsed)
                except:
                    result.append(convert_special_value(part))
        
        return result
    except Exception as e:
        return []


def _convert_parsed_to_list(obj):
    if isinstance(obj, tuple):
        return [_convert_parsed_to_list(item) for item in obj]
    elif isinstance(obj, list):
        return [_convert_parsed_to_list(item) for item in obj]
    elif isinstance(obj, str):
        if obj in ['nan', 'inf', '-inf', '+0', '-0']:
            return obj
        try:
            return int(obj)
        except:
            try:
                return float(obj)
            except:
                return obj
    else:
        return obj


def parse_ttk_tuple_str_field(value: str) -> List[str]:
    if pd.isna(value) or value == '' or value == '()':
        return []
    
    try:
        cleaned = value.strip()
        if cleaned.startswith('(') and cleaned.endswith(',)'):
            cleaned = cleaned[1:-2]
        elif cleaned.startswith('(') and cleaned.endswith(')'):
            cleaned = cleaned[1:-1]
        
        if not cleaned:
            return []
        
        pattern = r"'([^']+)'"
        matches = re.findall(pattern, cleaned)
        
        if matches:
            return list(matches)
        
        parts = [p.strip().strip("'").strip('"') for p in cleaned.split(',') if p.strip()]
        return parts
    except Exception:
        return []


def parse_ttk_dtype_field(value: str) -> List:
    if pd.isna(value) or value == '' or value == '()':
        return []
    
    try:
        cleaned = value.strip()
        if cleaned.startswith('(') and cleaned.endswith(',)'):
            cleaned = cleaned[1:-2]
        elif cleaned.startswith('(') and cleaned.endswith(')'):
            cleaned = cleaned[1:-1]
        
        if not cleaned:
            return []
        
        parts = split_tuple_parts(cleaned)
        
        result = []
        for part in parts:
            part = part.strip()
            if part.startswith('(') and part.endswith(',)'):
                inner = part[1:-2]
                matches = re.findall(r"'([^']+)'", inner)
                result.append(list(matches))
            elif part.startswith('(') and part.endswith(')'):
                inner = part[1:-1]
                matches = re.findall(r"'([^']+)'", inner)
                result.append(list(matches))
            else:
                matches = re.findall(r"'([^']+)'", part)
                if matches:
                    result.append(matches[0])
                else:
                    result.append(part.strip("'").strip('"'))
        
        return result
    except Exception:
        return []


def detect_tensor_list(shapes: List, dtypes: List) -> bool:
    if not shapes:
        return False
    
    if len(shapes) == 2 and isinstance(shapes[0], list):
        if len(shapes[0]) > 0 and isinstance(shapes[0][0], list):
            return True
    
    if dtypes and len(dtypes) == 2 and isinstance(dtypes[0], list):
        return True
    
    return False


def split_tuple_parts(s: str) -> List[str]:
    parts = []
    current = ''
    depth = 0
    
    for char in s:
        if char == '(' or char == '[':
            depth += 1
            current += char
        elif char == ')' or char == ']':
            depth -= 1
            current += char
        elif char == ',' and depth == 0:
            if current.strip():
                parts.append(current.strip())
            current = ''
        else:
            current += char
    
    if current.strip():
        parts.append(current.strip())
    
    return parts


def parse_attributes_field(value: str) -> Dict:
    if pd.isna(value) or value == '' or value == '{}':
        return {}
    
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        try:
            cleaned = value.strip()
            if cleaned.startswith('{') and cleaned.endswith('}'):
                cleaned = cleaned[1:-1]
            
            result = {}
            pattern = r'"([^"]+)":\s*([^,}]+(?:\[[^\]]*\])?[^,}]*)'
            matches = re.findall(pattern, cleaned)
            
            for key, val in matches:
                val = val.strip()
                if val.startswith('"') and val.endswith('"'):
                    result[key] = val[1:-1]
                elif val.startswith("'") and val.endswith("'"):
                    result[key] = val[1:-1]
                elif val.lstrip('-').replace('.', '').isdigit():
                    result[key] = float(val) if '.' in val else int(val)
                elif val.lower() == 'true':
                    result[key] = True
                elif val.lower() == 'false':
                    result[key] = False
                else:
                    try:
                        result[key] = literal_eval(val)
                    except:
                        result[key] = val
            
            return result
        except Exception:
            return {}


def add_input_tensor_fields(case: Dict, shapes: List, ranges: List, 
                             dtypes: List[str], tensor_list_dist: List,
                             has_tensor_list: bool = False):
    if shapes is None:
        case['input_tensor_shape'] = ''
        case['input_tensor_range'] = ''
        case['input_tensor_dtype'] = ''
        case['input_tensor_format'] = ''
        case['input_tensor_type'] = ''
        case['input_tensor_index'] = ''
        return
    
    shapes_normalized = ensure_list_format(shapes)
    
    if has_tensor_list:
        case['input_tensor_shape'] = format_tensor_list_shape_output(shapes_normalized)
        
        if ranges and len(ranges) > 0:
            ranges_normalized = ensure_list_format(ranges)
            if isinstance(ranges_normalized, list) and len(ranges_normalized) > 0:
                first = ranges_normalized[0]
                if isinstance(first, list) and len(first) > 0 and isinstance(first[0], list):
                    case['input_tensor_range'] = f'[{format_list_output(first)}]'
                elif isinstance(first, list):
                    case['input_tensor_range'] = f'[{format_list_output([first])}]'
                else:
                    formatted_val = format_single_item(first)
                    case['input_tensor_range'] = f'[{formatted_val},{formatted_val}]'
            else:
                case['input_tensor_range'] = ''
        else:
            case['input_tensor_range'] = ''
        
        if dtypes and len(dtypes) > 0:
            if isinstance(dtypes[0], list):
                converted_dtypes = [convert_dtype(d[0]) if isinstance(d, list) and len(d) > 0 else convert_dtype(d) for d in dtypes]
            else:
                converted_dtypes = [convert_dtype(d) for d in dtypes]
            case['input_tensor_dtype'] = f"[{format_quoted_list_output(converted_dtypes)}]"
        else:
            case['input_tensor_dtype'] = ''
        
        formats = ['ND' for _ in shapes_normalized]
        case['input_tensor_format'] = f"[{format_quoted_list_output(formats)}]"
        
        types = ['tensor_list']
        case['input_tensor_type'] = format_quoted_list_output(types)
        
        indices = [0]
        case['input_tensor_index'] = str(indices)
    else:
        is_multiple_tensors = isinstance(shapes_normalized, list) and len(shapes_normalized) > 0 and isinstance(shapes_normalized[0], list)
        
        if is_multiple_tensors:
            case['input_tensor_shape'] = format_multiple_tensors_shape_output(shapes_normalized)
            
            if dtypes and len(dtypes) > 0:
                if isinstance(dtypes[0], list):
                    converted_dtypes = [convert_dtype(d[0]) if isinstance(d, list) and len(d) > 0 else convert_dtype(d) for d in dtypes]
                else:
                    converted_dtypes = [convert_dtype(d) for d in dtypes]
                case['input_tensor_dtype'] = format_quoted_list_output(converted_dtypes)
            else:
                case['input_tensor_dtype'] = ''
            
            formats = ['ND' for _ in shapes_normalized]
            case['input_tensor_format'] = format_quoted_list_output(formats)
            
            types = ['tensor' for _ in shapes_normalized]
            case['input_tensor_type'] = format_quoted_list_output(types)
            
            indices = list(range(len(shapes_normalized)))
            case['input_tensor_index'] = str(indices)
        else:
            case['input_tensor_shape'] = format_tensor_shape_output(shapes_normalized)
            
            case['input_tensor_dtype'] = f"'{convert_dtype(dtypes[0])}'" if dtypes and len(dtypes) > 0 else ''
            
            case['input_tensor_format'] = "'ND'"
            
            case['input_tensor_type'] = "'tensor'"
            
            case['input_tensor_index'] = '[0]'
        
        if ranges and len(ranges) > 0:
            if is_multiple_tensors:
                ranges_normalized = ensure_list_format(ranges)
                if isinstance(ranges_normalized, list) and len(ranges_normalized) > 0:
                    all_ranges = []
                    for tensor_range in ranges_normalized:
                        if isinstance(tensor_range, list) and len(tensor_range) >= 2:
                            min_val = format_single_item(tensor_range[0])
                            max_val = format_single_item(tensor_range[-1])
                            all_ranges.append(f'[{min_val},{max_val}]')
                        elif isinstance(tensor_range, list) and len(tensor_range) == 1:
                            val = format_single_item(tensor_range[0])
                            all_ranges.append(f'[{val},{val}]')
                        else:
                            all_ranges.append('[]')
                    case['input_tensor_range'] = '[' + ','.join(all_ranges) + ']'
                else:
                    case['input_tensor_range'] = ''
            else:
                range_normalized = ensure_list_format(ranges[0]) if isinstance(ranges[0], list) else ranges
                case['input_tensor_range'] = f'[{",".join([format_single_item(x) for x in range_normalized])}]'
        else:
            case['input_tensor_range'] = ''


def add_output_tensor_fields(case: Dict, shapes: List, dtypes: List[str], 
                              tensor_list_dist: List, num_inputs: int,
                              is_output_tensor_list: bool = False):
    if shapes is None:
        case['output_tensor_shape'] = ''
        case['output_tensor_range'] = ''
        case['output_tensor_dtype'] = ''
        case['output_tensor_format'] = ''
        case['output_tensor_type'] = ''
        return
    
    shapes_normalized = ensure_list_format(shapes)
    
    if is_output_tensor_list:
        case['output_tensor_shape'] = format_tensor_list_shape_output(shapes_normalized)
        
        if dtypes and len(dtypes) > 0:
            if isinstance(dtypes[0], list):
                converted_dtypes = [convert_dtype(d[0]) if isinstance(d, list) and len(d) > 0 else convert_dtype(d) for d in dtypes]
            else:
                converted_dtypes = [convert_dtype(d) for d in dtypes]
            case['output_tensor_dtype'] = f"[{format_quoted_list_output(converted_dtypes)}]"
        else:
            case['output_tensor_dtype'] = ''
        
        formats = ['ND' for _ in shapes_normalized]
        case['output_tensor_format'] = f"[{format_quoted_list_output(formats)}]"
        
        case['output_tensor_type'] = "['tensor_list']"
    else:
        is_single_shape = (
            len(shapes_normalized) == 0 
            or (len(shapes_normalized) > 0 and all(isinstance(x, int) for x in shapes_normalized))
        )
        
        if is_single_shape:
            case['output_tensor_shape'] = format_tensor_shape_output(shapes_normalized)
            case['output_tensor_format'] = "['ND']"
            case['output_tensor_type'] = "['tensor']"
            if isinstance(dtypes, list) and len(dtypes) > 0 and not isinstance(dtypes[0], list):
                case['output_tensor_dtype'] = format_quoted_list_output([convert_dtype(dtypes[0])])
            elif isinstance(dtypes, list) and len(dtypes) > 0 and isinstance(dtypes[0], list):
                case['output_tensor_dtype'] = format_quoted_list_output([convert_dtype(dtypes[0][0])])
            else:
                case['output_tensor_dtype'] = format_quoted_list_output([convert_dtype(dtypes)]) if dtypes else ''
        else:
            case['output_tensor_shape'] = format_multiple_tensors_shape_output(shapes_normalized)
            if dtypes and len(dtypes) > 0:
                if isinstance(dtypes[0], list):
                    converted_dtypes = [convert_dtype(d[0]) if isinstance(d, list) and len(d) > 0 else convert_dtype(d) for d in dtypes]
                else:
                    converted_dtypes = [convert_dtype(d) for d in dtypes]
                case['output_tensor_dtype'] = format_quoted_list_output(converted_dtypes)
            else:
                case['output_tensor_dtype'] = ''
            formats = ['ND' for _ in shapes_normalized]
            case['output_tensor_format'] = format_quoted_list_output(formats)
            types = ['tensor' for _ in shapes_normalized]
            case['output_tensor_type'] = format_quoted_list_output(types)
    
    case['output_tensor_range'] = ''


def add_precision_fields(case: Dict, row: pd.Series):
    absolute_precision = row.get('absolute_precision', '')
    precision_tolerances = row.get('precision_tolerances', '')
    
    if absolute_precision and not pd.isna(absolute_precision) and absolute_precision != '':
        try:
            abs_val = float(absolute_precision)
            case['precision_mode'] = '1'
            case['precision_tolerance'] = '((),)'
        except:
            case['precision_mode'] = '0'
            case['precision_tolerance'] = '((),)'
    elif precision_tolerances and not pd.isna(precision_tolerances) and precision_tolerances != '':
        case['precision_mode'] = '0'
        case['precision_tolerance'] = str(precision_tolerances)
    else:
        case['precision_mode'] = '1'
        case['precision_tolerance'] = '((),)'


def infer_attr_dtype_from_value(attr_name: str, attr_value: Any) -> str:
    """
    从参数名和参数值推断dtype
    
    Args:
        attr_name: 参数名（如'minlength', 'alpha'）
        attr_value: 参数值
    
    Returns:
        dtype字符串（如'int64', 'float32', 'bool'）
    """
    attr_name_lower = attr_name.lower()
    
    # 参数名在BUILDIN_PARAM_KEYWORDS中，通常是int64或bool
    for keyword in BUILDIN_PARAM_KEYWORDS:
        if keyword in attr_name_lower:
            if isinstance(attr_value, bool):
                return 'bool'
            elif isinstance(attr_value, int):
                return 'int64'
            else:
                return 'int64'  # 默认
    
    # 参数名在SCALAR_PARAM_KEYWORDS中，通常是float
    for keyword in SCALAR_PARAM_KEYWORDS:
        if keyword in attr_name_lower:
            if isinstance(attr_value, bool):
                return 'bool'
            elif isinstance(attr_value, int):
                return 'int64'
            else:
                return 'float32'  # 默认浮点
    
    # 根据实际值类型推断
    if isinstance(attr_value, bool):
        return 'bool'
    elif isinstance(attr_value, int):
        return 'int64'
    elif isinstance(attr_value, float):
        return 'float32'
    elif isinstance(attr_value, str):
        return 'string'
    else:
        return 'int64'


def add_attribute_fields(case: Dict, attributes: Dict, scalar_dtypes: List[str]):
    if not attributes:
        return
    
    attr_idx = 0
    scalar_idx = 0
    
    for attr_name, attr_value in attributes.items():
        prefix = '' if attr_idx == 0 else f'.{attr_idx}'
        
        case[f'attr_name{prefix}'] = attr_name
        
        # 改进的dtype推断逻辑：
        # 1. 如果scalar_dtypes有值，使用它（表示这是aclScalar参数）
        # 2. 如果scalar_dtypes为空，从参数名和值推断（表示这是原生标量参数）
        if scalar_idx < len(scalar_dtypes):
            attr_dtype = scalar_dtypes[scalar_idx]
        else:
            # scalar_dtypes为空，推断是原生标量参数
            attr_dtype = infer_attr_dtype_from_value(attr_name, attr_value)
        
        case[f'attr_dtype{prefix}'] = convert_dtype(attr_dtype)
        
        case[f'attr_type{prefix}'] = infer_attr_type(attr_name, attr_dtype, attr_value)
        
        case[f'attr_value{prefix}'] = format_attr_value_output(attr_value)
        
        attr_idx += 1
        scalar_idx += 1


def convert_dtype(dtype_str: str) -> str:
    return DTYPE_MAPPING.get(dtype_str, dtype_str)


def get_attr_type(dtype: str) -> str:
    return ATTR_TYPE_MAPPING.get(dtype, 'buildins')


def infer_attr_type(attr_name: str, attr_dtype: str, attr_value: Any) -> str:
    """
    推断attr_type的类型
    
    Args:
        attr_name: 参数名（如'alpha', 'keepdim', 'minlength'）
        attr_dtype: 参数的dtype（如'float32', 'bool', 'int64'）
        attr_value: 参数值
    
    Returns:
        'scalar' 或 'buildins'
    
    分类规则：
    - scalar: aclScalar类型参数（通常是系数、权重、标量值等，如alpha/beta）
    - buildins: 原生标量类型参数（如int64_t的minlength、bool的keepdim等）
    
    优先级规则（调整后，避免关键词冲突）：
    1. 参数名精确匹配或在BUILDIN_PARAM_KEYWORDS中 -> buildins（避免minlength被min误判）
    2. 参数名匹配SCALAR_PARAM_KEYWORDS -> scalar
    3. dtype为原生标量类型（int/bool/string） -> buildins
    4. dtype为浮点类型（float/double等） -> scalar
    5. 默认 -> buildins
    """
    attr_name_lower = attr_name.lower()
    
    # 优先级1: 参数名匹配BUILDIN_PARAM_KEYWORDS -> buildins（优先级最高，避免冲突）
    for keyword in BUILDIN_PARAM_KEYWORDS:
        if keyword in attr_name_lower:
            return 'buildins'
    
    # 优先级2: 参数名匹配SCALAR_PARAM_KEYWORDS -> scalar
    for keyword in SCALAR_PARAM_KEYWORDS:
        if keyword in attr_name_lower:
            return 'scalar'
    
    # 优先级3: dtype为原生标量类型 -> buildins
    if attr_dtype in ['bool', 'string', 'int', 'int8', 'int16', 'int32', 'int64',
                       'int8_t', 'int16_t', 'int32_t', 'int64_t',
                       'uint8', 'uint16', 'uint32', 'uint64']:
        return 'buildins'
    
    # 优先级4: dtype为浮点类型 -> scalar
    if attr_dtype in ['float', 'float16', 'float32', 'float64', 'double', 'bfloat16']:
        return 'scalar'
    
    # 优先级5: 默认 -> buildins
    return 'buildins'


def infer_formats(shapes: List, tensor_list_dist: List, offset: int = 0) -> List[str]:
    formats = []
    total_tensors = len(shapes)
    
    if tensor_list_dist:
        list_positions = []
        current_pos = offset
        for length in tensor_list_dist:
            list_positions.append((current_pos, current_pos + length))
            current_pos += length
        
        for i in range(total_tensors):
            is_in_list = False
            for start, end in list_positions:
                if start <= i < end:
                    is_in_list = True
                    break
            formats.append('ND')
    else:
        formats = ['ND' for _ in range(total_tensors)]
    
    return formats


def infer_tensor_types(shapes: List, tensor_list_dist: List, offset: int = 0) -> List[str]:
    types = []
    total_tensors = len(shapes)
    
    if tensor_list_dist:
        list_positions = []
        current_pos = offset
        for length in tensor_list_dist:
            list_positions.append((current_pos, current_pos + length))
            current_pos += length
        
        for i in range(total_tensors):
            is_in_list = False
            for start, end in list_positions:
                if start <= i < end:
                    is_in_list = True
                    break
            types.append('tensor')
    else:
        types = ['tensor' for _ in range(total_tensors)]
    
    return types


def format_single_item(item: Any) -> str:
    if isinstance(item, str):
        if item in ['nan', 'inf', '-inf', '+0', '-0']:
            return f'"{item}"'
        return str(item)
    elif isinstance(item, float):
        if item != item:
            return '"nan"'
        elif item == float('inf'):
            return '"inf"'
        elif item == float('-inf'):
            return '"-inf"'
        else:
            return str(item)
    elif isinstance(item, bool):
        return str(item)
    elif isinstance(item, (int, list, tuple)):
        return str(item)
    else:
        return str(item)

def format_list_output(items: List) -> str:
    formatted = []
    for item in items:
        if isinstance(item, (list, tuple)):
            inner_formatted = [format_single_item(x) for x in item]
            formatted.append(f'[{",".join(inner_formatted)}]')
        else:
            formatted.append(format_single_item(item))
    return f'[{",".join(formatted)}]'


def format_tensor_shape_output(shape: List) -> str:
    """
    格式化单个tensor的shape为[[dim1,dim2,...]]格式
    例如: [11] -> [[11]], [9,6] -> [[9,6]], [] -> [[]] (0维tensor/scalar)
    """
    if not shape:
        return '[[]]'
    dims_str = ','.join(str(dim) for dim in shape)
    return f'[[{dims_str}]]'


def format_tensor_list_shape_output(shapes: List) -> str:
    """
    格式化tensorlist的shapes为[[shape1, shape2, ...]]格式
    例如: [[1], [1], [2,1]] -> [[[1], [1], [2,1]]]
    """
    if not shapes:
        return '[]'
    inner_shapes = []
    for shape in shapes:
        if isinstance(shape, (list, tuple)):
            inner_shapes.append(f'[{",".join(str(dim) for dim in shape)}]')
        else:
            inner_shapes.append(f'[{shape}]')
    return f'[[{",".join(inner_shapes)}]]'


def format_multiple_tensors_shape_output(shapes: List) -> str:
    """
    格式化多个tensor的shapes为[[dim1,dim2],[dim3,dim4]]格式（两层嵌套）
    用于非tensor_list的多tensor输入场景
    例如: [[1], [1]] -> [[1],[1]]
          [[1,2], [3,4]] -> [[1,2],[3,4]]
          [None, [1]] -> [[],[1]] (None转换为空列表)
    """
    if not shapes:
        return '[]'
    inner_shapes = []
    for shape in shapes:
        if shape is None:
            inner_shapes.append('[]')
        elif isinstance(shape, (list, tuple)):
            dims_str = ','.join(str(dim) for dim in shape)
            inner_shapes.append(f'[{dims_str}]')
        else:
            inner_shapes.append(f'[{shape}]')
    return '[' + ','.join(inner_shapes) + ']'


def ensure_list_format(obj):
    if isinstance(obj, tuple):
        return list(obj)
    elif isinstance(obj, list):
        return [ensure_list_format(item) for item in obj]
    return obj


def format_quoted_list_output(items: List) -> str:
    if not items:
        return "[]"
    formatted = []
    for item in items:
        if isinstance(item, list):
            formatted.append(format_quoted_list_output(item))
        else:
            formatted.append(f"'{item}'")
    return f"[{','.join(formatted)}]"


def format_attr_value_output(value: Any) -> str:
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, (list, tuple)):
        return str(list(value))
    if isinstance(value, float):
        return str(value)
    return str(value)


def sort_attr_columns(attr_columns: List[str]) -> List[str]:
    """
    按编号分组排序attr字段，每组内按name, type, dtype, value顺序排列
    例如: attr_name, attr_type, attr_dtype, attr_value, attr_name.1, attr_type.1, attr_dtype.1, attr_value.1
    """
    attr_field_order = ['attr_name', 'attr_type', 'attr_dtype', 'attr_value']
    
    groups = {}
    for col in attr_columns:
        if col in attr_field_order:
            group_idx = 0
            field_type = col
        else:
            for field_type in attr_field_order:
                if col.startswith(field_type + '.'):
                    try:
                        group_idx = int(col.split('.')[-1])
                    except:
                        group_idx = 0
                    break
            else:
                group_idx = 0
                field_type = col
        
        if group_idx not in groups:
            groups[group_idx] = {}
        groups[group_idx][field_type] = col
    
    sorted_columns = []
    for group_idx in sorted(groups.keys()):
        group = groups[group_idx]
        for field_type in attr_field_order:
            if field_type in group:
                sorted_columns.append(group[field_type])
    
    remaining = [col for col in attr_columns if col not in sorted_columns]
    sorted_columns.extend(sorted(remaining))
    
    return sorted_columns


def build_aclnn_dataframe(cases: List[Dict]) -> pd.DataFrame:
    df = pd.DataFrame(cases)
    
    fixed_columns = [
        'aclnn_name', 'case_name', 'bin_dir', 'genetic', 'precision_mode',
        'precision_tolerance', 'red_range',
        'input_tensor_shape', 'input_tensor_range', 'input_tensor_dtype',
        'input_tensor_format', 'input_tensor_type', 'input_tensor_index',
        'output_tensor_shape', 'output_tensor_range', 'output_tensor_dtype',
        'output_tensor_format', 'output_tensor_type'
    ]
    
    attr_columns = sort_attr_columns([col for col in df.columns if col.startswith('attr_')])
    
    other_columns = [col for col in df.columns if col not in fixed_columns and col not in attr_columns]
    
    all_columns = fixed_columns + attr_columns + other_columns
    
    df = df.reindex(columns=all_columns, fill_value='')
    
    return df


def save_aclnn_excel(df: pd.DataFrame, output_path: Path, verbose: bool):
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    try:
        df.to_excel(output_path, index=False, engine='openpyxl')
        if verbose:
            print(f"[INFO] 成功保存ACLNN Excel: {output_path}")
    except Exception as e:
        csv_path = output_path.with_suffix('.csv')
        df.to_csv(csv_path, index=False)
        if verbose:
            print(f"[WARN] Excel保存失败，已保存为CSV: {csv_path}")
            print(f"[ERROR] {e}")


def save_multi_sheet_excel(dfs: Dict[str, pd.DataFrame], output_path: Path, 
                           aclnn_name: str, verbose: bool):
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    sheet_order = ['L0', 'L1', 'L2']
    existing_levels = [level for level in sheet_order if level in dfs]
    
    if not existing_levels:
        print("[ERROR] 没有数据可保存")
        return
    
    try:
        with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
            for level in existing_levels:
                df = dfs[level]
                sheet_name = f"{aclnn_name}_{level}"
                df.to_excel(writer, sheet_name=sheet_name, index=False)
                
                if verbose:
                    print(f"[INFO] Sheet '{sheet_name}' 已写入 ({len(df)}条用例)")
        
        if verbose:
            total_cases = sum(len(dfs[level]) for level in existing_levels)
            print(f"[INFO] 成功保存L3 Excel: {output_path}")
            print(f"[INFO] L3包含总用例数: {total_cases} (L0: {len(dfs.get('L0', []))}, L1: {len(dfs.get('L1', []))}, L2: {len(dfs.get('L2', []))})")
    
    except Exception as e:
        print(f"[ERROR] Excel保存失败: {e}")
        for level, df in dfs.items():
            csv_path = output_path.parent / f"{aclnn_name}_{level}_functional.csv"
            df.to_csv(csv_path, index=False)
            if verbose:
                print(f"[WARN] 已保存为CSV: {csv_path}")


if __name__ == '__main__':
    main()
