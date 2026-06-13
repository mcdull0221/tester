#!/usr/bin/env python
"""Re-execute fixed TC-20260613-0004."""
import sys
import os
import json
import time
sys.path.insert(0, '.')
from dotenv import load_dotenv
load_dotenv(override=True)

if sys.platform == 'win32':
    import asyncio
    if 'Proactor' not in type(asyncio.get_event_loop_policy()).__name__:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from src.storage.case_store import CaseStore
from src.agents.executor_handler import ExecutorHandler
from src.drivers.pokb import PageObjectKB
from src.storage.execution_store import ExecutionStore
from unittest.mock import MagicMock
from playwright.sync_api import sync_playwright

# Load case
store = CaseStore(db_path='data/platform.db')
case = store.get('TC-20260613-0004')
if not case:
    print('Case not found')
    exit(1)

print(f'Executing: {case.test_item[:50]}')

# Setup
pokb = PageObjectKB(db_path='data/pokb.db')
exec_store = ExecutionStore(db_path='data/platform.db')
executor = ExecutorHandler(agent=MagicMock(), case_store=store, pokb=pokb, execution_store=exec_store)

# Launch browser
pw = sync_playwright().start()
browser = pw.chromium.launch(headless=False)
auth_path = 'data/auth_state.json'
ctx_kw = {'viewport': {'width': 1920, 'height': 1080}}
if os.path.exists(auth_path):
    try:
        ctx_kw['storage_state'] = json.loads(open(auth_path, 'r', encoding='utf-8').read())
    except:
        pass
context = browser.new_context(**ctx_kw)
page = context.new_page()

# Navigate
url = 'https://app.example.com/#/device/list/iot'
print(f'Opening: {url}')
page.goto(url, wait_until='load', timeout=30000)
page.wait_for_timeout(3000)

# Check login
if '/auth/login' in page.url or '/auth/qrcode-login' in page.url:
    login_url = 'https://app.example.com/#/auth/login'
    page.goto(login_url, wait_until='load', timeout=15000)
    page.wait_for_timeout(2000)
    print('Please login in browser (120s)...')
    t0 = time.time()
    while time.time() - t0 < 120:
        if '/auth/login' not in page.url and '/auth/qrcode-login' not in page.url:
            print('Login OK!')
            try:
                storage_state = context.storage_state()
                with open(auth_path, 'w', encoding='utf-8') as f:
                    json.dump(storage_state, f, ensure_ascii=False, indent=2)
            except:
                pass
            break
        time.sleep(2)
    page.goto(url, wait_until='load', timeout=30000)
    page.wait_for_timeout(3000)

# Execute
exec_result = executor.execute(case, runner_mode='hybrid', page=page)
result = exec_result['result']

passed = sum(1 for s in result.step_results if s.result == '通过')
total = len(result.step_results)
print(f'\nResult: {result.result}')
print(f'Steps: {passed}/{total}')

# Cleanup
browser.close()
pw.stop()
store.close()
pokb.close()
exec_store.close()
