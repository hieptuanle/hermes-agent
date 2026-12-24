"""Tests for Patch #21: cron.skip_memory config + per-job override."""

from cron.scheduler import _resolve_cron_skip_memory


def test_default_is_false():
    assert _resolve_cron_skip_memory({}, {}) is False
    assert _resolve_cron_skip_memory({"id": "j1"}, {"cron": {}}) is False


def test_config_enables_skip_memory():
    assert _resolve_cron_skip_memory({"id": "j1"}, {"cron": {"skip_memory": True}}) is True
    assert _resolve_cron_skip_memory({"id": "j1"}, {"cron": {"skip_memory": False}}) is False


def test_per_job_overrides_config():
    assert _resolve_cron_skip_memory({"skip_memory": False}, {"cron": {"skip_memory": True}}) is False
    assert _resolve_cron_skip_memory({"skip_memory": True}, {"cron": {"skip_memory": False}}) is True
