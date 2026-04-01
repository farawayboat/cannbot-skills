---
name: log-analyze
description: Analyze operator development artifacts to extract problems, knowledge issues, failure experiences, and process efficiency insights. Use after operator development sessions or when investigating issues.
---

# Log Analyzer

Analyze operator development artifacts and produce structured insights.

## Usage

`/log-analyze [op_name]`

- With op_name: analyze that specific operator
- Without: analyze the most recently modified operator in output/

## Workflow

1. **Run the analysis script**:

```bash
python -m scripts.log_analyzer analyze <op_name>
```

If no op_name provided, run without arguments to auto-select the most recent operator.

2. **Read the generated report**:

Read `output/log_analysis/<op_name>/latest.json`.

3. **Enhance with LLM analysis**:

For each section of the report, provide deeper analysis:

- **problems_and_solutions**: Group related problems, identify root cause patterns across the operator's development lifecycle
- **knowledge_issues**: For `doc_missing_or_outdated` items, Read the target document and verify the gap is real. For `agent_misread_doc` items, suggest specific agent prompt improvements to prevent recurrence
- **failure_summaries**: Generate structured lessons learned with applicability conditions (which operator types, which platforms, which API patterns)
- **actionable_items**: Prioritize by impact, add concrete implementation suggestions

4. **Write enhanced report**:

Update `output/log_analysis/<op_name>/latest.json`:
- Set `"llm_enhanced": true`
- Enrich each section with your analysis
- Add verified=true to actionable_items you confirmed

5. **Present summary** to user with:
- Top 3 most impactful findings
- Recommended actions ordered by priority
- Any knowledge base corrections needed
