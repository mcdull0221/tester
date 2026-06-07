"""Step formatter — convert between TestStep objects and human-readable text.

Format::

    步骤1: {action} | 数据: {data} | 期望: {expected}
    步骤2: {action} | 数据: {data}

Empty data/expected fields are omitted to keep output clean.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.storage.case_model import TestStep


def steps_to_text(steps: list[TestStep]) -> str:
    """Convert a list of TestStep objects to human-readable multiline text.

    Each step is rendered as::

        步骤N: {action} | 数据: {data} | 期望: {expected}

    Fields with empty values are omitted.
    """
    lines: list[str] = []
    for s in steps:
        parts = [f"步骤{s.step}: {s.action}"]
        if s.data:
            parts.append(f"数据: {s.data}")
        if s.expected:
            parts.append(f"期望: {s.expected}")
        lines.append(" | ".join(parts))
    return "\n".join(lines)


def text_to_steps(text: str) -> list[TestStep]:
    """Parse human-readable step text back into TestStep objects.

    Supports multiple formats (in priority order):

    1. **JSON array** — ``[{"step": 1, "action": "...", ...}]``
    2. **New format** — ``步骤N: action | 数据: data | 期望: expected``
    3. **Legacy format** — ``N. action | data | expected``
    4. **Bare pipe format** — ``action | data | expected``

    Returns an empty list if the input is empty or unparseable.
    """
    from src.storage.case_model import TestStep

    text = text.strip() if text else ""

    if not text:
        return []

    # 1. Try JSON
    if text.startswith("["):
        try:
            steps_data = json.loads(text)
            return [
                TestStep(
                    step=s.get("step", i + 1),
                    action=s.get("action", ""),
                    data=s.get("data", ""),
                    expected=s.get("expected", ""),
                    selector_hint=s.get("selector_hint", ""),
                )
                for i, s in enumerate(steps_data)
            ]
        except (json.JSONDecodeError, TypeError):
            pass

    steps: list[TestStep] = []
    step_idx = 0

    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue

        action = ""
        data = ""
        expected = ""

        # 2. New format: "步骤N: action | 数据: data | 期望: expected"
        new_match = re.match(
            r"步骤\s*(\d+)\s*[:：]\s*(.*)", line
        )
        if new_match:
            step_idx += 1
            rest = new_match.group(2)
            # Split by " | " but respect field prefixes
            segments = rest.split(" | ")
            action = segments[0].strip() if segments else ""
            for seg in segments[1:]:
                if seg.startswith("数据:") or seg.startswith("数据："):
                    data = seg.split(":", 1)[-1].split("：", 1)[-1].strip()
                elif seg.startswith("期望:") or seg.startswith("期望："):
                    expected = seg.split(":", 1)[-1].split("：", 1)[-1].strip()
            if action:
                steps.append(
                    TestStep(step=step_idx, action=action, data=data, expected=expected)
                )
            continue

        # 3. Legacy format: "N. action | data | expected"
        legacy_match = re.match(r"(\d+)\s*[\.、)]\s*(.*)", line)
        if legacy_match:
            step_idx += 1
            rest = legacy_match.group(2)
            parts = rest.split(" | ", 2)
            action = parts[0].strip() if len(parts) > 0 else ""
            data = parts[1].strip() if len(parts) > 1 else ""
            expected = parts[2].strip() if len(parts) > 2 else ""
            if action:
                steps.append(
                    TestStep(step=step_idx, action=action, data=data, expected=expected)
                )
            continue

        # 4. Bare pipe format: "action | data | expected"
        if " | " in line:
            step_idx += 1
            parts = line.split(" | ", 2)
            action = parts[0].strip() if len(parts) > 0 else ""
            data = parts[1].strip() if len(parts) > 1 else ""
            expected = parts[2].strip() if len(parts) > 2 else ""
            if action:
                steps.append(
                    TestStep(step=step_idx, action=action, data=data, expected=expected)
                )
            continue

        # Fallback: treat the entire line as an action
        step_idx += 1
        steps.append(TestStep(step=step_idx, action=line))

    return steps
