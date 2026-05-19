# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------

"""
Dtype 排列组合生成工具

功能：
1. 从 xxx_def.cpp 解析输入 Tensor 的 dtype 列表
2. 生成所有合法的 dtype 排列组合
3. 输出测试用例模板代码片段
"""

import re
import sys
import json
import logging
from typing import List, Dict, Tuple
from dataclasses import dataclass
from itertools import product


@dataclass
class TensorDtypeInfo:
    name: str
    param_type: str
    data_types: List[str]
    constraint_type: str = "independent"


DTYPE_MAPPING = {
    "ge::DT_FLOAT": "ACL_FLOAT",
    "ge::DT_FLOAT16": "ACL_FLOAT16",
    "ge::DT_BF16": "ACL_BF16",
    "ge::DT_INT8": "ACL_INT8",
    "ge::DT_INT16": "ACL_INT16",
    "ge::DT_INT32": "ACL_INT32",
    "ge::DT_INT64": "ACL_INT64",
    "ge::DT_UINT8": "ACL_UINT8",
    "ge::DT_UINT16": "ACL_UINT16",
    "ge::DT_UINT32": "ACL_UINT32",
    "ge::DT_UINT64": "ACL_UINT64",
    "ge::DT_BOOL": "ACL_BOOL",
    "ge::DT_DOUBLE": "ACL_DOUBLE",
    "ge::DT_COMPLEX64": "ACL_COMPLEX64",
    "ge::DT_COMPLEX128": "ACL_COMPLEX128",
}

DTYPE_TO_CSV = {
    "ACL_FLOAT": "FLOAT",
    "ACL_FLOAT16": "FLOAT16",
    "ACL_BF16": "BF16",
    "ACL_INT8": "INT8",
    "ACL_INT16": "INT16",
    "ACL_INT32": "INT32",
    "ACL_INT64": "INT64",
    "ACL_UINT8": "UINT8",
    "ACL_UINT16": "UINT16",
    "ACL_UINT32": "UINT32",
    "ACL_UINT64": "UINT64",
    "ACL_BOOL": "BOOL",
    "ACL_DOUBLE": "DOUBLE",
}


def parse_def_file(file_path: str) -> Tuple[List[TensorDtypeInfo], str]:
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    inputs = []
    
    input_pattern = r'this->Input\("([^"]+)"\)\s*\.ParamType\(([^)]+)\)'
    for match in re.finditer(input_pattern, content):
        name = match.group(1)
        param_type = match.group(2).strip()
        
        dtype_pattern = rf'this->Input\("{name}"\).*?\.DataTypeList?\(\{{([^}}]+)\}}\)'
        dtype_match = re.search(dtype_pattern, content, re.DOTALL)
        data_types = []
        if dtype_match:
            dtypes_str = dtype_match.group(1)
            data_types = re.findall(r'ge::DT_\w+', dtypes_str)
        
        inputs.append(TensorDtypeInfo(name, param_type, data_types))
    
    constraint_type = detect_dtype_constraint(inputs, content)
    
    return inputs, constraint_type


def detect_dtype_constraint(inputs: List[TensorDtypeInfo], content: str) -> str:
    if len(inputs) <= 1:
        return "single"
    
    first_dtypes = set(inputs[0].data_types)
    all_same = all(set(inp.data_types) == first_dtypes for inp in inputs)
    
    if all_same:
        same_dtype_check = re.search(r'SameDtype\s*\(\s*\{|CheckSameDtype', content)
        if same_dtype_check:
            return "consistent"
        
        broadcast_pattern = re.search(r'Broadcast|BroadcastMode', content)
        if broadcast_pattern:
            return "consistent"
    
    return "independent"


def generate_dtype_combinations(inputs: List[TensorDtypeInfo], constraint_type: str) -> List[Dict[str, str]]:
    combinations = []
    
    if constraint_type == "single" or len(inputs) == 0:
        if inputs:
            for dtype in inputs[0].data_types:
                acl_dtype = DTYPE_MAPPING.get(dtype, dtype)
                combinations.append({inputs[0].name: acl_dtype})
        return combinations
    
    if constraint_type == "consistent":
        common_dtypes = set(inputs[0].data_types)
        for inp in inputs[1:]:
            common_dtypes = common_dtypes.intersection(set(inp.data_types))
        
        for dtype in common_dtypes:
            acl_dtype = DTYPE_MAPPING.get(dtype, dtype)
            combo = {inp.name: acl_dtype for inp in inputs}
            combinations.append(combo)
    
    else:
        dtype_lists = []
        for inp in inputs:
            acl_dtypes = [DTYPE_MAPPING.get(dt, dt) for dt in inp.data_types]
            dtype_lists.append(acl_dtypes)
        
        for combo in product(*dtype_lists):
            combo_dict = {inputs[i].name: combo[i] for i in range(len(inputs))}
            combinations.append(combo_dict)
    
    return combinations


def generate_invalid_combinations(inputs: List[TensorDtypeInfo], valid_combinations: List[Dict[str, str]], constraint_type: str) -> List[Dict[str, str]]:
    invalid_combinations = []
    
    if constraint_type == "consistent" and len(inputs) >= 2:
        if len(valid_combinations) > 0:
            valid_combo = valid_combinations[0]
            invalid_combo = valid_combo.copy()
            first_input = inputs[0]
            
            all_dtypes = set()
            for inp in inputs:
                all_dtypes.update(inp.data_types)
            
            for dtype in all_dtypes:
                acl_dtype = DTYPE_MAPPING.get(dtype, dtype)
                if acl_dtype != valid_combo[first_input.name]:
                    invalid_combo[inputs[1].name] = acl_dtype
                    invalid_combinations.append(invalid_combo.copy())
                    break
    
    unsupported_dtypes = ["ACL_DOUBLE", "ACL_COMPLEX64"]
    for inp in inputs:
        for unsupported in unsupported_dtypes:
            invalid_combo = {inp.name: unsupported for inp in inputs}
            invalid_combinations.append(invalid_combo)
    
    return invalid_combinations[:5]


def generate_test_code(op_name: str, inputs: List[TensorDtypeInfo], combinations: List[Dict[str, str]], is_valid: bool) -> str:
    op_name_camel = "".join(word.capitalize() for word in op_name.split("_"))
    code_lines = []
    
    for idx, combo in enumerate(combinations):
        test_name = f"case_{op_name}_dtype_{idx}"
        if not is_valid:
            test_name = f"case_{op_name}_invalid_dtype_{idx}"
        
        code_lines.append(f"TEST_F(l2_{op_name}_test, {test_name}) {{")
        
        for inp in inputs:
            dtype = combo.get(inp.name, "ACL_FLOAT")
            csv_dtype = DTYPE_TO_CSV.get(dtype, dtype)
            code_lines.append(f"    auto {inp.name} = TensorDesc({{2, 3}}, {dtype}, ACL_FORMAT_ND).ValueRange(-2.0, 2.0);")
        
        output_dtype = combo.get(inputs[0].name, "ACL_FLOAT") if inputs else "ACL_FLOAT"
        code_lines.append(f"    auto out = TensorDesc({{2, 3}}, {output_dtype}, ACL_FORMAT_ND).Precision(0.0001, 0.0001);")
        
        input_names = ", ".join([inp.name for inp in inputs])
        code_lines.append(f"    auto ut = OP_API_UT(aclnn{op_name_camel}, INPUT({input_names}), OUTPUT(out));")
        code_lines.append("    uint64_t workspace_size = 0;")
        
        if is_valid:
            code_lines.append("    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACL_SUCCESS);")
        else:
            code_lines.append("    EXPECT_EQ(ut.TestGetWorkspaceSize(&workspace_size), ACLNN_ERR_PARAM_INVALID);")
        
        code_lines.append("}")
        code_lines.append("")
    
    return "\n".join(code_lines)


def generate_csv_content(op_name: str, inputs: List[TensorDtypeInfo], combinations: List[Dict[str, str]], is_valid: bool) -> str:
    lines = []
    
    headers = ["case_name", "expectResult"]
    for inp in inputs:
        headers.append(f"{inp.name}_dtype")
    lines.append(",".join(headers))
    
    for idx, combo in enumerate(combinations):
        case_name = f"test_{idx}"
        expect_result = "SUCCESS" if is_valid else "FAILED"
        
        row = [case_name, expect_result]
        for inp in inputs:
            dtype = combo.get(inp.name, "ACL_FLOAT")
            csv_dtype = DTYPE_TO_CSV.get(dtype, dtype)
            row.append(csv_dtype)
        lines.append(",".join(row))
    
    return "\n".join(lines)


def main():
    logging.basicConfig(level=logging.INFO, format='%(message)s', stream=sys.stdout)
    
    if len(sys.argv) < 2:
        logging.error("使用方法: python generate_dtype_combinations.py <xxx_def.cpp> [--output-dir <dir>]")
        logging.error("示例: python generate_dtype_combinations.py add_def.cpp")
        sys.exit(1)
    
    def_file = sys.argv[1]
    output_dir = "/tmp"
    if len(sys.argv) >= 4 and sys.argv[2] == "--output-dir":
        output_dir = sys.argv[3]
    
    op_name = def_file.replace("_def.cpp", "").split("/")[-1]
    
    inputs, constraint_type = parse_def_file(def_file)
    
    logging.info(f"\n找到 {len(inputs)} 个输入 Tensor:")
    for inp in inputs:
        acl_dtypes = [DTYPE_MAPPING.get(dt, dt) for dt in inp.data_types]
        logging.info(f"  - {inp.name}: {inp.param_type}, dtype=[{', '.join(acl_dtypes)}]")
    
    logging.info(f"\nDtype 约束类型: {constraint_type}")
    
    valid_combinations = generate_dtype_combinations(inputs, constraint_type)
    logging.info(f"\n生成 {len(valid_combinations)} 个合法 dtype 组合:")
    for idx, combo in enumerate(valid_combinations):
        logging.info(f"  {idx+1}. {combo}")
    
    invalid_combinations = generate_invalid_combinations(inputs, valid_combinations, constraint_type)
    logging.info(f"\n生成 {len(invalid_combinations)} 个非法 dtype 组合:")
    for idx, combo in enumerate(invalid_combinations):
        logging.info(f"  {idx+1}. {combo}")
    
    valid_code = generate_test_code(op_name, inputs, valid_combinations, True)
    invalid_code = generate_test_code(op_name, inputs, invalid_combinations, False)
    
    valid_csv = generate_csv_content(op_name, inputs, valid_combinations, True)
    invalid_csv = generate_csv_content(op_name, inputs, invalid_combinations, False)
    
    output_file = f"{output_dir}/{op_name}_dtype_combinations.txt"
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("=" * 80 + "\n")
        f.write(f"算子: {op_name}\n")
        f.write(f"Dtype 约束: {constraint_type}\n")
        f.write("=" * 80 + "\n\n")
        
        f.write("合法 dtype 组合测试用例:\n")
        f.write("-" * 80 + "\n")
        f.write(valid_code + "\n")
        
        f.write("\n非法 dtype 组合测试用例:\n")
        f.write("-" * 80 + "\n")
        f.write(invalid_code + "\n")
        
        f.write("\n合法 dtype 组合 CSV:\n")
        f.write("-" * 80 + "\n")
        f.write(valid_csv + "\n")
        
        f.write("\n非法 dtype 组合 CSV:\n")
        f.write("-" * 80 + "\n")
        f.write(invalid_csv + "\n")
        
        f.write("\n Dtype 组合 JSON:\n")
        f.write("-" * 80 + "\n")
        result = {
            "op_name": op_name,
            "constraint_type": constraint_type,
            "inputs": [{"name": inp.name, "param_type": inp.param_type, "data_types": inp.data_types} for inp in inputs],
            "valid_combinations": valid_combinations,
            "invalid_combinations": invalid_combinations
        }
        f.write(json.dumps(result, indent=2) + "\n")
    
    logging.info(f"\n已保存到文件: {output_file}")
    
    json_output = f"{output_dir}/{op_name}_dtype_combinations.json"
    with open(json_output, 'w', encoding='utf-8') as f:
        json.dump(result, f, indent=2)
    logging.info(f"JSON 输出: {json_output}")


if __name__ == "__main__":
    main()