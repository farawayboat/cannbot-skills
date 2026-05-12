#!/usr/bin/env python3
"""
TuringAclnn 仓精度标准 YAML 转换脚本

将元精度标准 YAML 转换为 TuringAclnn 仓格式 YAML (op_precision_standard_vector.yml)

支持转换的场景：
1. 含 avg_re_rtol、max_re_rtol、rmse_rtol、small_value、small_value_atol 字段的浮点计算类
2. BinaryCompareStandard 标准的 dtype

不支持的场景（会提示错误）：
1. 随机类（含 p 字段）
2. 量化类 int 输出（含 atol 字段但无 avg_re_rtol 等）
3. 其他不支持的精度标准
"""

import argparse
import yaml
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple


REQUIRED_THRESHOLD_FIELDS = [
    "avg_re_rtol",
    "max_re_rtol",
    "rmse_rtol",
    "small_value",
    "small_value_atol",
]

UNSUPPORTED_FIELDS = ["p", "atol"]

DTYPE_SORT_ORDER = [
    "float16",
    "float32",
    "bfloat16",
    "hifloat32",
    "float8_e4m3",
    "float8_e5m2",
    "complex64",
    "complex32",
    "int8",
    "int16",
    "int32",
    "int64",
    "uint8",
    "uint16",
    "uint32",
    "uint64",
    "bool",
]


def extract_operator_name(yaml_content: Dict) -> str:
    """从元 YAML 提取算子名称，保留原始名称"""
    if "precision_standard" in yaml_content:
        op_name = yaml_content["precision_standard"].get("operator_name", "")
    else:
        op_name = yaml_content.get("operator_name", "")
    
    return op_name


def check_threshold_support(thresholds: Dict[str, Any]) -> Tuple[bool, str]:
    """检查阈值是否支持转换
    
    支持转换的场景：
    1. BinaryCompareStandard（int类/bool/非计算类）
    2. 包含全部5个阈值字段：avg_re_rtol、max_re_rtol、rmse_rtol、small_value、small_value_atol
    
    不支持的场景一律报错
    """
    
    standard = thresholds.get("standard", "")
    
    if standard == "BinaryCompareStandard":
        return True, ""
    
    for unsupported_field in UNSUPPORTED_FIELDS:
        if unsupported_field in thresholds:
            if unsupported_field == "p":
                return False, "随机类算子（含 p 字段）不支持 TuringAclnn 框架精度测试"
            if unsupported_field == "atol":
                return False, "量化类 int 输出（含 atol 字段）不支持 TuringAclnn 框架精度测试"
    
    has_all_required_fields = all(f in thresholds for f in REQUIRED_THRESHOLD_FIELDS)
    
    if not has_all_required_fields:
        missing_fields = [f for f in REQUIRED_THRESHOLD_FIELDS if f not in thresholds]
        return False, f"缺少必需阈值字段 [{', '.join(missing_fields)}]，不支持 TuringAclnn 框架精度测试"
    
    return True, ""


def convert_thresholds(thresholds: Dict[str, Any]) -> Dict[str, Any]:
    """转换阈值格式"""
    converted = {}
    
    standard = thresholds.get("standard", "")
    
    if standard == "BinaryCompareStandard":
        converted["standard"] = "BinaryCompareStandard"
    else:
        for field in REQUIRED_THRESHOLD_FIELDS:
            if field in thresholds:
                converted[field] = thresholds[field]
        converted["standard"] = "BenchmarkCompareStandard"
    
    return converted


def sort_dtypes(dtype_dict: Dict) -> Dict:
    """按预定顺序排序 dtype"""
    sorted_dict = {}
    
    for dtype in DTYPE_SORT_ORDER:
        if dtype in dtype_dict:
            sorted_dict[dtype] = dtype_dict[dtype]
    
    for dtype in dtype_dict:
        if dtype not in sorted_dict:
            sorted_dict[dtype] = dtype_dict[dtype]
    
    return sorted_dict


def convert_single_yaml(yaml_content: Dict) -> Tuple[Dict[str, Any], List[str]]:
    """转换单个元 YAML 为 TuringAclnn 格式"""
    
    errors = []
    
    op_name = extract_operator_name(yaml_content)
    
    if "precision_standard" in yaml_content:
        thresholds_section = yaml_content["precision_standard"].get("thresholds", {})
    else:
        thresholds_section = yaml_content.get("thresholds", {})
    
    converted_thresholds = {}
    
    for dtype, thresholds in thresholds_section.items():
        if dtype == "all_dtype":
            continue
        
        is_supported, error_msg = check_threshold_support(thresholds)
        
        if not is_supported:
            errors.append(f"{op_name}.{dtype}: {error_msg}")
            continue
        
        converted = convert_thresholds(thresholds)
        if converted:
            converted_thresholds[dtype] = converted
    
    converted_thresholds = sort_dtypes(converted_thresholds)
    
    result = {op_name: converted_thresholds}
    
    return result, errors


def load_existing_turing_yaml(file_path: Path) -> Dict[str, Any]:
    """加载已有的 TuringAclnn YAML 文件"""
    if file_path.exists():
        with open(file_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}


def merge_turing_yaml(existing: Dict, new_entry: Dict) -> Dict:
    """合并新的算子到已有 YAML"""
    merged = existing.copy()
    
    for op_name, thresholds in new_entry.items():
        if op_name in merged:
            merged[op_name].update(thresholds)
        else:
            merged[op_name] = thresholds
    
    return merged


def save_turing_yaml(data: Dict, file_path: Path):
    """保存 TuringAclnn YAML 文件"""
    file_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(file_path, "w", encoding="utf-8") as f:
        yaml.dump(data, f, default_flow_style=False, allow_unicode=True, sort_keys=False, Dumper=yaml.SafeDumper)


def convert_batch_yaml(source_yamls: List[Path], output_path: Path) -> Tuple[int, List[str]]:
    """批量转换多个元 YAML 并合并输出"""
    
    all_errors = []
    converted_count = 0
    
    existing_data = load_existing_turing_yaml(output_path)
    merged_data = existing_data.copy()
    
    for source_yaml in source_yamls:
        with open(source_yaml, "r", encoding="utf-8") as f:
            yaml_content = yaml.safe_load(f)
        
        if not yaml_content:
            all_errors.append(f"{source_yaml}: YAML 文件内容为空")
            continue
        
        converted, errors = convert_single_yaml(yaml_content)
        
        if errors:
            all_errors.extend(errors)
        
        if converted:
            op_name = list(converted.keys())[0]
            if converted[op_name]:
                merged_data = merge_turing_yaml(merged_data, converted)
                converted_count += 1
    
    if merged_data:
        save_turing_yaml(merged_data, output_path)
    
    return converted_count, all_errors


def main():
    parser = argparse.ArgumentParser(description="转换元精度标准 YAML 为 TuringAclnn 仓格式")
    
    parser.add_argument("--source", required=True, nargs="+",
                        help="源元 YAML 文件路径（支持多个文件）")
    parser.add_argument("--output", default="result/op_precision_standard_vector.yml",
                        help="输出 TuringAclnn YAML 文件路径")
    parser.add_argument("--append", action="store_true",
                        help="追加模式：如果输出文件已存在，将新算子追加到文件末尾")
    
    args = parser.parse_args()
    
    source_paths = [Path(s) for s in args.source]
    output_path = Path(args.output)
    
    for source_path in source_paths:
        if not source_path.exists():
            print(f"错误: 源文件不存在: {source_path}")
            return
    
    converted_count, errors = convert_batch_yaml(source_paths, output_path)
    
    if errors:
        print("\n=== TuringAclnn 框架不支持的场景 ===")
        for error in errors:
            print(f"  - {error}")
        print("\n提示: TuringAclnn 框架不支持该场景精度测试")
    
    if converted_count > 0:
        print(f"\n成功转换 {converted_count} 个算子")
        print(f"输出文件: {output_path}")
    else:
        print("\n无可用算子转换")


if __name__ == "__main__":
    main()