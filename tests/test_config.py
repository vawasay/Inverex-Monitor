from pydantic import ValidationError
import pytest

from app.core.config import Settings


class IsolatedSettings(Settings):
    model_config = {**Settings.model_config, "env_file": None}


def test_empty_retention_setting_keeps_retention_disabled(monkeypatch) -> None:
    monkeypatch.setenv("DATA_RETENTION_DAYS", "")
    configured = IsolatedSettings()

    assert configured.data_retention_days is None


def test_retention_setting_requires_a_positive_bounded_number() -> None:
    with pytest.raises(ValidationError):
        IsolatedSettings(data_retention_days=0)
    with pytest.raises(ValidationError):
        IsolatedSettings(data_retention_days=3651)
