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
测试用例生成脚本
支持 aclnn用例转ttk用例
"""

import argparse
import os
import re
import ast
from pathlib import Path
import logging
import pandas as pd

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

DTYPE_MAPPING = {
    'fp16': 'float16',
    'fp32': 'float32',
    'fp64': 'double',
    'bf16': 'bfloat16',
    'int8': 'int8',
    'int16': 'int16',
    'int32': 'int32',
    'int64': 'int64',
    'uint8': 'uint8',
    'uint16': 'uint16',
    'uint32': 'uint32',
    'uint64': 'uint64',
    'bool': 'bool',
    'int4': 'int4',
}


def parse_list_value(value):
    if pd.isna(value) or value == '' or value is None:
        return None
    try:
        if isinstance(value, str):
            value = value.strip()
            if value.startswith('[') and value.endswith(']'):
                value = value.replace('nan', 'None')
                result = ast.literal_eval(value)
                return result
        if isinstance(value, (list, tuple)):
            return list(value)
        return [value]
    except Exception as e:
        return None


def convert_dtype(dtype_str):
    if hasattr(dtype_str, '__iter__') and not isinstance(dtype_str, str):
        if len(dtype_str) > 0:
            dtype_str = dtype_str[0]
        else:
            return None
    if isinstance(dtype_str, str):
        if dtype_str.strip() == '' or dtype_str.lower() == 'nan':
            return None
    elif dtype_str is None:
        return None
    else:
        if pd.isna(dtype_str):
            return None
    dtype_str = str(dtype_str).strip().replace("'", "").replace('"', '')
    return DTYPE_MAPPING.get(dtype_str, dtype_str)


def run_result(shape, result):
    try:
        parsed = ast.literal_eval(str(shape))
        if isinstance(parsed, list):
            result.append(tuple(parsed))
        else:
            result.append((parsed,))
    except Exception as e:
        result.append((shape,))
    return result


def parse_tensor_shapes(shape_value):
    shapes = parse_list_value(shape_value)
    if shapes is None:
        return None
    result = []
    for shape in shapes:
        if hasattr(shape, '__iter__') and not isinstance(shape, (str, list, tuple)):
            if pd.isna(shape).any():
                continue
        elif isinstance(shape, float) and pd.isna(shape):
            continue
        elif shape is None:
            continue
        if isinstance(shape, list):
            shape_tuple = tuple(shape)
            result.append(shape_tuple)
        elif isinstance(shape, (int, float)):
            if not pd.isna(shape):
                result.append((int(shape),))
        else:
            result = run_result(shape, result)
    return tuple(result) if result else None


def parse_tensor_dtypes(dtype_value):
    dtypes = parse_list_value(dtype_value)
    if dtypes is None:
        return None
    result = []
    for dtype in dtypes:
        converted = convert_dtype(dtype)
        if converted:
            result.append(converted)
    return tuple(result) if result else None


def parse_tensor_range(range_value):
    ranges = parse_list_value(range_value)
    if ranges is None:
        return None
    result = []
    for rng in ranges:
        if isinstance(rng, list) and len(rng) >= 2:
            result.append((rng[0], rng[1]))
        elif isinstance(rng, (tuple, list)) and len(rng) >= 2:
            result.append((rng[0], rng[1]))
        else:
            parsed = ast.literal_eval(str(rng))
            if isinstance(parsed, (list, tuple)) and len(parsed) >= 2:
                result.append((parsed[0], parsed[1]))
    return tuple(result) if result else None


def parse_scalar_info(df_row):
    attr_name = df_row.get('attr_name')
    attr_type = df_row.get('attr_type')
    attr_dtype = df_row.get('attr_dtype')
    attr_value = df_row.get('attr_value')
    
    if pd.isna(attr_name) or attr_name is None or attr_name == '':
        return None, None
    
    scalar_dtype = None
    if not pd.isna(attr_dtype) and attr_dtype is not None:
        scalar_dtype = convert_dtype(str(attr_dtype).strip())
    
    if attr_type == 'scalar':
        return (scalar_dtype,) if scalar_dtype else None, attr_value
    
    return None, attr_value


def attr_value_str_check(attr_value_str):
    try:
        if '.' in attr_value_str:
            attr_value_parsed = float(attr_value_str)
        else:
            attr_value_parsed = int(attr_value_str)
    except Exception as e:
        attr_value_parsed = attr_value_str
    return attr_value_parsed


def build_attributes(df_row):
    attr_name = df_row.get('attr_name')
    attr_value = df_row.get('attr_value')
    
    if pd.isna(attr_name) or attr_name is None or attr_name == '':
        return None
    
    if pd.isna(attr_value) or attr_value is None:
        return None
    
    attr_name = str(attr_name).strip()
    
    try:
        if isinstance(attr_value, str):
            attr_value_str = attr_value.strip()
            if attr_value_str.lower() in ['true', 'false']:
                attr_value_parsed = attr_value_str.lower() == 'true'
            elif attr_value_str.startswith('[') or attr_value_str.startswith('{'):
                attr_value_parsed = ast.literal_eval(attr_value_str)
            else:
                attr_value_parsed = attr_value_str_check(attr_value_str)
        else:
            attr_value_parsed = attr_value
    except Exception as e:
        attr_value_parsed = attr_value
    
    return {attr_name: attr_value_parsed}


def get_output_tensor_indexes(df_row):
    input_tensor_index = df_row.get('input_tensor_index')
    input_tensor_type = df_row.get('input_tensor_type')
    input_tensor_dtype = df_row.get('input_tensor_dtype')
    
    if pd.isna(input_tensor_type) or input_tensor_type is None:
        return None
    
    types = parse_list_value(input_tensor_type)
    if types is None:
        return None
    
    indexes = parse_list_value(input_tensor_index)
    if indexes is None:
        indexes = list(range(len(types)))
    
    output_indexes = []
    for i, t in enumerate(types):
        is_not_tensor = (t != 'tensor')
        is_negative_index = (indexes and i < len(indexes) and indexes[i] < 0)
        if is_not_tensor or is_negative_index:
            output_indexes.append(i)
    
    if len(output_indexes) == 0:
        all_tensors = sum(1 for t in types if t == 'tensor')
        if all_tensors > 0:
            return None
    
    return tuple(output_indexes) if output_indexes else None


def format_tuple_for_csv(value):
    if value is None:
        return ''
    return str(value)


def format_dict_for_csv(value):
    if value is None or value == {}:
        return ''
    return str(value)


def csv_rows_result(df, api_name, csv_rows):
    for idx, row in df.iterrows():
        testcase_name = row.get('case_name', f"{api_name}_{idx:02d}")
        if pd.isna(testcase_name):
            testcase_name = f"{api_name}_{idx:02d}"
        
        tensor_shapes = parse_tensor_shapes(row.get('input_tensor_shape'))
        tensor_dtypes = parse_tensor_dtypes(row.get('input_tensor_dtype'))
        
        if tensor_shapes is None or tensor_dtypes is None:
            continue
        
        scalar_dtypes, scalar_value = parse_scalar_info(row)
        attributes = build_attributes(row)
        
        input_tensor_range = row.get('input_tensor_range')
        input_data_ranges = parse_tensor_range(input_tensor_range)
        
        output_tensor_indexes = get_output_tensor_indexes(row)
        
        precision_tolerance = row.get('precision_tolerance')
        if not pd.isna(precision_tolerance) and precision_tolerance is not None:
            try:
                precision_tolerances = ast.literal_eval(str(precision_tolerance))
            except Exception as e:
                precision_tolerances = None
        else:
            precision_tolerances = None
        
        csv_row = {
            'testcase_name': testcase_name,
            'api_name': api_name,
            'tensor_view_shapes': format_tuple_for_csv(tensor_shapes),
            'tensor_dtypes': format_tuple_for_csv(tensor_dtypes),
            'scalar_dtypes': format_tuple_for_csv(scalar_dtypes) if scalar_dtypes else '',
            'attributes': format_dict_for_csv(attributes) if attributes else '',
            'output_tensor_indexes': format_tuple_for_csv(output_tensor_indexes) if output_tensor_indexes else '',
            'precision_tolerances': format_tuple_for_csv(precision_tolerances) if precision_tolerances else '',
            'absolute_precision': '',
            'input_data_ranges': format_tuple_for_csv(input_data_ranges) if input_data_ranges else '',
            'scalar_data_ranges': '',
        }
        
        csv_rows.append(csv_row)
    return csv_rows


def process_excel_to_csv(excel_path, output_dir):
    try:
        df = pd.read_excel(excel_path)
    except Exception as e:
        logging.error(f"Error reading {excel_path}: {e}")
        return
    
    if df.empty:
        return
    
    api_name = df['aclnn_name'].iloc[0] if 'aclnn_name' in df.columns else None
    if api_name is None:
        logging.warning(f"No aclnn_name found in {excel_path}")
        return
    
    csv_rows = []
    
    csv_rows = csv_rows_result(df, api_name, csv_rows)
    
    if not csv_rows:
        return
    
    output_filename = f"{api_name}.csv"
    output_path = os.path.join(output_dir, output_filename)
    
    columns_order = [
        'testcase_name', 'api_name', 'tensor_view_shapes', 'tensor_dtypes',
        'scalar_dtypes', 'attributes', 'output_tensor_indexes',
        'precision_tolerances', 'absolute_precision', 'input_data_ranges',
        'scalar_data_ranges'
    ]
    
    result_df = pd.DataFrame(csv_rows, columns=columns_order)
    result_df.to_csv(output_path, index=False, encoding='utf-8')
    logging.info(f"Generated: {output_path} ({len(csv_rows)} cases)")


def main():
    parser = argparse.ArgumentParser(description='Convert ACLNN Excel files to TTK CSV format')
    parser.add_argument('--excel_dir', type=str, default=None,
                        help='Directory containing Excel files (default: <script_dir>/aclnn_excel/aclnn)')
    parser.add_argument('--output_dir', type=str, default=None,
                        help='Directory for output CSV files (default: <script_dir>/TTK/result/aclnn)')
    args = parser.parse_args()
    
    script_dir = Path(__file__).parent.resolve()
    
    if args.excel_dir:
        excel_dir = Path(args.excel_dir)
    else:
        excel_dir = script_dir / 'aclnn_excel' / 'aclnn'
    
    if args.output_dir:
        output_dir = Path(args.output_dir)
    else:
        output_dir = script_dir / 'TTK' / 'result' / 'aclnn'
    
    output_dir.mkdir(parents=True, exist_ok=True)
    
    if not excel_dir.exists():
        logging.error(f"Excel directory not found: {excel_dir}")
        return
    
    excel_files = list(excel_dir.glob('*.xlsx'))
    
    if not excel_files:
        logging.warning(f"No Excel files found in {excel_dir}")
        return
    
    logging.info(f"Found {len(excel_files)} Excel files")
    
    for excel_file in excel_files:
        process_excel_to_csv(excel_file, output_dir)
    
    logging.info(f"\nDone! CSV files saved to: {output_dir}")


if __name__ == '__main__':
    main()