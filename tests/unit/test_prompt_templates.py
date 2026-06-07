"""Unit tests for prompt template loading."""
import pytest
import yaml
from pathlib import Path

from src.utils.config import get_prompt_templates_dir


class TestPromptTemplates:
    """Verify prompt YAML templates are valid and loadable."""

    def test_case_generation_template_exists(self):
        templates_dir = get_prompt_templates_dir()
        template_path = templates_dir / "case_generation.yaml"
        assert template_path.exists()

    def test_case_generation_template_loads(self):
        templates_dir = get_prompt_templates_dir()
        with open(templates_dir / "case_generation.yaml", 'r', encoding='utf-8') as f:
            template = yaml.safe_load(f)
        assert template is not None
        assert "system" in template
        assert "user_prompt_template" in template

    def test_case_review_template_exists(self):
        templates_dir = get_prompt_templates_dir()
        template_path = templates_dir / "case_review.yaml"
        assert template_path.exists()

    def test_case_review_template_loads(self):
        templates_dir = get_prompt_templates_dir()
        with open(templates_dir / "case_review.yaml", 'r', encoding='utf-8') as f:
            template = yaml.safe_load(f)
        assert template is not None
        assert "system" in template

    def test_step_parsing_template_exists(self):
        templates_dir = get_prompt_templates_dir()
        template_path = templates_dir / "step_parsing.yaml"
        assert template_path.exists()

    def test_step_parsing_template_loads(self):
        templates_dir = get_prompt_templates_dir()
        with open(templates_dir / "step_parsing.yaml", 'r', encoding='utf-8') as f:
            template = yaml.safe_load(f)
        assert template is not None
        assert "system" in template

    def test_user_prompt_variable_interpolation(self):
        """Verify user_prompt_template has expected variables for format()."""
        templates_dir = get_prompt_templates_dir()
        with open(templates_dir / "case_generation.yaml", 'r', encoding='utf-8') as f:
            template = yaml.safe_load(f)

        user_template = template["user_prompt_template"]
        # The v3 template uses {test_points_json} for multi-phase mode
        # Legacy mode uses inline prompt construction, not this template
        assert "{test_points_json}" in user_template, (
            "Missing variable {test_points_json} in user_prompt_template"
        )
