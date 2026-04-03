#!/usr/bin/env python3
"""参数定义 YAML 校验脚本（组合覆盖模式 Step 1.3）"""

import sys
import yaml
from pathlib import Path


def load_yaml(filepath):
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)
    except yaml.YAMLError as e:
        print(f"[FAIL] YAML 解析错误: {e}")
        return None
    except FileNotFoundError:
        print(f"[FAIL] 文件不存在: {filepath}")
        return None


def validate_value_range(errors, path, value_range):
    if not isinstance(value_range, list):
        errors.append(f"{path}: value_range 必须是 list")
        return
    for k, item in enumerate(value_range):
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            errors.append(f"{path}[{k}]: 每项必须是 [min, max] 格式")


def validate(data):
    errors = []
    warnings = []

    if not isinstance(data, dict):
        errors.append("根节点必须是 dict")
        return errors, warnings

    params = data.get('parameters')
    if params is None:
        errors.append("缺少 'parameters' 节点")
        return errors, warnings

    if not isinstance(params, list):
        errors.append("'parameters' 必须是 list")
        return errors, warnings

    for i, param in enumerate(params):
        prefix = f"parameters[{i}]"

        if not isinstance(param, dict):
            errors.append(f"{prefix}: 条目必须是 dict")
            continue

        name = param.get('name', f'<未命名#{i}>')

        for field in ['name', 'type', 'required', 'io_type']:
            if field not in param:
                errors.append(f"{prefix}({name}): 缺少必填字段 '{field}'")

        ptype = param.get('type', '')
        io_type = param.get('io_type', '')

        if ptype == 'Tensor':
            for field in ['format', 'dimensions', 'dtype_with_ranges']:
                if field not in param:
                    errors.append(f"{prefix}({name}): Tensor 参数缺少 '{field}'")

            if 'dtype_with_ranges' in param and isinstance(param['dtype_with_ranges'], list):
                for j, entry in enumerate(param['dtype_with_ranges']):
                    if not isinstance(entry, dict):
                        errors.append(f"{prefix}({name}).dtype_with_ranges[{j}]: 条目必须是 dict")
                        continue
                    if 'dtype' not in entry:
                        errors.append(f"{prefix}({name}).dtype_with_ranges[{j}]: 缺少 'dtype'")
                    if io_type == 'output' and 'value_range' in entry:
                        warnings.append(f"{prefix}({name}).dtype_with_ranges[{j}]: output 参数不应定义 'value_range'")
                    if io_type == 'input' and 'value_range' in entry:
                        validate_value_range(errors, f"{prefix}({name}).dtype_with_ranges[{j}].value_range", entry['value_range'])

        elif ptype == 'Scalar':
            for field in ['is_enum', 'dtype_with_values']:
                if field not in param:
                    errors.append(f"{prefix}({name}): {ptype} 参数缺少 '{field}'")

            if io_type != 'input':
                errors.append(f"{prefix}({name}): Scalar 参数的 io_type 必须为 'input'")

            is_enum = param.get('is_enum', False)
            if 'dtype_with_values' in param and isinstance(param['dtype_with_values'], list):
                for j, entry in enumerate(param['dtype_with_values']):
                    if not isinstance(entry, dict):
                        errors.append(f"{prefix}({name}).dtype_with_values[{j}]: 条目必须是 dict")
                        continue
                    if 'dtype' not in entry:
                        errors.append(f"{prefix}({name}).dtype_with_values[{j}]: 缺少 'dtype'")
                    if is_enum and 'value' not in entry:
                        errors.append(f"{prefix}({name}).dtype_with_values[{j}]: enum 参数缺少 'value'")
                    if not is_enum and 'value_range' in entry:
                        validate_value_range(errors, f"{prefix}({name}).dtype_with_values[{j}].value_range", entry['value_range'])

        elif ptype == 'Attribute':
            for field in ['attr_type', 'is_enum', 'dtype_with_values']:
                if field not in param:
                    errors.append(f"{prefix}({name}): {ptype} 参数缺少 '{field}'")

            if io_type != 'input':
                errors.append(f"{prefix}({name}): Attribute 参数的 io_type 必须为 'input'")

            is_enum = param.get('is_enum', False)
            if 'dtype_with_values' in param and isinstance(param['dtype_with_values'], list):
                for j, entry in enumerate(param['dtype_with_values']):
                    if not isinstance(entry, dict):
                        errors.append(f"{prefix}({name}).dtype_with_values[{j}]: 条目必须是 dict")
                        continue
                    if 'dtype' not in entry:
                        errors.append(f"{prefix}({name}).dtype_with_values[{j}]: 缺少 'dtype'")
                    if is_enum and 'value' not in entry:
                        errors.append(f"{prefix}({name}).dtype_with_values[{j}]: enum 参数缺少 'value'")
                    if not is_enum and 'value_range' in entry:
                        sampling = entry.get('sampling')
                        vr_path = f"{prefix}({name}).dtype_with_values[{j}].value_range"
                        if sampling is not None:
                            if sampling != 'random':
                                errors.append(f"{prefix}({name}).dtype_with_values[{j}]: 'sampling' 只支持 'random'")
                            if not isinstance(entry['value_range'], list) or len(entry['value_range']) != 1:
                                errors.append(f"{vr_path}: 'sampling: random' 时 value_range 必须是单一 [min, max]")
                            else:
                                validate_value_range(errors, vr_path, entry['value_range'])
                        else:
                            validate_value_range(errors, vr_path, entry['value_range'])

        else:
            warnings.append(f"{prefix}({name}): 未知的 type '{ptype}'")

    return errors, warnings


def main():
    if len(sys.argv) != 2:
        print("用法: python validate_param_def.py <参数定义.yaml>")
        sys.exit(1)

    filepath = Path(sys.argv[1])
    data = load_yaml(filepath)
    if data is None:
        sys.exit(1)

    errors, warnings = validate(data)

    if errors:
        print(f"校验失败，发现 {len(errors)} 个错误:")
        for e in errors:
            print(f"  [ERROR] {e}")
    else:
        print("校验通过: 所有检查项均通过。")

    if warnings:
        print(f"\n发现 {len(warnings)} 个警告:")
        for w in warnings:
            print(f"  [WARN] {w}")

    sys.exit(1 if errors else 0)


if __name__ == '__main__':
    main()
