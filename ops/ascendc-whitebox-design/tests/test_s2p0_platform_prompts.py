#!/usr/bin/env python3
"""Regression tests for S2P0 platform ownership in whitebox prompts."""

from __future__ import annotations

import unittest
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
S2P0_PROMPTS = [
    SKILL_DIR / "references" / "prompts" / "S2P0-scout-kernel.md",
    SKILL_DIR / "references" / "prompts" / "S2P0-scout-tiling.md",
    SKILL_DIR / "references" / "prompts" / "S2P0-scout-verify.md",
]


class S2P0PlatformPromptTest(unittest.TestCase):
    def test_s2p0_prompts_delegate_platform_mapping_to_npu_arch(self) -> None:
        for path in S2P0_PROMPTS:
            with self.subTest(path=path.name):
                text = path.read_text(encoding="utf-8")

                self.assertIn("npu-arch", text)
                self.assertIn("本文件不维护", text)
                self.assertIn("platform.npu_arch_macro", text)
                self.assertIn("platform.arch_dir", text)
                self.assertNotIn("## 平台映射", text)
                self.assertNotIn("| NpuArch | __NPU_ARCH__ | Regbase 支持 | 代表芯片 |", text)
                self.assertNotIn("DAV_3510", text)
                self.assertNotIn("DAV_2201", text)
                self.assertNotIn("DAV_2002", text)
                self.assertNotIn("Ascend950", text)
                self.assertNotIn("Ascend910B", text)
                self.assertNotIn("Ascend310P", text)
                self.assertNotIn("arch35", text)


if __name__ == "__main__":
    unittest.main()
