"""Convert test_cases.json to CSV (UTF-8 BOM for Excel compatibility)."""
import csv
import json
import sys
from typing import List


# Fields to include in CSV output (order matters)
CSV_FIELDS = [
    'testcase_name', 'op_name', 'stc_inputs', 'stc_input_dtypes',
    'stc_outputs', 'output_dtypes', 'stc_input_formats', 'output_formats',
    'other_compilation_params', 'input_data_ranges', 'precision_tolerances',
    'remark', 'reason', 'expected_output',
]


def _serialize(val):
    """Serialize a value for CSV cell."""
    if val is None:
        return ''
    if isinstance(val, (dict, list)):
        return json.dumps(val, ensure_ascii=False)
    return str(val)


def json_to_csv(json_path: str, csv_path: str = None):
    """Convert test_cases.json to CSV."""
    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    test_cases = data.get('test_cases', data)

    if csv_path is None:
        csv_path = json_path.replace('.json', '.csv')

    with open(csv_path, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS,
                                extrasaction='ignore')
        writer.writeheader()
        for case in test_cases.values():
            row = {field: _serialize(case.get(field)) for field in CSV_FIELDS}
            writer.writerow(row)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: json_to_csv.py <input.json> [output.csv]")
        sys.exit(1)
    csv_out = sys.argv[2] if len(sys.argv) > 2 else None
    json_to_csv(sys.argv[1], csv_out)
    print(f"Done: {csv_out or sys.argv[1].replace('.json', '.csv')}")
