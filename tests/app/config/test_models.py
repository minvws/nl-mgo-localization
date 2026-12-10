from configparser import ConfigParser
from typing import Any

import pytest
from pydantic import ValidationError

from app.config.models import AppEnvironment, Config, NoOpMetricConfig, StatsDMetricConfig
from app.config.services import AppConfigLoader
from app.utils import root_path


class TestConfig:
    @staticmethod
    def full_config_dict() -> dict[str, Any]:  # type: ignore[explicit-any]
        config_parser = AppConfigLoader(
            config_parser=ConfigParser(),
            config_path=root_path("app.conf.test"),
        )
        return config_parser.load_dict()

    @pytest.mark.parametrize(
        "raw_tasks, expected",
        [
            (
                """
                task1
                task2 -a value
                task3 --flag --option=value
                """,
                ["task1", "task2 -a value", "task3 --flag --option=value"],
            ),
            (
                """task-with-spaces  --dry-run""",
                ["task-with-spaces  --dry-run"],
            ),
            ("", []),
        ],
        ids=[
            "multiple_tasks_with_dash_args",
            "task_with_spaces",
            "empty_string_returns_empty_list",
        ],
    )
    def test_parse_on_startup_cron_commands(self, raw_tasks: str, expected: list[str]) -> None:
        config_dict = self.full_config_dict()
        config_dict["app"]["on_startup_cron_commands"] = raw_tasks

        config = Config.model_validate(config_dict)

        assert config.app.on_startup_cron_commands == expected

    def test_requires_mock_base_url(self) -> None:
        config_dict = self.full_config_dict()
        config_dict["app"].pop("mock_base_url")

        with pytest.raises(ValidationError):
            Config.model_validate(config_dict)

    def test_requires_app_env(self) -> None:
        config_dict = self.full_config_dict()
        config_dict["app"].pop("env")

        with pytest.raises(ValidationError, match=r"app\.env"):
            Config.model_validate(config_dict)

    def test_app_env_is_configured_in_test_config(self) -> None:
        config = Config.model_validate(self.full_config_dict())

        assert config.app.env == AppEnvironment.test

    @pytest.mark.parametrize("env", list(AppEnvironment))
    def test_app_env_accepts_valid_values(self, env: AppEnvironment) -> None:
        config_dict = self.full_config_dict()
        config_dict["app"]["env"] = env.value

        config = Config.model_validate(config_dict)

        assert config.app.env == env

    def test_app_env_rejects_invalid_value(self) -> None:
        config_dict = self.full_config_dict()
        config_dict["app"]["env"] = "local"

        with pytest.raises(ValidationError, match=r"app\.env"):
            Config.model_validate(config_dict)

    def test_metric_defaults_to_noop(self) -> None:
        config = Config.model_validate(self.full_config_dict())

        assert isinstance(config.metric, NoOpMetricConfig)
        assert config.metric.adapter == "noop"

    def test_metric_accepts_statsd_config(self) -> None:
        config_dict = self.full_config_dict()
        config_dict["metric"] = {"adapter": "statsd", "host": "statsd.example", "port": 8125}

        config = Config.model_validate(config_dict)

        assert isinstance(config.metric, StatsDMetricConfig)
        assert config.metric.host == "statsd.example"
        assert config.metric.port == 8125
