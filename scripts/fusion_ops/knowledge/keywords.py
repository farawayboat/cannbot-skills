#!/usr/bin/env python3
"""Keyword extraction and synonym expansion for knowledge matching.

Provides a unified entry point ``extract_query_keywords()`` that accepts
free text, a spec.json path, or a design.md path (or any combination),
and returns an expanded set of keywords suitable for knowledge search.
"""

import json
import re
from pathlib import Path

# ---------------------------------------------------------------------------
# Stop words — common terms that carry no matching signal
# ---------------------------------------------------------------------------

STOP_WORDS = frozenset({
    "tensor", "float", "int", "input", "output", "buffer", "data",
    "size", "shape", "kernel", "op", "operator", "compute", "process",
    "tiling", "const", "true", "false", "none", "type", "default",
    "value", "name", "mode", "num", "count", "index", "result",
})

# ---------------------------------------------------------------------------
# Synonym groups: canonical term → list of synonyms (including aliases,
# Chinese translations, and related API names).
# ---------------------------------------------------------------------------

SYNONYMS = {
    "rsqrt": ["倒数平方根", "Newton-Raphson", "reciprocal_sqrt", "Rsqrt"],
    "fp8": ["e4m3", "e5m2", "float8", "mxfp8", "fp8e4m3_t", "fp8_e4m3fn_t"],
    "reduce": ["归约", "ReduceSum", "WholeReduceSum", "累加", "ReduceMax"],
    "broadcast": ["广播", "BroadcastTo"],
    "cast": ["类型转换", "Cast", "CAST_B16_TO_B32", "CAST_B32_TO_B16", "dtype转换"],
    "tiling": ["切分", "分片", "TilingData", "tileLength", "TilingKey"],
    "contiguous": ["连续", "IgnoreContiguous", "non_contiguous"],
    "double_buffer": ["双缓冲", "TQue", "EnQue", "DeQue"],
    "norm": ["归一化", "RmsNorm", "LayerNorm", "BatchNorm"],
    "quant": ["量化", "Quantize", "MxQuant", "DynamicQuant"],
    "softmax": ["SoftMax", "LogSoftmax", "safe_softmax"],
    "mask": ["掩码", "MaskReg", "UpdateMask", "MASK_PLACEHOLDER"],
    "sync": ["同步", "SetFlag", "WaitFlag", "PipeBarrier", "HardEvent"],
    "workspace": ["工作空间", "Workspace", "GetWorkspace"],
}

# Build reverse index: every synonym (lowercased) → set of all terms in the group
_REVERSE_SYNONYMS: dict[str, set[str]] = {}
for _canonical, _aliases in SYNONYMS.items():
    _all_terms = {_canonical} | set(_aliases)
    for _term in _all_terms:
        _REVERSE_SYNONYMS.setdefault(_term.lower(), set()).update(_all_terms)


# ---------------------------------------------------------------------------
# Core helpers
# ---------------------------------------------------------------------------

def expand_synonyms(keywords: set[str]) -> set[str]:
    """Expand a keyword set with synonyms from the SYNONYMS table.

    For each keyword, look up all synonym groups it belongs to (via reverse
    index) and add every term in those groups to the result.
    """
    expanded = set(keywords)
    for kw in keywords:
        matches = _REVERSE_SYNONYMS.get(kw.lower(), set())
        expanded.update(matches)
    return expanded


def _normalize_case(s: str) -> str:
    """Convert CamelCase to snake_case for fuzzy comparison.

    Example: 'IgnoreContiguous' → 'ignore_contiguous'
    """
    # Insert underscore before uppercase letters that follow lowercase letters
    result = re.sub(r'([a-z0-9])([A-Z])', r'\1_\2', s)
    return result.lower()


# ---------------------------------------------------------------------------
# Extraction from spec.json
# ---------------------------------------------------------------------------

def _extract_from_spec(spec_path: Path) -> set[str]:
    """Extract keywords from spec.json.

    Uses the correct spec fields: op_name, category, dtypes, attrs (name),
    reference_operators, complexity_type.  Does NOT use 'features' or
    'op_type' — those fields do not exist in the spec schema.
    """
    keywords: set[str] = set()
    try:
        spec = json.loads(spec_path.read_text())
    except (json.JSONDecodeError, FileNotFoundError):
        return keywords

    # op_name — may help match op-specific pitfalls
    op_name = spec.get("op_name", "")
    if op_name and op_name.lower() not in STOP_WORDS:
        keywords.add(op_name)

    # category (e.g. "normalization", "elementwise")
    category = spec.get("category", "")
    if category and category.lower() not in STOP_WORDS:
        keywords.add(category)

    # dtypes list
    for dt in spec.get("dtypes", []):
        if isinstance(dt, str) and dt.lower() not in STOP_WORDS:
            keywords.add(dt)

    # attrs — extract the name field of each attribute
    for attr in spec.get("attrs", []):
        name = attr.get("name", "")
        if name and name.lower() not in STOP_WORDS:
            keywords.add(name)

    # reference_operators
    for ref_op in spec.get("reference_operators", []):
        if isinstance(ref_op, str) and ref_op.lower() not in STOP_WORDS:
            keywords.add(ref_op)

    # complexity_type (e.g. "complex_pattern", "simple_elewise")
    complexity_type = spec.get("complexity_type", "")
    if complexity_type and complexity_type.lower() not in STOP_WORDS:
        keywords.add(complexity_type)

    return keywords


# ---------------------------------------------------------------------------
# Extraction from free text (design.md or arbitrary query text)
# ---------------------------------------------------------------------------

def _extract_from_text(text: str) -> set[str]:
    """Extract keywords from free text.

    Captures:
    - Vec::XXX, Pipe::XXX, Scalar::XXX API names
    - CamelCase identifiers (likely feature/pattern names)
    - dtype mentions
    - Explicit pattern keywords
    """
    keywords: set[str] = set()

    # Vec::XXX, Pipe::XXX, Scalar::XXX API names
    for m in re.finditer(r'(?:Vec|Pipe|Scalar)::(\w+)', text):
        keywords.add(m.group(0))  # full form e.g. "Vec::Add"
        keywords.add(m.group(1))  # bare name e.g. "Add"

    # Capitalized identifiers that look like features/patterns (CamelCase)
    for m in re.finditer(r'\b([A-Z][a-z]+(?:[A-Z][a-z]+)+)\b', text):
        word = m.group(1)
        if word.lower() not in STOP_WORDS and len(word) > 4:
            keywords.add(word)

    # dtype mentions (case-insensitive)
    for m in re.finditer(
            r'\b(bf16|fp16|fp32|fp8|int8|mxfp8|float8|e4m3|e5m2|bfloat16)\b',
            text, re.IGNORECASE):
        keywords.add(m.group(1).lower())

    # Plain word tokens (for free-text queries like "sqrt pitfalls elementwise")
    # Use a minimal stop list here — domain-specific terms like "tiling", "buffer"
    # are valid search queries even though they're noise in spec extraction.
    _QUERY_STOP = {"the", "and", "for", "with", "this", "that", "from", "are", "was", "how"}
    for word in re.findall(r'\b([a-zA-Z_]\w{2,})\b', text):
        if word.lower() not in _QUERY_STOP:
            keywords.add(word)

    # Chinese tokens (split on non-CJK boundaries, keep CJK runs ≥2 chars)
    for seg in re.findall(r'[\u4e00-\u9fff]{2,}', text):
        keywords.add(seg)

    # Explicit pattern keywords: (search_pattern, canonical_keyword_to_add)
    # search_pattern uses regex; canonical is stored in the result set.
    _PATTERN_KEYWORDS = [
        ("non.contiguous",  "non_contiguous"),
        ("IgnoreContiguous", "IgnoreContiguous"),
        ("in.place",        "in_place"),
        ("CeilDiv",         "CeilDiv"),
        ("RoundUp",         "RoundUp"),
        ("fold.two",        "fold_two"),
        ("broadcast",       "broadcast"),
        ("reduc",           "reduce"),   # matches reduce / reduction / reducing
        ("scatter",         "scatter"),
        ("gather",          "gather"),
        ("DataCopy",        "DataCopy"),
    ]
    for search_pat, canonical in _PATTERN_KEYWORDS:
        if re.search(search_pat, text, re.IGNORECASE):
            keywords.add(canonical)

    return keywords


# ---------------------------------------------------------------------------
# Unified entry point
# ---------------------------------------------------------------------------

def extract_query_keywords(
    text: str | None = None,
    spec_path: str | Path | None = None,
    design_path: str | Path | None = None,
) -> set[str]:
    """Extract and expand keywords from any combination of inputs.

    Args:
        text: Free-form query text or design.md content.
        spec_path: Path to spec.json.
        design_path: Path to design.md (treated as free text).

    Returns:
        Expanded set of keywords (raw + synonyms), with stop words removed.
    """
    raw: set[str] = set()

    if spec_path is not None:
        raw |= _extract_from_spec(Path(spec_path))

    if design_path is not None:
        try:
            design_text = Path(design_path).read_text()
        except FileNotFoundError:
            design_text = ""
        raw |= _extract_from_text(design_text)

    if text is not None:
        raw |= _extract_from_text(text)

    # Filter stop words from raw keywords before synonym expansion
    raw = {kw for kw in raw if kw.lower() not in STOP_WORDS}

    # Expand with synonyms
    return expand_synonyms(raw)
