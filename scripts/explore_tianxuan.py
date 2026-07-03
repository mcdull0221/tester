#!/usr/bin/env python
"""Web exploration test for TianXuan platform."""
import sys
sys.path.insert(0, '.')

from src.core.explorer.explorer_agent import ExplorerAgent, StopConditions
from src.adapters.web_adapter import WebAdapter

print('=== Web Exploration Test ===')
print('Target: https://app.example.com/#/workbench/home')
print('Strategy: broad')
print('Max steps: 5')
print()

# Create agent
agent = ExplorerAgent()
agent._stop = StopConditions(max_steps=5)

# Connect
adapter = WebAdapter()
print('[1] Connecting...')
agent.connect(adapter, 'https://app.example.com/#/workbench/home')
print('[1] Connected!')

# Get current page info
page_info = adapter.get_page_info()
print(f'Current page: {page_info.get("title", "")} - {page_info.get("url", "")}')

# Run exploration
print()
print('[2] Starting exploration...')
results = agent.explore('https://app.example.com/#/workbench/home', strategy='broad')

print()
print('=== Exploration Complete ===')
print(f'Steps taken: {results["steps_taken"]}')
print(f'Gaps found: {len(results["gaps_found"])}')
print(f'Cases generated: {len(results["cases_generated"])}')
