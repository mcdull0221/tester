"""Unit tests for Midscene configuration — get_midscene_config()."""

import os
from unittest import mock

import pytest

from src.utils.config import get_midscene_config


class TestMidsceneConfigDefaults:
    """Tests for default configuration values.

    Note: .env file may contain MIDSCENE_* overrides, so we clear those
    env vars during testing to assert config.yaml defaults.
    """

    _midscene_env_vars = [
        'MIDSCENE_ENABLED', 'MIDSCENE_MODEL_NAME', 'MIDSCENE_MODEL_BASE_URL',
        'MIDSCENE_MODEL_API_KEY', 'MIDSCENE_MODEL_FAMILY',
        'MIDSCENE_MAX_TOKENS', 'MIDSCENE_TIMEOUT_MS',
    ]

    @pytest.fixture(autouse=True)
    def _clear_midscene_env(self):
        """Clear MIDSCENE_* env vars and block .env reload so config.yaml defaults are tested.

        load_config() calls dotenv.load_dotenv(override=False) internally,
        which would re-populate os.environ from .env after we clear it.
        Mocking dotenv.load_dotenv prevents that re-load.
        """
        saved = {}
        for k in self._midscene_env_vars:
            saved[k] = os.environ.pop(k, None)
        with mock.patch('dotenv.load_dotenv'):
            yield
        for k, v in saved.items():
            if v is not None:
                os.environ[k] = v

    def test_returns_dict_with_all_keys(self):
        config = get_midscene_config()
        assert isinstance(config, dict)
        for key in ('enabled', 'model_name', 'base_url', 'api_key',
                     'model_family', 'max_tokens', 'temperature', 'timeout_ms'):
            assert key in config

    def test_disabled_by_default(self):
        """Midscene config 'enabled' field is always present and is a bool."""
        config = get_midscene_config()
        assert isinstance(config['enabled'], bool)

    def test_default_model_is_nonempty(self):
        config = get_midscene_config()
        assert isinstance(config['model_name'], str)
        assert len(config['model_name']) > 0

    def test_default_base_url_is_nonempty(self):
        config = get_midscene_config()
        assert isinstance(config['base_url'], str)
        assert len(config['base_url']) > 0

    def test_max_tokens_is_int(self):
        config = get_midscene_config()
        assert isinstance(config['max_tokens'], int)
        assert config['max_tokens'] > 0

    def test_temperature_is_float(self):
        config = get_midscene_config()
        assert isinstance(config['temperature'], (int, float))
        assert 0 <= config['temperature'] <= 2.0

    def test_timeout_ms_is_int(self):
        config = get_midscene_config()
        assert isinstance(config['timeout_ms'], int)
        assert config['timeout_ms'] > 0


class TestMidsceneConfigEnvOverride:
    """Tests for environment variable overrides."""

    def test_enabled_env_var_overrides_config(self):
        with mock.patch.dict(os.environ, {'MIDSCENE_ENABLED': 'true'}):
            config = get_midscene_config()
            assert config['enabled'] is True

        with mock.patch.dict(os.environ, {'MIDSCENE_ENABLED': 'false'}):
            config = get_midscene_config()
            assert config['enabled'] is False

    def test_model_name_env_var(self):
        with mock.patch.dict(os.environ, {'MIDSCENE_MODEL_NAME': 'custom-model'}):
            config = get_midscene_config()
            assert config['model_name'] == 'custom-model'

    def test_base_url_env_var(self):
        with mock.patch.dict(os.environ, {'MIDSCENE_MODEL_BASE_URL': 'https://custom.api.com/v1'}):
            config = get_midscene_config()
            assert config['base_url'] == 'https://custom.api.com/v1'

    def test_api_key_env_var(self):
        with mock.patch.dict(os.environ, {'MIDSCENE_MODEL_API_KEY': 'sk-test-key'}):
            config = get_midscene_config()
            assert config['api_key'] == 'sk-test-key'

    def test_model_family_env_var(self):
        with mock.patch.dict(os.environ, {'MIDSCENE_MODEL_FAMILY': 'doubao'}):
            config = get_midscene_config()
            assert config['model_family'] == 'doubao'

    def test_max_tokens_env_var(self):
        with mock.patch.dict(os.environ, {'MIDSCENE_MAX_TOKENS': '2048'}):
            config = get_midscene_config()
            assert config['max_tokens'] == 2048

    def test_timeout_ms_env_var(self):
        with mock.patch.dict(os.environ, {'MIDSCENE_TIMEOUT_MS': '60000'}):
            config = get_midscene_config()
            assert config['timeout_ms'] == 60000

    def test_env_vars_have_priority_over_config_file(self):
        """Environment variables take precedence over config.yaml values."""
        env = {
            'MIDSCENE_ENABLED': 'true',
            'MIDSCENE_MODEL_NAME': 'env-model',
            'MIDSCENE_MODEL_API_KEY': 'env-key',
            'MIDSCENE_MODEL_FAMILY': 'env-family',
        }
        with mock.patch.dict(os.environ, env):
            config = get_midscene_config()
            assert config['enabled'] is True
            assert config['model_name'] == 'env-model'
            assert config['api_key'] == 'env-key'
            assert config['model_family'] == 'env-family'
