"""Build heuristic relations between notes in knowledge_index.json.

Algorithm:
  1. Compute overlap between note pairs based on shared tags / APIs / patterns.
     - APIs carry 2× weight (stronger semantic signal).
  2. Cross-type pairs (e.g. pitfall ↔ knowledge_card) need overlap >= min_overlap.
     Same-type pairs need overlap >= same_type_threshold (default: 5).
  3. Also create relations when a note's related_apis mentions an API name whose
     note_id follows the pattern "api_{ApiName}" in the index.
  4. Deduplicate: B→A is skipped if A→B already exists.
  5. Hard caps: max 500 total relations, max 10 relations per note.

Usage:
    python scripts/fusion_ops/knowledge/build_relations.py \\
        --index-path docs/knowledge/knowledge_index.json \\
        [--dry-run] \\
        [--min-overlap 3]
"""

import argparse
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

# Allow running from project root with `python scripts/...`
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from scripts.fusion_ops.knowledge.models import KnowledgeIndex, Relation

# ---------------------------------------------------------------------------
# Platform compatibility helpers
# ---------------------------------------------------------------------------

# Normalise raw platform strings to a canonical family so that e.g.
# "910b" and "910b-membase" are treated as the same platform for matching.
_PLATFORM_FAMILY: dict[str, str] = {
    "910b": "910b",
    "910b-membase": "910b",
    "950": "950",
    "950-regbase": "950",
    "common": "common",
}

MAX_RELATIONS = 500
MAX_PER_NOTE = 10
SAME_TYPE_THRESHOLD = 5  # higher bar to avoid trivial same-type clusters


def canonical_platform(raw: str) -> str:
    return _PLATFORM_FAMILY.get(raw, raw)


def platforms_compatible(p1: str, p2: str) -> bool:
    """Return True if two notes may be related.

    'common' is compatible with any platform.
    Otherwise both notes must be in the same canonical family.
    """
    c1 = canonical_platform(p1)
    c2 = canonical_platform(p2)
    if c1 == "common" or c2 == "common":
        return True
    return c1 == c2


# ---------------------------------------------------------------------------
# Overlap computation
# ---------------------------------------------------------------------------

GENERIC_TAGS = frozenset(
    {"hardware", "verified", "pitfall", "api", "knowledge_card",
     "operator_card", "convention", "api_behavior"}
)


def meaningful_tags(tags: list[str]) -> set[str]:
    return {t for t in tags if t not in GENERIC_TAGS}


def compute_overlap(a_entry, b_entry) -> tuple[int, list[str]]:
    """Return (overlap_score, shared_terms) for two NoteEntry objects."""
    shared: list[str] = []

    # Tags (1 point each)
    tags_a = meaningful_tags(a_entry.tags)
    tags_b = meaningful_tags(b_entry.tags)
    shared_tags = tags_a & tags_b
    shared.extend(sorted(shared_tags))

    # APIs (2 points each) — normalise to strip "AscendC::" prefix
    def norm_api(name: str) -> str:
        return name.removeprefix("AscendC::")

    apis_a = {norm_api(x) for x in a_entry.related_apis}
    apis_b = {norm_api(x) for x in b_entry.related_apis}
    shared_apis = apis_a & apis_b
    shared.extend(sorted(shared_apis))

    # Patterns (1 point each)
    pats_a = set(a_entry.patterns)
    pats_b = set(b_entry.patterns)
    shared_pats = pats_a & pats_b
    shared.extend(sorted(shared_pats))

    score = len(shared_tags) + len(shared_apis) * 2 + len(shared_pats)
    return score, shared


# ---------------------------------------------------------------------------
# Relation building
# ---------------------------------------------------------------------------

def build_relations(
    index: KnowledgeIndex,
    min_overlap: int = 3,
) -> list[Relation]:
    """Generate heuristic relations from the index notes."""

    notes = index.notes
    note_ids = list(notes.keys())
    relations: list[Relation] = []

    # Track counts per note to enforce MAX_PER_NOTE
    counts: dict[str, int] = defaultdict(int)

    # Track existing directed pairs to avoid A→B + B→A duplicates
    existing_pairs: set[tuple[str, str]] = set()

    # --- Pass 1: overlap-based relations between non-api note pairs ---
    # We focus on pitfall, knowledge_card, hardware, operator_card, convention
    # because api notes mostly have only ['api', 'verified'] tags with no
    # meaningful overlap signal.
    rich_ids = [
        nid for nid in note_ids
        if notes[nid].type not in {"api"}
        and (meaningful_tags(notes[nid].tags)
             or notes[nid].related_apis
             or notes[nid].patterns)
    ]

    for i, id_a in enumerate(rich_ids):
        for id_b in rich_ids[i + 1:]:
            if len(relations) >= MAX_RELATIONS:
                break
            if counts[id_a] >= MAX_PER_NOTE or counts[id_b] >= MAX_PER_NOTE:
                continue

            entry_a = notes[id_a]
            entry_b = notes[id_b]

            if not platforms_compatible(entry_a.platform, entry_b.platform):
                continue

            score, shared = compute_overlap(entry_a, entry_b)

            # Choose threshold based on whether types match
            threshold = SAME_TYPE_THRESHOLD if entry_a.type == entry_b.type else min_overlap
            if score < threshold:
                continue

            # Deduplicate (prefer the lower-lexicographic-order direction)
            pair = (min(id_a, id_b), max(id_a, id_b))
            if pair in existing_pairs:
                continue
            existing_pairs.add(pair)

            reason_terms = shared[:5]  # keep reason concise
            reason = f"shared: {', '.join(reason_terms)}" if reason_terms else f"overlap={score}"

            relations.append(Relation(
                from_id=id_a,
                to_id=id_b,
                type="relevant_to",
                reason=reason,
            ))
            counts[id_a] += 1
            counts[id_b] += 1

        if len(relations) >= MAX_RELATIONS:
            break

    # --- Pass 2: API cross-reference relations ---
    # If note X references API "Foo" in its related_apis and note "api_Foo"
    # exists in the index, create an encountered_in relation X → api_Foo.
    api_id_set = {nid for nid in note_ids if notes[nid].type == "api"}

    def norm_api(name: str) -> str:
        return name.removeprefix("AscendC::")

    for nid in rich_ids:
        if len(relations) >= MAX_RELATIONS:
            break
        if counts[nid] >= MAX_PER_NOTE:
            continue

        entry = notes[nid]
        for raw_api in entry.related_apis:
            api_key = f"api_{norm_api(raw_api)}"
            if api_key not in api_id_set:
                continue

            # Platform compatibility: api note must be compatible
            api_entry = notes[api_key]
            if not platforms_compatible(entry.platform, api_entry.platform):
                continue

            pair = (min(nid, api_key), max(nid, api_key))
            if pair in existing_pairs:
                continue
            if counts[nid] >= MAX_PER_NOTE or counts[api_key] >= MAX_PER_NOTE:
                continue
            if len(relations) >= MAX_RELATIONS:
                break

            existing_pairs.add(pair)
            relations.append(Relation(
                from_id=nid,
                to_id=api_key,
                type="encountered_in",
                reason=f"related_apis references {norm_api(raw_api)}",
            ))
            counts[nid] += 1
            counts[api_key] += 1

    return relations


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build heuristic relations between notes in knowledge_index.json."
    )
    parser.add_argument(
        "--index-path",
        default="docs/knowledge/knowledge_index.json",
        help="Path to knowledge_index.json (read and written in-place).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print statistics only; do not modify the index file.",
    )
    parser.add_argument(
        "--min-overlap",
        type=int,
        default=3,
        help="Minimum overlap score for cross-type pairs (default: 3).",
    )
    args = parser.parse_args()

    index_path = Path(args.index_path)
    if not index_path.exists():
        print(f"ERROR: index not found: {index_path}", file=sys.stderr)
        sys.exit(1)

    print(f"Loading index: {index_path}")
    index = KnowledgeIndex.load(index_path)
    print(f"  {len(index.notes)} notes, {len(index.relations)} existing relations")

    new_relations = build_relations(index, min_overlap=args.min_overlap)

    # --- Stats breakdown ---
    rel_type_counts: dict[str, int] = defaultdict(int)
    for r in new_relations:
        rel_type_counts[r.type] += 1

    note_pair_count = len({
        (min(r.from_id, r.to_id), max(r.from_id, r.to_id))
        for r in new_relations
    })

    print(f"\nGenerated {len(new_relations)} relations between {note_pair_count} note pairs")
    for rtype, cnt in sorted(rel_type_counts.items()):
        print(f"  {rtype}: {cnt}")

    if args.dry_run:
        print("\n[dry-run] Index not modified.")
        # Print a sample for sanity check
        print("\nSample relations (first 10):")
        for r in new_relations[:10]:
            print(f"  {r.from_id} --{r.type}--> {r.to_id}  ({r.reason})")
        return

    # Replace existing relations with newly generated ones
    # (idempotent: running twice produces the same result)
    index.relations = new_relations
    index.updated_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    index.save(index_path)
    print(f"\nSaved updated index to: {index_path}")


if __name__ == "__main__":
    main()
