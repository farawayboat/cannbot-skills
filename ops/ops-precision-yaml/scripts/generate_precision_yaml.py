#!/usr/bin/env python3
"""
算子精度标准 YAML 生成脚本

根据 Level 等级、算子类别、精度标准类型和输出 dtype 生成精度标准 YAML 文件。
支持从 aclnn MD 文档提取输出 dtype，按 dtype 分组配置阈值，NA 值不配置。
"""

import argparse
import json
import re
import yaml
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any, List


COMMERCIAL_STANDARD = {
    "L0": {
        "float16": {"avg_re_rtol": 2, "max_re_rtol": 10, "rmse_rtol": 2, "small_value": 0.000488281, "small_value_atol": 1.52588e-05},
        "bfloat16": {"avg_re_rtol": 2, "max_re_rtol": 10, "rmse_rtol": 2, "small_value": 0.00390625, "small_value_atol": 1.52588e-05},
        "float32": {"avg_re_rtol": 2, "max_re_rtol": 10, "rmse_rtol": 2, "small_value": 6.10352e-05, "small_value_atol": 9.31323e-10},
        "hifloat32": {"avg_re_rtol": 2, "max_re_rtol": 10, "rmse_rtol": 2, "small_value": 0.000244141, "small_value_atol": 3.72529e-09},
        "float8_e4m3": {"avg_re_rtol": 2, "max_re_rtol": 10, "rmse_rtol": 2, "small_value": 0.0625, "small_value_atol": 0.015625},
        "float8_e5m2": {"avg_re_rtol": 2, "max_re_rtol": 10, "rmse_rtol": 2, "small_value": 0.125, "small_value_atol": 0.03125},
        "int类": {"standard": "BinaryCompareStandard"},
        "complex64": {"avg_re_rtol": 2, "max_re_rtol": 10, "rmse_rtol": 2, "small_value": 6.10352e-05, "small_value_atol": 9.31323e-10},
        "complex32": {"avg_re_rtol": 2, "max_re_rtol": 10, "rmse_rtol": 2, "small_value": 0.000488281, "small_value_atol": 1.52588e-05},
    },
    "L1": {
        "float16": {"avg_re_rtol": 1.5, "max_re_rtol": 5, "rmse_rtol": 1.5, "small_value": 0.000488281, "small_value_atol": 1.52588e-05},
        "bfloat16": {"avg_re_rtol": 1.5, "max_re_rtol": 5, "rmse_rtol": 1.5, "small_value": 0.00390625, "small_value_atol": 1.52588e-05},
        "float32": {"avg_re_rtol": 1.5, "max_re_rtol": 5, "rmse_rtol": 1.5, "small_value": 6.10352e-05, "small_value_atol": 9.31323e-10},
        "hifloat32": {"avg_re_rtol": 1.5, "max_re_rtol": 5, "rmse_rtol": 1.5, "small_value": 0.000244141, "small_value_atol": 3.72529e-09},
        "float8_e4m3": {"avg_re_rtol": 1.5, "max_re_rtol": 5, "rmse_rtol": 1.5, "small_value": 0.0625, "small_value_atol": 0.015625},
        "float8_e5m2": {"avg_re_rtol": 1.5, "max_re_rtol": 5, "rmse_rtol": 1.5, "small_value": 0.125, "small_value_atol": 0.03125},
        "int类": {"standard": "BinaryCompareStandard"},
        "complex64": {"avg_re_rtol": 1.5, "max_re_rtol": 5, "rmse_rtol": 1.5, "small_value": 6.10352e-05, "small_value_atol": 9.31323e-10},
        "complex32": {"avg_re_rtol": 1.5, "max_re_rtol": 5, "rmse_rtol": 1.5, "small_value": 0.000488281, "small_value_atol": 1.52588e-05},
    },
    "L2": {
        "float16": {"avg_re_rtol": 1.2, "max_re_rtol": 2, "rmse_rtol": 1.2, "small_value": 0.000488281, "small_value_atol": 1.52588e-05},
        "bfloat16": {"avg_re_rtol": 1.2, "max_re_rtol": 2, "rmse_rtol": 1.2, "small_value": 0.00390625, "small_value_atol": 1.52588e-05},
        "float32": {"avg_re_rtol": 1.2, "max_re_rtol": 2, "rmse_rtol": 1.2, "small_value": 6.10352e-05, "small_value_atol": 9.31323e-10},
        "hifloat32": {"avg_re_rtol": 1.2, "max_re_rtol": 2, "rmse_rtol": 1.2, "small_value": 0.000244141, "small_value_atol": 3.72529e-09},
        "float8_e4m3": {"avg_re_rtol": 1.2, "max_re_rtol": 2, "rmse_rtol": 1.2, "small_value": 0.0625, "small_value_atol": 0.015625},
        "float8_e5m2": {"avg_re_rtol": 1.2, "max_re_rtol": 2, "rmse_rtol": 1.2, "small_value": 0.125, "small_value_atol": 0.03125},
        "int类": {"standard": "BinaryCompareStandard"},
        "complex64": {"avg_re_rtol": 1.2, "max_re_rtol": 2, "rmse_rtol": 1.2, "small_value": 6.10352e-05, "small_value_atol": 9.31323e-10},
        "complex32": {"avg_re_rtol": 1.2, "max_re_rtol": 2, "rmse_rtol": 1.2, "small_value": 0.000488281, "small_value_atol": 1.52588e-05},
    },
}

COMMUNITY_STANDARD = {
    "float16": {"avg_re_rtol": 0.000976563, "max_re_rtol": 0.009765625},
    "bfloat16": {"avg_re_rtol": 0.0078125, "max_re_rtol": 0.078125},
    "float32": {"avg_re_rtol": 0.00012207, "max_re_rtol": 0.001220703},
    "hifloat32": {"avg_re_rtol": 0.000488281, "max_re_rtol": 0.004882813},
    "float8_e4m3": {"avg_re_rtol": 0.125, "max_re_rtol": 1.25},
    "float8_e5m2": {"avg_re_rtol": 0.25, "max_re_rtol": 2.5},
    "int类": {"standard": "BinaryCompareStandard"},
    "complex64": {"avg_re_rtol": 0.00012207, "max_re_rtol": 0.001220703},
    "complex32": {"avg_re_rtol": 0.000976563, "max_re_rtol": 0.009765625},
}

QUANT_INT_STANDARD = {"atol": 1}

RANDOM_STANDARD = {"p": 0.01}

NON_COMPUTE_STANDARD = {"standard": "BinaryCompareStandard"}

DTYPE_MAP = {
    "float16": "float16",
    "fp16": "float16",
    "float32": "float32",
    "fp32": "float32",
    "bfloat16": "bfloat16",
    "bf16": "bfloat16",
    "hifloat32": "hifloat32",
    "float8_e4m3": "float8_e4m3",
    "float8_e5m2": "float8_e5m2",
    "int8": "int类",
    "int16": "int类",
    "int32": "int类",
    "int64": "int类",
    "uint8": "int类",
    "uint16": "int类",
    "uint32": "int类",
    "uint64": "int类",
    "bool": "bool",
    "complex64": "complex64",
    "complex128": "complex64",
    "complex32": "complex32",
}

STANDARD_TYPE_MAP = {
    "商业标准": "commercial_standard",
    "社区标准": "experimental_standard",
    "自定义": "custom",
}

DTYPE_PATTERN = re.compile(
    r"(float16|float32|bfloat16|bf16|hifloat32|fp16|fp32|"
    r"float8_e4m3|float8_e5m2|float8_e4m3fn|float8_e5m2fn|"
    r"int8|int16|int32|int64|uint8|uint16|uint32|uint64|bool|"
    r"complex64|complex128|complex32)",
    re.IGNORECASE
)


def extract_output_dtypes_from_md(md_path: str) -> List[str]:
    """
    从 aclnn MD 文档提取输出 dtype 列表
    
    查找输出参数（io_type 为 output）的数据类型定义
    """
    md_file = Path(md_path)
    if not md_file.exists():
        return []
    
    content = md_file.read_text(encoding="utf-8")
    output_dtypes = set()
    
    patterns = [
        re.compile(r"输出.*dtype[^\n]*\n[^\n]*", re.IGNORECASE),
        re.compile(r"output.*dtype[^\n]*\n[^\n]*", re.IGNORECASE),
        re.compile(r"数据类型[^\n]*\n[^\n]*", re.IGNORECASE),
        re.compile(r"dtype[^\n]*(float|int)[^\n]*", re.IGNORECASE),
    ]
    
    for pattern in patterns:
        matches = pattern.findall(content)
        for match in matches:
            dtype_matches = DTYPE_PATTERN.findall(match)
            for dtype in dtype_matches:
                output_dtypes.add(dtype.lower().replace("-", "_"))
    
    if not output_dtypes:
        dtype_matches = DTYPE_PATTERN.findall(content)
        for dtype in dtype_matches:
            output_dtypes.add(dtype.lower().replace("-", "_"))
    
    return list(output_dtypes)


def normalize_dtype(dtype: str) -> str:
    dtype_lower = dtype.lower().replace("-", "_").replace(" ", "")
    return DTYPE_MAP.get(dtype_lower, dtype_lower)


def get_dtype_thresholds(
    dtype: str,
    level: str,
    precision_standard: str,
    operator_type: str,
) -> Dict[str, Any]:
    
    normalized_dtype = normalize_dtype(dtype)
    thresholds = {}
    
    if operator_type == "非计算类":
        thresholds = NON_COMPUTE_STANDARD.copy()
        thresholds["standard"] = "BinaryCompareStandard"
        return thresholds
    
    if operator_type == "随机类":
        thresholds = RANDOM_STANDARD.copy()
        thresholds["standard"] = "experimental_standard"
        return thresholds
    
    if operator_type in ["量化类", "量化类-整数型量化"] and normalized_dtype == "int类":
        thresholds = QUANT_INT_STANDARD.copy()
        if precision_standard == "商业标准":
            thresholds["standard"] = "commercial_standard"
        else:
            thresholds["standard"] = "experimental_standard"
        return thresholds
    
    if normalized_dtype == "int类":
        thresholds = {"standard": "BinaryCompareStandard"}
        return thresholds
    
    if normalized_dtype == "bool":
        thresholds = {"standard": "BinaryCompareStandard"}
        return thresholds
    
    if precision_standard == "社区标准":
        base_thresholds = COMMUNITY_STANDARD.get(normalized_dtype, {})
        thresholds = base_thresholds.copy()
        thresholds["standard"] = "experimental_standard"
        return thresholds
    
    if precision_standard == "商业标准":
        level_thresholds = COMMERCIAL_STANDARD.get(level, {})
        base_thresholds = level_thresholds.get(normalized_dtype, {})
        thresholds = base_thresholds.copy()
        thresholds["standard"] = "commercial_standard"
        return thresholds
    
    thresholds["standard"] = "custom"
    return thresholds


def generate_precision_yaml(
    operator_name: str,
    level: str,
    operator_type: str,
    precision_standard: str,
    output_dtypes: List[str],
    custom_thresholds: Optional[Dict] = None,
    source_document: Optional[str] = None,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    
    standard_type = STANDARD_TYPE_MAP.get(precision_standard, precision_standard)
    
    thresholds_by_dtype = {}
    
    for dtype in output_dtypes:
        normalized_dtype = normalize_dtype(dtype)
        dtype_key = normalized_dtype if normalized_dtype != "int类" else dtype.lower()
        
        if operator_type == "非计算类":
            thresholds_by_dtype[dtype_key] = {"standard": "BinaryCompareStandard"}
        elif operator_type == "随机类":
            thresholds_by_dtype[dtype_key] = {"p": 0.01, "standard": "experimental_standard"}
        else:
            dtype_thresholds = get_dtype_thresholds(dtype, level, precision_standard, operator_type)
            
            if custom_thresholds and dtype in custom_thresholds:
                for key, value in custom_thresholds[dtype].items():
                    dtype_thresholds[key] = value
                dtype_thresholds["standard"] = "custom"
            
            thresholds_by_dtype[dtype_key] = dtype_thresholds
    
    return {operator_name: thresholds_by_dtype}


def generate_batch_yaml(batch_config: Dict) -> List[Dict[str, Any]]:
    results = []
    operators = batch_config.get("operators", [])
    
    for op_config in operators:
        # 使用默认值：当开发设计文档未明确时，默认社区标准L0
        yaml_content = generate_precision_yaml(
            operator_name=op_config.get("operator_name", ""),
            level=op_config.get("level", "L0"),  # 默认L0
            operator_type=op_config.get("operator_type", "计算类"),  # 默认计算类
            precision_standard=op_config.get("precision_standard", "社区标准"),  # 默认社区标准
            output_dtypes=op_config.get("output_dtypes", ["float16"]),
            custom_thresholds=op_config.get("custom_thresholds"),
            source_document=op_config.get("source_document"),
            notes=op_config.get("notes"),
        )
        results.append(yaml_content)
    
    return results


def main():
    parser = argparse.ArgumentParser(description="生成算子精度标准 YAML 文件")
    
    # 核心参数（可选，有默认值）
    parser.add_argument("--operator-name", required=True, help="算子名称（aclnn接口名）")
    parser.add_argument("--level", default="L0", choices=["L0", "L1", "L2"], 
                        help="Level等级（默认L0，当开发设计文档未明确时使用社区标准L0）")
    parser.add_argument("--operator-type", default="计算类",
                        choices=["非计算类", "计算类", "量化类", "量化类-整数型量化", "量化类-浮点型量化", "随机类"],
                        help="算子类别（默认计算类）")
    parser.add_argument("--precision-standard", default="社区标准",
                        choices=["商业标准", "社区标准", "自定义"],
                        help="精度标准类型（默认社区标准，当开发设计文档未明确交付标准时使用）")
    
    # 文档和dtype参数
    parser.add_argument("--aclnn-md", default=None,
                        help="aclnn接口MD文档路径，用于提取输出dtype")
    parser.add_argument("--output-dtypes", nargs="+", default=None,
                        help="输出数据类型列表（仅当用户明确告知 dtype 时使用，否则建议使用 --aclnn-md）")
    
    # 可选参数
    parser.add_argument("--custom-thresholds", type=str, default=None,
                        help="自定义阈值（JSON格式，按dtype分组）")
    parser.add_argument("--source-document", default=None, help="源文档路径")
    parser.add_argument("--notes", default=None, help="备注说明")
    parser.add_argument("--output", default=None, help="输出 YAML 文件路径（可选，默认输出到标准目录）")
    parser.add_argument("--output-dir", default="D:/z30039325/personal/test-dev/agent-testing/configs",
                        help="输出基准目录（默认agent-testing/configs）")
    
    # 批量处理参数
    parser.add_argument("--batch-config", default=None, help="批量配置 YAML 文件路径")
    parser.add_argument("--batch-output-dir", default=None, help="批量输出基准目录（默认agent-testing/configs）")
    
    args = parser.parse_args()
    
    if args.batch_config:
        batch_path = Path(args.batch_config)
        if not batch_path.exists():
            print(f"错误: 批量配置文件不存在: {args.batch_config}")
            return
        
        with open(batch_path, "r", encoding="utf-8") as f:
            batch_config = yaml.safe_load(f)
        
        # 显示批量处理默认策略
        print("批量生成模式:")
        print("注意: 仅商业标准写入op_precision_standard_vector.yml")
        
        results = generate_batch_yaml(batch_config)
        
# 累加写入所有算子
        existing_data_commercial = {}
        existing_data_community = {}
        output_path_commercial = None
        output_path_community = None
        
        REQUIRED_FIELDS = ["avg_re_rtol", "max_re_rtol", "rmse_rtol", "small_value", "small_value_atol"]
        
        for yaml_content in results:
            op_name = list(yaml_content.keys())[0]
            dtype_thresholds = yaml_content[op_name]
            
            # 检查标准类型
            standard_type = ""
            is_commercial = False
            is_binary = False
            is_community = False
            
            for dtype, thresholds in dtype_thresholds.items():
                if thresholds.get("standard") == "commercial_standard":
                    if all(field in thresholds for field in REQUIRED_FIELDS):
                        is_commercial = True
                        standard_type = "商业标准"
                        break
                elif thresholds.get("standard") == "BinaryCompareStandard":
                    is_binary = True
                    standard_type = "二进制一致标准"
                    break
                elif thresholds.get("standard") == "experimental_standard":
                    is_community = True
                    standard_type = "社区标准"
                    break
            
            # 写入对应文件
            if is_commercial or is_binary:
                if output_path_commercial is None:
                    batch_output_dir = Path(args.batch_output_dir or args.output_dir)
                    turing_standard_dir = batch_output_dir / "TuringAclnn_standard"
                    turing_standard_dir.mkdir(parents=True, exist_ok=True)
                    output_path_commercial = turing_standard_dir / "op_precision_standard_vector.yml"
                    
                    if output_path_commercial.exists():
                        try:
                            with open(output_path_commercial, "r", encoding="utf-8") as f:
                                existing_data_commercial = yaml.safe_load(f) or {}
                        except Exception as e:
                            print(f"读取已有文件失败: {e}")
                
                existing_data_commercial.update(yaml_content)
                print(f"写入: {op_name} ({standard_type}) → op_precision_standard_vector.yml")
            
            elif is_community:
                if output_path_community is None:
                    batch_output_dir = Path(args.batch_output_dir or args.output_dir)
                    turing_standard_dir = batch_output_dir / "TuringAclnn_standard"
                    turing_standard_dir.mkdir(parents=True, exist_ok=True)
                    output_path_community = turing_standard_dir / "op_precision_community_standard.yml"
                    
                    if output_path_community.exists():
                        try:
                            with open(output_path_community, "r", encoding="utf-8") as f:
                                existing_data_community = yaml.safe_load(f) or {}
                        except Exception as e:
                            print(f"读取已有文件失败: {e}")
                
                existing_data_community.update(yaml_content)
                print(f"写入: {op_name} ({standard_type}) → op_precision_community_standard.yml")
            
            else:
                print(f"跳过: {op_name} (未知标准类型)")
            
            # 同时生成原始精度标准文件
            batch_output_dir = Path(args.batch_output_dir or args.output_dir)
            original_standard_dir = batch_output_dir / op_name / "standard"
            original_standard_dir.mkdir(parents=True, exist_ok=True)
            original_standard_path = original_standard_dir / f"{op_name}_precision_standard.yml"
            
            op_config_item = next((item for item in operators if item.get("operator_name") == op_name), {})
            original_yaml_content = {
                "precision_standard": {
                    "operator_name": op_name,
                    "level": op_config_item.get("level", "L0"),
                    "operator_type": op_config_item.get("operator_type", "计算类"),
                    "precision_standard_type": "commercial_standard" if is_commercial else ("BinaryCompareStandard" if is_binary else "experimental_standard"),
                    "thresholds": dtype_thresholds,
                    "metadata": {
                        "generated_time": datetime.now().isoformat(),
                        "source_document": op_config_item.get("source_document", ""),
                        "notes": op_config_item.get("notes", ""),
                    }
                }
            }
            
            with open(original_standard_path, "w", encoding="utf-8") as f:
                yaml.dump(original_yaml_content, f, default_flow_style=False, allow_unicode=True, sort_keys=False)
            
            print(f"原始标准: {original_standard_path}")
        
        # 写入文件
        if output_path_commercial and existing_data_commercial:
            with open(output_path_commercial, "w", encoding="utf-8") as f:
                yaml.dump(existing_data_commercial, f, default_flow_style=False, allow_unicode=True, sort_keys=False)
            print(f"商业/二进制标准文件: {output_path_commercial} ({len(existing_data_commercial)}个算子)")
        
        if output_path_community and existing_data_community:
            with open(output_path_community, "w", encoding="utf-8") as f:
                yaml.dump(existing_data_community, f, default_flow_style=False, allow_unicode=True, sort_keys=False)
            print(f"社区标准文件: {output_path_community} ({len(existing_data_community)}个算子)")
        
        return
    
    output_dtypes = args.output_dtypes
    if not output_dtypes:
        if args.aclnn_md:
            output_dtypes = extract_output_dtypes_from_md(args.aclnn_md)
            if output_dtypes:
                print(f"从 MD 文档提取的输出 dtype: {output_dtypes}")
            else:
                print("错误: 无法从 MD 文档提取输出 dtype")
                print("请检查 MD 文档格式，或使用 --output-dtypes 手动指定")
                return
        else:
            print("错误: 必须指定 --aclnn-md 参数从 MD 文档提取输出 dtype")
            print("除非用户明确告知输出 dtype，才可使用 --output-dtypes 替代")
            return
    
    custom_thresholds = None
    if args.custom_thresholds:
        try:
            custom_thresholds = json.loads(args.custom_thresholds)
        except json.JSONDecodeError as e:
            print(f"错误: 自定义阈值 JSON 解析失败: {e}")
            return
    
    source_doc = args.source_document or args.aclnn_md
    
    # 显示参数信息（包括默认值）
    print(f"算子名称: {args.operator_name}")
    print(f"Level等级: {args.level} (默认L0)")
    print(f"算子类别: {args.operator_type}")
    print(f"精度标准: {args.precision_standard} (默认社区标准)")
    
    if args.precision_standard == "社区标准" and args.level == "L0":
        print("提示: 使用默认策略（社区标准L0），适用于开发设计文档未明确交付标准的情况")
    
    yaml_content = generate_precision_yaml(
        operator_name=args.operator_name,
        level=args.level,
        operator_type=args.operator_type,
        precision_standard=args.precision_standard,
        output_dtypes=output_dtypes,
        custom_thresholds=custom_thresholds,
        source_document=source_doc,
        notes=args.notes,
    )
    
    # 检查是否为商业标准（含5个必需字段）或二进制一致标准或社区标准
    REQUIRED_FIELDS = ["avg_re_rtol", "max_re_rtol", "rmse_rtol", "small_value", "small_value_atol"]
    
    dtype_thresholds = yaml_content[args.operator_name]
    is_commercial = False
    is_binary = False
    is_community = False
    standard_type = ""
    
    for dtype, thresholds in dtype_thresholds.items():
        if thresholds.get("standard") == "commercial_standard":
            if all(field in thresholds for field in REQUIRED_FIELDS):
                is_commercial = True
                standard_type = "商业标准"
                break
        elif thresholds.get("standard") == "BinaryCompareStandard":
            is_binary = True
            standard_type = "二进制一致标准"
            break
        elif thresholds.get("standard") == "experimental_standard":
            is_community = True
            standard_type = "社区标准"
            break
    
    # 构建输出路径
    if args.output:
        output_path = Path(args.output)
    else:
        output_dir = Path(args.output_dir)
        turing_standard_dir = output_dir / "TuringAclnn_standard"
        turing_standard_dir.mkdir(parents=True, exist_ok=True)
        
        # 商业标准/二进制一致 → op_precision_standard_vector.yml
        # 社区标准 → op_precision_community_standard.yml
        if is_commercial or is_binary:
            output_path = turing_standard_dir / "op_precision_standard_vector.yml"
        elif is_community:
            output_path = turing_standard_dir / "op_precision_community_standard.yml"
        else:
            print(f"跳过: {args.operator_name} (未知标准类型)")
            return
    
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    # 累加写入：读取已有内容并更新
    existing_data = {}
    if output_path.exists():
        try:
            with open(output_path, "r", encoding="utf-8") as f:
                existing_data = yaml.safe_load(f) or {}
        except Exception as e:
            print(f"读取已有文件失败: {e}")
    
    existing_data.update(yaml_content)
    
    with open(output_path, "w", encoding="utf-8") as f:
        yaml.dump(existing_data, f, default_flow_style=False, allow_unicode=True, sort_keys=False)
    
    print(f"生成精度标准 YAML: {output_path}")
    print(f"算子名称: {args.operator_name}")
    print(f"状态: {standard_type}已写入")
    
    # 同时生成原始精度标准文件（按算子名称分目录）
    original_standard_dir = output_dir / args.operator_name / "standard"
    original_standard_dir.mkdir(parents=True, exist_ok=True)
    original_standard_path = original_standard_dir / f"{args.operator_name}_precision_standard.yml"
    
    # 原始精度标准包含完整元数据
    original_yaml_content = {
        "precision_standard": {
            "operator_name": args.operator_name,
            "level": args.level,
            "operator_type": args.operator_type,
            "precision_standard_type": "commercial_standard" if is_commercial else ("BinaryCompareStandard" if is_binary else "experimental_standard"),
            "thresholds": dtype_thresholds,
            "metadata": {
                "generated_time": datetime.now().isoformat(),
                "source_document": source_doc or "",
                "notes": args.notes or "",
            }
        }
    }
    
    with open(original_standard_path, "w", encoding="utf-8") as f:
        yaml.dump(original_yaml_content, f, default_flow_style=False, allow_unicode=True, sort_keys=False)
    
    print(f"原始标准文件: {original_standard_path}")


if __name__ == "__main__":
    main()