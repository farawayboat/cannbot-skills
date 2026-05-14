import importlib.util
import sys
import unittest
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[3]
SCRIPT_DIR = ROOT / "ops" / "ascendc-st-design" / "scripts"
SCRIPT_PATH = SCRIPT_DIR / "generate_test_cases.py"
FACTOR_VALUES_SCRIPT_PATH = SCRIPT_DIR / "generate_factor_values.py"


def load_generate_test_cases():
    sys.path.insert(0, str(SCRIPT_DIR))
    spec = importlib.util.spec_from_file_location("generate_test_cases", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def load_generate_factor_values():
    sys.path.insert(0, str(SCRIPT_DIR))
    spec = importlib.util.spec_from_file_location("generate_factor_values", FACTOR_VALUES_SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class GenerateTestCasesTest(unittest.TestCase):
    def test_convert_to_ttk_format_handles_plain_acl_tensor_params(self):
        module = load_generate_test_cases()
        param_def = {
            "parameters": [
                {
                    "name": "x",
                    "type": "aclTensor",
                    "io_type": "input",
                    "dtype_with_ranges": [{"dtype": "float32"}],
                },
                {
                    "name": "y",
                    "type": "aclTensor",
                    "io_type": "output",
                    "dtype_with_ranges": [{"dtype": "float32"}],
                },
            ]
        }
        rows = pd.DataFrame(
            [
                {
                    "x.exist": True,
                    "x.shape": "[8]",
                    "x.dtype": "float32",
                    "x.value_range": "[-1, 1]",
                    "y.exist": True,
                    "y.shape": "[8]",
                    "y.dtype": "float32",
                }
            ]
        )

        result = module.convert_to_ttk_format(rows, param_def, "aclnnGeneric", "L0")

        self.assertEqual(len(result), 1)
        self.assertEqual(result.loc[0, "api_name"], "aclnnGeneric")
        self.assertIn("float32", result.loc[0, "tensor_dtypes"])

    def test_generate_error_cases_handles_unsupported_format(self):
        module = load_generate_test_cases()
        param_def = {
            "aclnn_name": "aclnnGeneric",
            "parameters": [
                {
                    "name": "x",
                    "type": "aclTensor",
                    "io_type": "input",
                    "dtype_with_ranges": [{"dtype": "float32"}],
                },
                {
                    "name": "residual",
                    "type": "aclTensor",
                    "io_type": "input",
                    "dtype_with_ranges": [{"dtype": "float32"}],
                },
                {
                    "name": "y",
                    "type": "aclTensor",
                    "io_type": "output",
                    "dtype_with_ranges": [{"dtype": "float32"}],
                },
            ],
        }
        factors = {
            "x": {
                "type": "aclTensor",
                "factors": {
                    "x.format": ["ND"],
                    "x.dimensions": [1, 2],
                    "x.dtype": ["float32"],
                    "x.value_range_float32": [[-1, 1]],
                },
            },
            "residual": {
                "type": "aclTensor",
                "factors": {
                    "residual.format": ["ND"],
                    "residual.dimensions": [1, 2],
                    "residual.dtype": ["float32"],
                    "residual.value_range_float32": [[-1, 1]],
                },
            },
        }
        constraints = {"metadata": {}, "constraints": []}

        cases = module.generate_error_cases(param_def, factors, constraints, verbose=False)

        self.assertTrue(any(case["error_type"] == "format_not_supported" for case in cases))


class GenerateFactorValuesTest(unittest.TestCase):
    def test_match_constraints_with_plural_targets_are_enforced(self):
        module = load_generate_factor_values()
        generator = module.FactorValueGenerator()
        generator.solver_config = {
            "solver": {
                "anchors": ["x.dimensions"],
                "derivation_order": {
                    "level_0": ["x.dimensions"],
                    "level_1": ["y.dimensions", "y.shape", "x.shape"],
                },
            }
        }
        generator.constraints_data = {
            "factors": {
                "x.dimensions": {"type": "dimensions", "param": "x"},
                "x.shape": {"type": "shape", "param": "x"},
                "y.dimensions": {"type": "dimensions", "param": "y"},
                "y.shape": {"type": "shape", "param": "y"},
            },
            "constraints": [
                {
                    "id": "IMPLICIT-SHAPE-x",
                    "type": "calculate",
                    "sources": ["x.dimensions"],
                    "target": "x.shape",
                    "expression": "derive_shape_from_dimensions(sources[0])",
                },
                {
                    "id": "MATCH-DIMENSIONS",
                    "type": "match",
                    "sources": ["x.dimensions"],
                    "targets": ["y.dimensions"],
                },
                {
                    "id": "MATCH-SHAPE",
                    "type": "match",
                    "sources": ["x.shape"],
                    "targets": ["y.shape"],
                    "rule": {"relation": "equal_shape"},
                },
            ],
        }
        generator.test_factors = {
            "x": {
                "type": "aclTensor",
                "factors": {"x.dimensions": [1, 2]},
            },
            "y": {
                "type": "aclTensor",
                "factors": {"y.dimensions": [1, 2]},
            },
        }
        generator.factors_def = generator.constraints_data["factors"]
        generator.constraints = generator.constraints_data["constraints"]
        generator.anchors = generator.solver_config["solver"]["anchors"]
        generator.derivation_order = generator.solver_config["solver"]["derivation_order"]

        cases = generator.generate_all_cases(max_cases=8)

        self.assertGreater(len(cases), 0)
        for case in cases:
            self.assertEqual(case["x.dimensions"], case["y.dimensions"])
            self.assertEqual(case["x.shape"], case["y.shape"])


if __name__ == "__main__":
    unittest.main()
