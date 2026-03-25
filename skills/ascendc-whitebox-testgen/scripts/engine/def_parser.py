"""Parse _def.cpp files into parsed_info.json format.

Extracts operator name, inputs, outputs, and attributes from the C++ operator
definition file used in Ascend C operator registration.

Usage:
    python -m engine.def_parser path/to/op_host/xxx_def.cpp [-o output.json]
"""
import argparse
import json
import os
import re
import sys
from typing import List


GE_DT_MAP = {
    'ge::DT_FLOAT16': 'float16',
    'ge::DT_BF16': 'bfloat16',
    'ge::DT_FLOAT': 'float32',
    'ge::DT_FLOAT64': 'float64',
    'ge::DT_INT8': 'int8',
    'ge::DT_INT16': 'int16',
    'ge::DT_INT32': 'int32',
    'ge::DT_INT64': 'int64',
    'ge::DT_UINT8': 'uint8',
    'ge::DT_BOOL': 'bool',
    'ge::DT_INT4': 'int4',
    'ge::DT_HIFLOAT8': 'hifloat8',
    'ge::DT_FLOAT8_E5M2': 'float8_e5m2',
    'ge::DT_FLOAT8_E4M3FN': 'float8_e4m3fn',
    'ge::DT_FLOAT4_E2M1': 'float4_e2m1',
    'ge::DT_FLOAT4_E1M2': 'float4_e1m2',
}

# Well-known attribute value spaces
KNOWN_ATTR_VALUES = {
    'reduction': ['mean', 'sum', 'none'],
    'approximate': ['none', 'tanh'],
    'round_mode': ['rint', 'truncation', 'floor', 'ceil'],
    'quant_mode': ['perchannel', 'pertensor', 'dynamic', 'static'],
    'activation_type': ['relu', 'sigmoid', 'tanh', 'gelu', 'none'],
    'mode': ['mean', 'sum', 'none'],
}


def parse_def_cpp(filepath: str) -> dict:
    """Parse a _def.cpp file into parsed_info dict.

    Args:
        filepath: Path to *_def.cpp file.

    Returns:
        Dict with keys: name, inputs, outputs, attributes.
    """
    with open(filepath) as f:
        content = f.read()

    # Extract operator name from class declaration
    m = re.search(r'class\s+(\w+)\s*:\s*public\s+OpDef', content)
    op_class = m.group(1) if m else 'Unknown'
    op_name = _camel_to_snake(op_class)

    # Detect platform-specific config sections
    has_950_config = bool(re.search(r'config[_]?950\b', content))

    if has_950_config:
        config_pattern = re.search(
            r'(config[_]?950|regbaseConfig|aicoreConfig950).*?'
            r'AddConfig\s*\(\s*"ascend950"',
            content, re.DOTALL,
        )
        config_section = config_pattern.group(0) if config_pattern else content
    else:
        config_section = content

    # Parse inputs and outputs
    if has_950_config:
        inputs = _extract_io(config_section, content, 'Input')
        outputs = _extract_io(config_section, content, 'Output')
    else:
        inputs = _extract_io(content, content, 'Input')
        outputs = _extract_io(content, content, 'Output')

    # Parse attributes
    attributes = _extract_attributes(content)

    # Detect supported platforms
    platforms = _extract_platforms(content)

    return {
        'name': op_name,
        'inputs': inputs,
        'outputs': outputs,
        'attributes': attributes,
        'platforms': platforms,
    }


def _camel_to_snake(name: str) -> str:
    """Convert CamelCase to snake_case, handling V2/V3 patterns."""
    result = re.sub(r'(?<!^)(?=[A-Z])', '_', name).lower()
    result = re.sub(r'_(\d)', r'\1', result)
    return result


def _extract_io(section: str, full_content: str, io_type: str) -> List[dict]:
    """Extract Input or Output definitions from a code section."""
    results = []
    pattern = rf'(?:this->|config[_]?\w*\.){io_type}\s*\(\s*"(\w+)"\s*\)'
    io_blocks = list(re.finditer(pattern, section))

    # Fall back to full content if section has no definitions
    if not io_blocks:
        io_blocks = list(re.finditer(pattern, full_content))
        section = full_content

    for i, match in enumerate(io_blocks):
        name = match.group(1)
        start = match.end()
        # Use next IO block start as boundary (or generous window for last block)
        if i + 1 < len(io_blocks):
            end = io_blocks[i + 1].start()
        else:
            end = min(start + 10000, len(section))
        rest = section[start:end]

        # ParamType
        pt_match = re.search(r'\.ParamType\s*\(\s*(\w+)\s*\)', rest)
        param_type = pt_match.group(1) if pt_match else 'REQUIRED'

        # DataType
        dtypes = _extract_dtypes(rest, full_content)

        # Format
        fmt_match = re.search(r'\.Format\s*\(\s*\{([^}]+)\}', rest)
        if fmt_match:
            raw_fmts = [f.strip() for f in fmt_match.group(1).split(',')]
            formats = list(dict.fromkeys(
                f.replace('ge::FORMAT_', '') for f in raw_fmts
            ))
        else:
            formats = ['ND']

        results.append({
            'name': name,
            'param_type': param_type,
            'dtype': dtypes,
            'format': formats,
        })
    return results


def _extract_dtypes(rest: str, full_content: str) -> List[str]:
    """Extract dtype list from a chained method call context."""
    dt_match = re.search(r'\.DataType\s*\(\s*\{([^}]+)\}', rest)
    if dt_match:
        raw_types = [t.strip() for t in dt_match.group(1).split(',')]
        dtypes = []
        for rt in raw_types:
            mapped = GE_DT_MAP.get(rt)
            if mapped and mapped not in dtypes:
                dtypes.append(mapped)
        return dtypes or ['float16']

    # Variable reference
    dt_var_match = re.search(r'\.DataType\s*\(\s*(\w+)\s*\)', rest)
    if dt_var_match:
        var_name = dt_var_match.group(1)
        var_def = re.search(rf'{var_name}\s*=\s*\{{([^}}]+)\}}', full_content)
        if var_def:
            raw_types = [t.strip() for t in var_def.group(1).split(',')]
            dtypes = []
            for rt in raw_types:
                mapped = GE_DT_MAP.get(rt)
                if mapped and mapped not in dtypes:
                    dtypes.append(mapped)
            return dtypes or ['float16']

    return ['float16']


def _resolve_constexprs(content: str) -> dict:
    """Extract constexpr definitions from C++ source."""
    consts = {}
    for m in re.finditer(
        r'constexpr\s+(?:uint32_t|int32_t|int|float|double)\s+(\w+)\s*=\s*([^;]+);',
        content,
    ):
        name = m.group(1)
        val_str = m.group(2).strip()
        try:
            if '.' in val_str:
                consts[name] = float(val_str)
            else:
                consts[name] = int(val_str)
        except ValueError:
            consts[name] = val_str
    return consts


def _extract_attributes(content: str) -> List[dict]:
    """Extract attribute definitions from the full content."""
    constexprs = _resolve_constexprs(content)
    attributes = []
    # Match Attr("name").AttrType(X) optionally followed by .Version(...) then .Type(default)
    attr_pattern = re.finditer(
        r'(?:this->)?Attr\s*\(\s*"(\w+)"\s*\)\s*'
        r'\.AttrType\s*\(\s*(\w+)\s*\)\s*'
        r'(?:\.Version\s*\([^)]*\)\s*)?'
        r'\.(\w+)\s*\(([^)]*)\)',
        content,
    )
    for am in attr_pattern:
        attr_name = am.group(1)
        value_type = am.group(3)  # Float/Int/Bool/String/ListInt/...
        default_raw = am.group(4).strip()
        # Resolve constexpr references
        if default_raw in constexprs:
            default_raw = str(constexprs[default_raw])

        type_map = {
            'Float': 'float', 'Int': 'int', 'Bool': 'bool',
            'String': 'string', 'ListInt': 'list_int', 'ListFloat': 'list_float',
        }
        attr_type = type_map.get(value_type, 'string')

        default_value = _parse_default(attr_type, default_raw)
        is_dtype_enum = (attr_name == 'dst_type' and attr_type == 'int')

        attr_entry = {
            'name': attr_name,
            'type': attr_type,
            'default_value': default_value,
        }
        if is_dtype_enum:
            attr_entry['is_dtype_enum'] = True
        if attr_type == 'string' and attr_name in KNOWN_ATTR_VALUES:
            attr_entry['allowed_values'] = KNOWN_ATTR_VALUES[attr_name]

        attributes.append(attr_entry)
    return attributes


def _parse_default(attr_type: str, raw: str):
    """Parse default value string to appropriate Python type."""
    if attr_type == 'float':
        try:
            return float(raw) if raw else 0.0
        except ValueError:
            return 0.0
    elif attr_type == 'int':
        if raw.startswith('ge::DT_'):
            dt_val_map = {
                'ge::DT_INT8': 2, 'ge::DT_FLOAT16': 1, 'ge::DT_INT4': 29,
                'ge::DT_BF16': 27, 'ge::DT_FLOAT': 0, 'ge::DT_UINT8': 4,
            }
            return dt_val_map.get(raw, 0)
        try:
            return int(raw) if raw else 0
        except ValueError:
            return 0
    elif attr_type == 'bool':
        return raw.lower() == 'true'
    elif attr_type == 'string':
        return raw.strip('"').strip("'")
    elif attr_type == 'list_int':
        try:
            return [int(x.strip()) for x in raw.strip('{}').split(',') if x.strip()]
        except ValueError:
            return []
    return raw


def _extract_platforms(content: str) -> List[str]:
    """Extract supported platforms from AddConfig calls."""
    platforms = []
    for m in re.finditer(r'AddConfig\s*\(\s*"(\w+)"', content):
        platform = m.group(1)
        if platform not in platforms:
            platforms.append(platform)
    return platforms


def main():
    parser = argparse.ArgumentParser(
        description='Parse _def.cpp into parsed_info.json')
    parser.add_argument('def_file', help='Path to *_def.cpp file')
    parser.add_argument('-o', '--output', help='Output JSON path (default: stdout)')
    args = parser.parse_args()

    parsed = parse_def_cpp(args.def_file)

    if args.output:
        os.makedirs(os.path.dirname(args.output) or '.', exist_ok=True)
        with open(args.output, 'w', encoding='utf-8') as f:
            json.dump(parsed, f, ensure_ascii=False, indent=2)
        print(f"Wrote {args.output}")
        print(f"  Op: {parsed['name']}")
        print(f"  Inputs: {len(parsed['inputs'])} ({', '.join(i['name'] for i in parsed['inputs'])})")
        print(f"  Outputs: {len(parsed['outputs'])} ({', '.join(o['name'] for o in parsed['outputs'])})")
        print(f"  Attrs: {len(parsed['attributes'])} ({', '.join(a['name'] for a in parsed['attributes'])})")
        print(f"  Platforms: {', '.join(parsed['platforms'])}")
    else:
        json.dump(parsed, sys.stdout, ensure_ascii=False, indent=2)
        print()


if __name__ == '__main__':
    main()
