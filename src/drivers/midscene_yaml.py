"""Midscene YAML converter — TestCase → Midscene YAML 脚本.

将平台的 TestCase 数据结构转换为 Midscene YAML 格式，供 Node.js 执行引擎使用。
同时提供从 Node.js stdout JSON 解析 StepResult 的功能。
提供 run_midscene_subprocess() 统一调用 Node.js 执行引擎。
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from src.storage.case_model import TestCase, TestStep, StepResult, ExecutionResult
from loguru import logger


def _classify_action_type(step: TestStep) -> str:
    """Determine the action type from step fields."""
    if step.action_type:
        return step.action_type.lower()

    action = step.action.lower()
    if any(kw in action for kw in ['点击', 'click', '勾选', '取消勾选']):
        return 'click'
    if any(kw in action for kw in ['输入', '填写', 'input', 'fill', '键入']):
        return 'input'
    if any(kw in action for kw in ['选择', 'select', '下拉', '切换']):
        return 'select'
    if any(kw in action for kw in ['导航', '打开', '访问', 'navigate', 'goto']):
        return 'navigate'
    if any(kw in action for kw in ['等待', 'wait']):
        return 'wait'
    if any(kw in action for kw in ['滚动', 'scroll']):
        return 'scroll'
    if any(kw in action for kw in ['验证', '断言', 'assert', '确认', '检查', '校验']):
        return 'assert'
    if any(kw in action for kw in ['滑动', '拖拽', 'drag']):
        return 'drag'
    return 'act'


def _extract_element_hint(step: TestStep) -> str:
    """Extract the element description from step fields."""
    # Priority: selector_hint > action text
    hint = (step.selector_hint or '').strip()
    if hint:
        # Strip common suffixes for cleaner Midscene targeting
        cleaned = re.sub(
            r'(按钮|输入框|下拉框|链接|图标|文本框|选择框|搜索框)$',
            '', hint
        ).strip()
        if cleaned:
            return cleaned
        return hint

    # Fallback: extract from action text
    action = step.action
    # Try to find quoted text
    quoted = re.search(r'[""「」\']([^""「」\']+)', action)
    if quoted:
        return quoted.group(1)

    # Try to extract after common verbs
    for prefix in ['点击', '输入', '选择', '填写', '打开', '验证']:
        if prefix in action:
            idx = action.index(prefix) + len(prefix)
            remaining = action[idx:].strip()
            # Take up to the next verb/stopword
            match = re.match(r'(.+?)(的|框|中|并|后|按钮|$)', remaining)
            if match:
                return match.group(1).strip()
            break

    return action


def _escape_yaml_string(s: str) -> str:
    """Escape a string for safe use inside YAML double quotes."""
    s = s.replace('\\', '\\\\')
    s = s.replace('"', '\\"')
    return s


def case_to_midscene_yaml(
    case: TestCase,
    *,
    use_bridge: bool = False,
    bridge_mode: str = 'newTabWithUrl',
    extra_tasks: list[dict] | None = None,
) -> str:
    """Convert a TestCase to Midscene YAML format.

    Args:
        case: The test case to convert.
        use_bridge: Whether to use Bridge Mode.
        bridge_mode: 'newTabWithUrl' or 'currentTab'.
        extra_tasks: Additional tasks to prepend (e.g., login steps).

    Returns:
        YAML string in Midscene format.
    """
    lines: list[str] = []

    # Target section — extract URL from target_url or Step 1's data
    url = case.target_url or ''
    if not url and case.test_steps:
        first_step = case.test_steps[0]
        first_action_type = _classify_action_type(first_step)
        if first_step.data and first_step.data.startswith('/'):
            # Relative URL path — combine with base_url for hash routing
            from src.utils.config import get_target_url
            base = get_target_url().rstrip('/')
            path = first_step.data
            if not path.startswith('/#/'):
                path = f'/#{path}'
            url = f'{base}{path}'
        elif first_action_type == 'navigate' and first_step.data:
            url = first_step.data

    lines.append('target:')
    if url:
        lines.append(f'  url: {_escape_yaml_string(url)}')
    if use_bridge:
        lines.append(f'  bridgeMode: {bridge_mode}')
    lines.append('')

    # Extra tasks (e.g., login)
    if extra_tasks:
        lines.append('tasks:')
        for task in extra_tasks:
            lines.append(f'  - name: {task.get("name", "setup")}')
            lines.append('    flow:')
            for step in task.get('flow', []):
                lines.append(f'      {step}')
        lines.append('')

    # Main task
    lines.append('tasks:')
    lines.append(f'  - name: {case.test_item}')
    lines.append('    flow:')

    # Skip the first step if it's a navigate step (already handled by target url)
    skip_first = False
    if case.test_steps:
        first_step = case.test_steps[0]
        if _classify_action_type(first_step) == 'navigate' and url:
            skip_first = True

    for i, step in enumerate(case.test_steps):
        if i == 0 and skip_first:
            continue  # Navigation handled by target url
        action_type = _classify_action_type(step)
        hint = _extract_element_hint(step)

        if action_type == 'click':
            lines.append(f'      - aiTap: "{_escape_yaml_string(hint)}"')

        elif action_type == 'input':
            value = step.data or ''
            lines.append(f'      - aiInput: ["{_escape_yaml_string(value)}", "{_escape_yaml_string(hint)}"]')

        elif action_type == 'select':
            data = step.data or '第一个选项'
            lines.append(
                f'      - aiAct: "在{_escape_yaml_string(hint)}中选择{_escape_yaml_string(data)}"'
            )

        elif action_type == 'navigate':
            target = step.data or hint
            lines.append(f'      - aiAct: "导航到{_escape_yaml_string(target)}"')

        elif action_type == 'assert':
            expected = step.data or step.expected or hint
            lines.append(f'      - aiAssert: "{_escape_yaml_string(expected)}"')

        elif action_type == 'wait':
            ms = 3000
            if step.data and step.data.isdigit():
                ms = int(step.data) * 1000
            lines.append(f'      - sleep: {ms}')

        elif action_type == 'scroll':
            lines.append(f'      - aiScroll: {{"scrollType": "down"}}')

        elif action_type == 'drag':
            lines.append(f'      - aiAct: "{_escape_yaml_string(step.action)}"')

        else:
            # Fallback: use aiAct for complex actions
            lines.append(f'      - aiAct: "{_escape_yaml_string(step.action)}"')

    return '\n'.join(lines) + '\n'


def parse_runner_output(stdout_lines: list[str]) -> list[dict[str, Any]]:
    """Parse JSON output lines from the Node.js runner.

    Returns:
        List of parsed JSON objects.
    """
    results = []
    for line in stdout_lines:
        line = line.strip()
        if not line:
            continue
        try:
            data = json.loads(line)
            results.append(data)
        except json.JSONDecodeError:
            logger.debug(f"[YAML] Non-JSON line: {line[:100]}")
    return results


def build_step_results(parsed: list[dict]) -> list[StepResult]:
    """Convert parsed runner output to StepResult objects.

    Filters for 'step_result' type entries and maps them to StepResult.
    """
    step_results = []
    for entry in parsed:
        if entry.get('type') == 'step_result':
            step_results.append(StepResult(
                step=entry.get('step', 0),
                result='通过' if entry.get('result') == 'pass' else '失败',
                error=entry.get('error', ''),
                duration_ms=entry.get('duration', 0),
            ))
    return step_results


def get_execution_summary(parsed: list[dict]) -> dict:
    """Extract execution summary from parsed runner output.

    Returns:
        Dict with result, passed, failed, total, and any query results.
    """
    for entry in parsed:
        if entry.get('type') == 'complete':
            return {
                'result': '通过' if entry.get('result') == 'pass' else '失败',
                'passed': entry.get('passed', 0),
                'failed': entry.get('failed', 0),
                'total': entry.get('total', 0),
                'error': entry.get('error', ''),
            }
    return {'result': '错误', 'passed': 0, 'failed': 0, 'total': 0}


def build_midscene_stats(parsed: list[dict]) -> dict | None:
    """Build Midscene execution statistics from parsed runner output.

    Returns None if no step_result entries found (non-Midscene execution).
    Returns dict with total_steps, ai_calls, cache_hits, and step_details.
    """
    step_entries = [e for e in parsed if e.get('type') == 'step_result']
    if not step_entries:
        return None

    cache_hits = sum(1 for e in step_entries if e.get('cached', False))
    ai_calls = len(step_entries) - cache_hits

    return {
        'total_steps': len(step_entries),
        'ai_calls': ai_calls,
        'cache_hits': cache_hits,
        'step_details': [
            {
                'step_no': e.get('step', 0),
                'driver': 'midscene',
                'cached': e.get('cached', False),
                'duration_ms': e.get('duration', 0),
            }
            for e in step_entries
        ],
    }


# ── Unified Node.js subprocess execution ──────────────────────────────────────

# Resolve project root once at module level
_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent.parent)

# Module-level state for stop/cancel support
_current_proc: subprocess.Popen | None = None
_stop_event = None  # threading.Event, set from UI


def stop_current_execution() -> bool:
    """Kill the currently running Node.js subprocess.

    Returns True if a process was killed, False if nothing was running.
    """
    import threading as _threading
    global _current_proc, _stop_event

    if _stop_event is not None:
        _stop_event.set()

    if _current_proc is not None and _current_proc.poll() is None:
        try:
            _current_proc.kill()
            logger.info("[midscene] 进程已终止 (PID=%s)", _current_proc.pid)
            return True
        except Exception as e:
            logger.warning("[midscene] 终止进程失败: %s", e)
    return False


def run_midscene_subprocess(
    case: TestCase,
    *,
    mode: str = "playwright",
    headed: bool = False,
    cdp_endpoint: str | None = None,
    session_id: str = "",
) -> ExecutionResult:
    """Execute a test case via the Node.js Midscene runner subprocess.

    This is the single entry point for both single-case and batch execution.
    It handles YAML conversion, subprocess invocation, output parsing, and
    result construction.

    Uses Popen for real-time stderr streaming and cancellation support.

    Args:
        case: The test case to execute.
        mode: Node.js runner mode — 'playwright', 'playwright-headed', 'cdp', or 'bridge'.
        headed: Whether to launch a visible browser (only for playwright mode).
        cdp_endpoint: CDP WebSocket/HTTP URL (only for cdp mode).
        session_id: Session identifier for tracking.

    Returns:
        ExecutionResult with step_results, midscene_stats, and runner_used='midscene'.
    """
    import threading as _threading
    global _current_proc, _stop_event

    # Determine effective mode
    if cdp_endpoint and mode == "playwright":
        effective_mode = "cdp"
    elif headed and mode == "playwright":
        effective_mode = "playwright-headed"
    else:
        effective_mode = mode

    is_bridge = effective_mode == "bridge"

    # Convert case to YAML
    yaml_content = case_to_midscene_yaml(
        case, use_bridge=is_bridge, bridge_mode="newTabWithUrl",
    )

    # Write YAML to temp file
    yaml_file = os.path.join(tempfile.gettempdir(), f"midscene_{case.case_id}.yaml")

    # Cancellation event
    stop_evt = _threading.Event()
    _stop_event = stop_evt

    try:
        with open(yaml_file, 'w', encoding='utf-8') as f:
            f.write(yaml_content)

        # Path to .env.midscene and Node.js script
        env_file = os.path.join(_PROJECT_ROOT, '.env.midscene')
        runner_script = os.path.join(_PROJECT_ROOT, 'scripts', 'midscene_runner.ts')
        tsx_cli = os.path.join(_PROJECT_ROOT, 'node_modules', 'tsx', 'dist', 'cli.mjs')

        # Build command — use node directly (avoid npx .cmd issues on Windows)
        cmd = [
            'node', tsx_cli, runner_script,
            '--yaml', yaml_file,
            '--mode', effective_mode,
            '--env', env_file,
            '--cache-id', f'tianxuan-{case.case_id}',
        ]

        # Pass CDP URL for CDP mode
        if effective_mode == 'cdp' and cdp_endpoint:
            cmd.extend(['--cdp', cdp_endpoint])

        # Execute Node.js runner with Popen for real-time streaming
        logger.info("[midscene] 启动执行: case=%s mode=%s", case.case_id, effective_mode)
        logger.debug("[midscene] CMD: %s", ' '.join(cmd[:6]))

        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=_PROJECT_ROOT,
            encoding='utf-8',
            errors='replace',
        )
        _current_proc = proc

        # Read stderr in real-time (step-by-step logs from Node.js runner)
        stderr_lines = []
        def _read_stderr():
            for line in iter(proc.stderr.readline, ''):
                if not line:
                    break
                line = line.rstrip()
                stderr_lines.append(line)
                logger.info("[midscene:node] %s", line)

        stderr_thread = _threading.Thread(target=_read_stderr, daemon=True)
        stderr_thread.start()

        # Read stdout (JSON results) after process finishes
        # Use communicate with timeout for overall control
        try:
            # Wait for process with timeout, checking stop event periodically
            timeout_s = 300
            start_time = __import__('time').time()
            while proc.poll() is None:
                if stop_evt.is_set():
                    proc.kill()
                    stderr_thread.join(timeout=5)
                    return ExecutionResult(
                        case_id=case.case_id,
                        result='错误',
                        fail_reason='用户手动终止执行',
                        actual_result='执行已被用户停止',
                        runner_used='midscene',
                    )
                elapsed = __import__('time').time() - start_time
                if elapsed > timeout_s:
                    proc.kill()
                    stderr_thread.join(timeout=5)
                    return ExecutionResult(
                        case_id=case.case_id,
                        result='错误',
                        fail_reason=f'执行超时 ({timeout_s}s)',
                        actual_result='Node.js 执行器超时',
                        runner_used='midscene',
                    )
                __import__('time').sleep(0.5)

            # Process finished — collect output
            stdout_data, _ = proc.communicate(timeout=10)
            stderr_thread.join(timeout=5)

        except Exception as e:
            try:
                proc.kill()
            except Exception:
                pass
            stderr_thread.join(timeout=5)
            return ExecutionResult(
                case_id=case.case_id,
                result='错误',
                fail_reason=str(e),
                actual_result=f'执行异常: {str(e)[:200]}',
                runner_used='midscene',
            )

        # Parse results
        parsed = parse_runner_output(stdout_data.strip().split('\n'))
        step_results = build_step_results(parsed)
        summary = get_execution_summary(parsed)
        midscene_stats = build_midscene_stats(parsed)

        logger.info("[midscene] 执行完成: %s steps, result=%s", len(step_results), summary['result'])

        if not step_results:
            step_results = [StepResult(
                step=1, result='失败',
                error=f'Node.js 执行器无输出。RC={proc.returncode} '
                      f'stderr: {"".join(stderr_lines[-10:])[:300]}',
            )]

        return ExecutionResult(
            case_id=case.case_id,
            result=summary['result'],
            step_results=step_results,
            fail_reason=summary.get('error', ''),
            duration_ms=0,
            actual_result=f"Midscene {effective_mode}: {summary['result']}",
            runner_used='midscene',
            midscene_stats=midscene_stats,
        )

    except Exception as e:
        return ExecutionResult(
            case_id=case.case_id,
            result='错误',
            fail_reason=str(e),
            actual_result=f'执行异常: {str(e)[:200]}',
            runner_used='midscene',
        )
    finally:
        _current_proc = None
        _stop_event = None
        # Cleanup temp YAML
        try:
            os.unlink(yaml_file)
        except Exception:
            pass
