#!/usr/bin/env python3
"""Trigger test for ascendc-api-best-practices skill"""

import json
import subprocess
import re
import os

# Load eval set
eval_set_path = "E:/桌面/skill-test/skills/ops/ascendc-api-best-practices/evals/trigger-test/eval-set.json"
with open(eval_set_path, 'r', encoding='utf-8') as f:
    eval_set = json.load(f)

# Read skill description
skill_file = "E:/桌面/skill-test/skills/ops/ascendc-api-best-practices/SKILL.md"
with open(skill_file, 'r', encoding='utf-8') as f:
    content = f.read()

# Extract description from frontmatter
match = re.search(r'^---\n(.*?)^---', content, re.MULTILINE | re.DOTALL)
if match:
    frontmatter = match.group(1)
    desc_match = re.search(r'description:\s*(.+)', frontmatter)
    if desc_match:
        description = desc_match.group(1).strip()
        print('Skill description:', description[:100])

print(f'\nRunning trigger test for {len(eval_set)} queries...')
print('=' * 60)

results = []
for i, item in enumerate(eval_set):
    query = item['query']
    should_trigger = item['should_trigger']

    # Run claude -p with the query
    try:
        result = subprocess.run(
            ['claude.cmd', '-p', query, '--print-only'],
            capture_output=True,
            text=True,
            timeout=30,
            cwd="E:/桌面/skill-test"
        )

        output = result.stdout

        # Check if skill was triggered by looking for skill-related content
        # The skill should provide Ascend C API related responses
        keywords = ['ascend', 'npu', '算子', 'kernel', 'tiling', 'api', 'cann', 'ub', 'gm',
                   'vector', 'tensor', 'local', 'gm', 'datacopy', 'reduce', 'cast', 'tbuf', 'tque']
        triggered = any(kw.lower() in output.lower() for kw in keywords)

        # Check if should_trigger matches triggered
        passed = (triggered == should_trigger)

        status = 'PASS' if passed else 'FAIL'
        trigger_str = 'TRIGGERED' if triggered else 'NOT TRIGGERED'
        expected_str = 'should trigger' if should_trigger else 'should NOT trigger'

        print(f'{i+1:2d}. [{status}] {trigger_str:15s} | {expected_str}')
        print(f'     Query: {query[:50]}...')

        results.append({
            'query': query,
            'should_trigger': should_trigger,
            'triggered': triggered,
            'passed': passed
        })
    except Exception as e:
        print(f'{i+1:2d}. [ERROR] {str(e)}')
        results.append({
            'query': query,
            'should_trigger': should_trigger,
            'triggered': False,
            'passed': False
        })

# Summary
passed = sum(1 for r in results if r['passed'])
total = len(results)
print('=' * 60)
print(f'RESULT: {passed}/{total} passed ({100*passed//total}%)')

# Save results
output_file = "E:/桌面/skill-test/skills/ops/ascendc-api-best-practices/evals/trigger-test/results.json"
with open(output_file, 'w', encoding='utf-8') as f:
    json.dump({
        'summary': {'passed': passed, 'total': total},
        'results': results
    }, f, ensure_ascii=False, indent=2)
print(f'\nResults saved to: {output_file}')