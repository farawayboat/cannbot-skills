#!/usr/bin/env python3
"""Unified, robust NPU device information parser.

Design principles (from first principles):
1. npu-smi is a CLI for humans, not machines. Its output format changes.
2. The ONLY reliable npu-smi outputs are:
   a. `npu-smi info -t <type> -i <id>` -> key:value format (stable)
   b. `npu-smi info -m` -> fixed-width mapping (relatively stable)
3. `npu-smi info` (main table) is UNRELIABLE and must NEVER be parsed
   for critical data. It is used ONLY as last-resort fallback.
4. All parsing results are validated. Format mismatch -> explicit warning,
   never silent wrong data.
5. Every query returns (value, confidence, warnings).

Usage:
    python3 _npu_info.py --list              # list all NPU devices
    python3 _npu_info.py --json              # full info as JSON
    python3 _npu_info.py --health            # health status only
    python3 _npu_info.py --chip-name         # chip names only

Import:
    from _npu_info import NpuInfoCollector
    collector = NpuInfoCollector()
    for npu_id in collector.get_npu_ids():
        print(collector.get_health(npu_id))
"""

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


@dataclass
class ParseResult:
    """Result of a parse operation with confidence and warnings."""
    value: any
    confidence: str  # "high", "medium", "low"
    warnings: List[str] = field(default_factory=list)

    def __bool__(self) -> bool:
        return self.value is not None


def _run_cmd(cmd: List[str], timeout: int = 10) -> Tuple[str, int, str]:
    """Run a command and return (stdout, returncode, stderr)."""
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout
        )
        return result.stdout, result.returncode, result.stderr
    except FileNotFoundError:
        return "", -1, f"Command not found: {cmd[0]}"
    except (OSError, subprocess.TimeoutExpired) as e:
        return "", -1, str(e)


def _parse_kv(output: str, key_pattern: str) -> Optional[str]:
    """Parse key:value format output with flexible key matching.

    The key in npu-smi output may have units appended, e.g.:
        'NPU Temperature (C)            : 39'
        'NPU Real-time Power(W)         : 88.3'
        'HBM Capacity(MB)               : 65536'
        'HBM Usage Rate(%)              : 5'

    We match by checking if the output key starts with our pattern.
    """
    for line in output.strip().split('\n'):
        line = line.strip()
        if ':' not in line:
            continue
        key_part, val_part = line.split(':', 1)
        key_part = key_part.strip()
        if key_part.startswith(key_pattern):
            return val_part.strip()
    return None


def _parse_kv_fuzzy(
    output: str, key_patterns: List[str]
) -> Tuple[Optional[str], List[str]]:
    """Try multiple key patterns, return first match + warnings."""
    warnings: List[str] = []
    for i, key in enumerate(key_patterns):
        val = _parse_kv(output, key)
        if val is not None:
            if i > 0:
                warnings.append(
                    f"Primary key '{key_patterns[0]}' not found, "
                    f"used fallback '{key}'"
                )
            return val, warnings
    return None, [f"None of keys {key_patterns} found"]


def _validate_kv_format(output: str) -> Tuple[bool, List[str]]:
    """Check if output looks like key:value format."""
    warnings: List[str] = []
    lines = [l for l in output.strip().split('\n') if l.strip()]
    if not lines:
        return False, ["Empty output"]

    kv_lines = [l for l in lines if ':' in l]
    if len(kv_lines) < 2:
        warnings.append(
            f"Output has only {len(kv_lines)} key:value lines. "
            f"First 100 chars: {output[:100]}"
        )
        return False, warnings

    # Check for table markers (|, +, =) which indicate main table format
    table_markers = sum(1 for l in lines if l.strip().startswith(('|', '+', '=')))
    if table_markers > 2:
        warnings.append(
            "Output contains table markers (|,+,-), may be table format "
            "instead of key:value"
        )
        return False, warnings

    return True, warnings


# ---------------------------------------------------------------------------
# Low-level npu-smi queries
# ---------------------------------------------------------------------------


def query_npu_smi_mapping() -> ParseResult:
    """Get NPU IDs from `npu-smi info -m` (mapping table).

    Expected format:
        NPU ID   Chip ID   Chip Logic ID   Chip Name
        5        0         0               Ascend 910B3
        5        1         -               Mcu
    """
    warnings: List[str] = []
    stdout, rc, stderr = _run_cmd(["npu-smi", "info", "-m"])
    if rc != 0:
        return ParseResult(
            None, "low", [f"npu-smi info -m failed (rc={rc}): {stderr.strip()}"]
        )

    lines = [l.rstrip() for l in stdout.split('\n') if l.strip()]
    if not lines:
        return ParseResult(None, "low", ["npu-smi info -m returned empty output"])

    header = lines[0]
    if "NPU ID" not in header:
        warnings.append(
            f"Mapping table header missing 'NPU ID'. Header: {header[:80]}"
        )
    if "Chip Name" not in header:
        warnings.append(
            f"Mapping table header missing 'Chip Name'. Header: {header[:80]}"
        )

    npu_ids: set = set()
    for line in lines[1:]:
        parts = line.split()
        if len(parts) >= 4:
            try:
                npu_id = int(parts[0])
                npu_ids.add(npu_id)
            except ValueError:
                warnings.append(f"Cannot parse NPU ID from: {line[:60]}...")
        else:
            warnings.append(f"Mapping line too short ({len(parts)} fields): {line[:60]}...")

    if not npu_ids:
        return ParseResult(
            None, "low", warnings + ["No NPU IDs found in mapping table"]
        )

    confidence = "medium" if warnings else "high"
    return ParseResult(sorted(npu_ids), confidence, warnings)


def query_chip_name_from_mapping(npu_id: int) -> ParseResult:
    """Get chip name for a specific NPU from mapping table.

    Skips MCU chips (Chip Logic ID == "-").
    """
    warnings: List[str] = []
    stdout, rc, stderr = _run_cmd(["npu-smi", "info", "-m"])
    if rc != 0:
        return ParseResult(
            None, "low", [f"npu-smi info -m failed: {stderr.strip()}"]
        )

    lines = [l.rstrip() for l in stdout.split('\n') if l.strip()]
    for line in lines[1:]:
        parts = line.split()
        if len(parts) >= 4:
            try:
                if int(parts[0]) == npu_id:
                    if parts[2] == "-":
                        continue
                    chip_name = " ".join(parts[3:])
                    return ParseResult(chip_name, "high", warnings)
            except ValueError:
                continue

    return ParseResult(
        None, "low", warnings + [f"No non-MCU chip found for NPU {npu_id}"]
    )


def query_typed_subcommand(
    npu_id: int,
    subcmd: str,
    key_patterns: List[str],
) -> ParseResult:
    """Query a typed subcommand and extract value by key patterns.

    Args:
        npu_id: NPU card ID
        subcmd: subcommand type (health, temp, power, memory, usages, etc.)
        key_patterns: ordered list of key patterns to try (primary first)
    """
    warnings: List[str] = []
    stdout, rc, stderr = _run_cmd(
        ["npu-smi", "info", "-t", subcmd, "-i", str(npu_id)]
    )

    if rc != 0:
        err_msg = stderr.strip() or stdout.strip()
        if "does not support" in err_msg.lower():
            return ParseResult(
                None, "low",
                [f"Device NPU {npu_id} does not support -t {subcmd}"]
            )
        return ParseResult(
            None, "low",
            [f"npu-smi info -t {subcmd} -i {npu_id} failed: {err_msg}"]
        )

    if not stdout.strip():
        return ParseResult(
            None, "low",
            [f"npu-smi info -t {subcmd} returned empty output"]
        )

    is_kv, fmt_warnings = _validate_kv_format(stdout)
    warnings.extend(fmt_warnings)
    if not is_kv:
        warnings.append(
            f"Output does not appear to be key:value format. "
            f"Raw (first 200 chars): {stdout[:200]}"
        )

    if not key_patterns:
        return ParseResult(stdout.strip(), "medium" if warnings else "high", warnings)

    val, key_warnings = _parse_kv_fuzzy(stdout, key_patterns)
    warnings.extend(key_warnings)

    if val is None:
        return ParseResult(None, "low", warnings)

    confidence = "medium" if warnings else "high"
    return ParseResult(val, confidence, warnings)


# ---------------------------------------------------------------------------
# High-level collector
# ---------------------------------------------------------------------------


class NpuInfoCollector:
    """Collect NPU device information using structured subcommands."""

    def __init__(self):
        self.warnings: List[str] = []
        self._npu_ids: Optional[List[int]] = None

    def get_npu_ids(self) -> List[int]:
        """Return sorted list of NPU device IDs."""
        if self._npu_ids is not None:
            return self._npu_ids

        result = query_npu_smi_mapping()
        self.warnings.extend(result.warnings)

        if result.value:
            self._npu_ids = result.value
            return self._npu_ids

        # FALLBACK: try npu-smi info main table (LAST RESORT, unreliable)
        self.warnings.append(
            "FALLBACK: parsing npu-smi info main table (unreliable)"
        )
        stdout, rc, stderr = _run_cmd(["npu-smi", "info"])
        if rc == 0 and stdout:
            ids = set()
            for line in stdout.split('\n'):
                m = re.search(r'^\|\s*(\d+)\s+\S+.*\|', line)
                if m:
                    try:
                        ids.add(int(m.group(1)))
                    except ValueError:
                        pass
            if ids:
                self._npu_ids = sorted(ids)
                self.warnings.append(
                    "WARNING: NPU IDs from unreliable table format"
                )
                return self._npu_ids

        return []

    def get_chip_name(self, npu_id: int) -> Optional[str]:
        result = query_chip_name_from_mapping(npu_id)
        self.warnings.extend(result.warnings)
        return result.value

    def get_health(self, npu_id: int) -> Optional[str]:
        result = query_typed_subcommand(npu_id, "health", ["Health"])
        self.warnings.extend(result.warnings)
        return result.value

    def get_temperature(self, npu_id: int) -> Optional[str]:
        result = query_typed_subcommand(
            npu_id, "temp",
            ["NPU Temperature", "Temperature", "HBM Temperature"]
        )
        self.warnings.extend(result.warnings)
        return result.value

    def get_power(self, npu_id: int) -> Optional[str]:
        result = query_typed_subcommand(
            npu_id, "power",
            ["NPU Real-time Power", "Power"]
        )
        self.warnings.extend(result.warnings)
        return result.value

    def get_memory_info(self, npu_id: int) -> Dict[str, Optional[str]]:
        info: Dict[str, Optional[str]] = {}

        r1 = query_typed_subcommand(npu_id, "memory", ["HBM Capacity"])
        self.warnings.extend(r1.warnings)
        info["hbm_capacity_mb"] = r1.value

        r2 = query_typed_subcommand(npu_id, "usages", ["HBM Usage Rate"])
        self.warnings.extend(r2.warnings)
        info["hbm_usage_rate"] = r2.value

        return info

    def get_usage_info(self, npu_id: int) -> Dict[str, Optional[str]]:
        result = query_typed_subcommand(npu_id, "usages", [])
        self.warnings.extend(result.warnings)
        raw = result.value or ""

        return {
            "aicore": _parse_kv(raw, "Aicore Usage Rate"),
            "aivector": _parse_kv(raw, "Aivector Usage Rate"),
            "hbm_usage": _parse_kv(raw, "HBM Usage Rate"),
            "npu_util": _parse_kv(raw, "NPU Utilization"),
            "ctrlcpu": _parse_kv(raw, "Ctrlcpu Usage Rate"),
        }

    def get_all_info(self, npu_id: int) -> Dict[str, any]:
        return {
            "npu_id": npu_id,
            "chip_name": self.get_chip_name(npu_id),
            "health": self.get_health(npu_id),
            "temperature": self.get_temperature(npu_id),
            "power": self.get_power(npu_id),
            "memory": self.get_memory_info(npu_id),
            "usage": self.get_usage_info(npu_id),
        }

    def get_all_warnings(self) -> List[str]:
        return self.warnings.copy()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description="Robust NPU info parser")
    parser.add_argument("--list", action="store_true", help="List NPU IDs")
    parser.add_argument("--json", action="store_true", help="Full JSON output")
    parser.add_argument("--health", action="store_true", help="Health only")
    parser.add_argument("--chip-name", action="store_true", help="Chip names")
    parser.add_argument("--warnings", action="store_true", help="Show warnings")
    args = parser.parse_args()

    collector = NpuInfoCollector()
    npu_ids = collector.get_npu_ids()

    if not npu_ids:
        print("ERROR: No NPU devices detected", file=sys.stderr)
        for w in collector.get_all_warnings():
            print(f"WARN: {w}", file=sys.stderr)
        return 1

    if args.list:
        print(" ".join(str(i) for i in npu_ids))
        return 0

    if args.chip_name:
        for npu_id in npu_ids:
            name = collector.get_chip_name(npu_id)
            print(f"NPU {npu_id}: {name or 'unknown'}")
        return 0

    if args.health:
        for npu_id in npu_ids:
            health = collector.get_health(npu_id)
            print(f"NPU {npu_id}: {health or 'unknown'}")
        return 0

    if args.json:
        data = {
            "npu_count": len(npu_ids),
            "devices": [collector.get_all_info(i) for i in npu_ids],
            "warnings": collector.get_all_warnings(),
        }
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return 0

    if args.warnings:
        for w in collector.get_all_warnings():
            print(f"WARN: {w}")
        return 0

    # Default: summary
    print(f"Detected {len(npu_ids)} NPU device(s)")
    for npu_id in npu_ids:
        info = collector.get_all_info(npu_id)
        chip = info.get("chip_name") or "unknown"
        health = info.get("health") or "unknown"
        temp = info.get("temperature") or "?"
        power = info.get("power") or "?"
        print(f"  NPU {npu_id}: {chip} | Health={health} | Temp={temp}C | Power={power}W")

    warnings = collector.get_all_warnings()
    if warnings:
        print(f"\nWARNINGS ({len(warnings)}):")
        for w in warnings:
            print(f"  ! {w}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
