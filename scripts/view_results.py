#!/usr/bin/env python
"""View exploration results."""
import json

data = json.loads(open('data/exploration_test_result.json', encoding='utf-8').read())
scenarios = data.get('scenarios', [])

print(f"Scenarios: {len(scenarios)}\n")

for i, sc in enumerate(scenarios, 1):
    name = sc.get('name', '')
    priority = sc.get('priority', '')
    steps = sc.get('steps', [])
    print(f"{i}. [{priority}] {name}")
    print(f"   Steps: {len(steps)}")
    for s in steps[:5]:
        action = s.get('action', '')
        atype = s.get('action_type', '')
        expected = s.get('expected', '')
        print(f"     {s.get('step', '?')}. [{atype}] {action[:50]}")
        if expected:
            print(f"        Expected: {expected[:40]}")
    if len(steps) > 5:
        print(f"     ... ({len(steps)-5} more steps)")
    print()
