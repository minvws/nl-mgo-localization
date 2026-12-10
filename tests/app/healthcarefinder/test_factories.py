import pytest
from pytest_mock import MockerFixture

from app.addressing.addressing_service import AddressingService
from app.config.models import Config, HealthcareAdapterType
from app.exceptions.config_exception import ConfigException
from app.healthcarefinder.factory import HealthcareFinderAdapterFactory
from app.healthcarefinder.mock.adapter import MockHealthcareFinderAdapter
from app.healthcarefinder.zorgab.zorgab import ZorgABAdapter
from app.healthcarefinder.zorgab_mock.zorgab_mock import ZorgABMockHydrationAdapter
from tests.utils import configure_bindings


class TestFactory:
    @pytest.mark.parametrize(
        "adapter_type, expected",
        [
            (HealthcareAdapterType.zorgab, ZorgABAdapter),
            (HealthcareAdapterType.mock_zorgab_hydrated, ZorgABMockHydrationAdapter),
            (HealthcareAdapterType.mock, MockHealthcareFinderAdapter),
        ],
    )
    def test_returns_correct_healthcare_adapter(
        self,
        adapter_type: HealthcareAdapterType,
        expected: type[object],
        mocker: MockerFixture,
        config: Config,
    ) -> None:
        configure_bindings(config=config)

        mock_addressing_service = mocker.Mock(AddressingService)
        factory = HealthcareFinderAdapterFactory(mock_addressing_service, config)
        adapter = factory.create(adapter_type)

        assert isinstance(adapter, expected)

    def test_throws_config_exception_for_invalid_adapter_type(self, mocker: MockerFixture, config: Config) -> None:
        mock_addressing_service = mocker.Mock(AddressingService)
        factory = HealthcareFinderAdapterFactory(mock_addressing_service, config)

        mock_healthcare_adapter_type = mocker.patch("app.config.models.HealthcareAdapterType")
        mock_healthcare_adapter_type.__getitem__.return_value = "invalid"

        with pytest.raises(ConfigException):
            factory.create(mock_healthcare_adapter_type)
