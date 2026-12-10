import argparse
import logging
from argparse import Namespace

import pytest
from pytest import LogCaptureFixture
from pytest_mock import MockerFixture

from app.cli.commands.update_mock_search_index_command import UpdateMockSearchIndexCommand
from app.config.models import AppEnvironment
from app.search_indexation.repositories import (
    MockEncryptedEndpointsRepository,
    MockNormalizedOrganizationReadRepository,
    MockNormalizedOrganizationsRepository,
)
from app.search_indexation.services import MockEncryptedEndpointsProvider
from tests.utils import assert_captured_logs


class TestUpdateMockSearchIndexCommand:
    def test_happy_path(self, caplog: LogCaptureFixture, mocker: MockerFixture) -> None:
        mock_organization_mock_repository = mocker.Mock(spec=MockNormalizedOrganizationReadRepository)
        mock_organization_mock_repository.get_mock_organizations.return_value = [{"id": "agb:1", "name": "Mock Org"}]
        mock_encrypted_endpoints_mock_provider = mocker.Mock(spec=MockEncryptedEndpointsProvider)
        mock_encrypted_endpoints_mock_provider.get_all.return_value = {1: "enc-1"}
        mock_normalized_organizations_repository = mocker.Mock(spec=MockNormalizedOrganizationsRepository)
        mock_encrypted_endpoints_mock_repository = mocker.Mock(spec=MockEncryptedEndpointsRepository)

        command = UpdateMockSearchIndexCommand(
            app_env=AppEnvironment.test,
            mock_normalized_organization_repository=mock_organization_mock_repository,
            encrypted_endpoints_provider=mock_encrypted_endpoints_mock_provider,
            normalized_organizations_repository=mock_normalized_organizations_repository,
            encrypted_endpoints_repository=mock_encrypted_endpoints_mock_repository,
        )

        caplog.set_level(logging.INFO)
        command.run(Namespace())

        assert_captured_logs(
            caplog,
            [
                ("Mock search index update started", logging.INFO),
                ("Saving mock search index", logging.INFO),
                ("Mock search index saved successfully", logging.INFO),
                ("Exporting encrypted mock endpoints", logging.INFO),
                ("Encrypted mock endpoints saved successfully", logging.INFO),
                ("Mock search index update completed successfully", logging.INFO),
            ],
        )
        mock_normalized_organizations_repository.save.assert_called_once_with([{"id": "agb:1", "name": "Mock Org"}])
        mock_encrypted_endpoints_mock_repository.save.assert_called_once_with({1: "enc-1"})

    def test_encrypted_endpoints_save_failure(self, caplog: LogCaptureFixture, mocker: MockerFixture) -> None:
        mock_organization_mock_repository = mocker.Mock(spec=MockNormalizedOrganizationReadRepository)
        mock_organization_mock_repository.get_mock_organizations.return_value = [{"id": "agb:1", "name": "Mock Org"}]
        mock_encrypted_endpoints_mock_provider = mocker.Mock(spec=MockEncryptedEndpointsProvider)
        mock_encrypted_endpoints_mock_provider.get_all.return_value = {1: "enc-1"}
        mock_normalized_organizations_repository = mocker.Mock(spec=MockNormalizedOrganizationsRepository)
        mock_encrypted_endpoints_mock_repository = mocker.Mock(spec=MockEncryptedEndpointsRepository)
        mock_encrypted_endpoints_mock_repository.save.side_effect = Exception("Save failure")

        command = UpdateMockSearchIndexCommand(
            app_env=AppEnvironment.test,
            mock_normalized_organization_repository=mock_organization_mock_repository,
            encrypted_endpoints_provider=mock_encrypted_endpoints_mock_provider,
            normalized_organizations_repository=mock_normalized_organizations_repository,
            encrypted_endpoints_repository=mock_encrypted_endpoints_mock_repository,
        )

        caplog.set_level(logging.INFO)

        with pytest.raises(Exception, match="Save failure"):
            command.run(Namespace())

        assert_captured_logs(
            caplog,
            [
                ("Mock search index update started", logging.INFO),
                ("Saving mock search index", logging.INFO),
                ("Mock search index saved successfully", logging.INFO),
                ("Exporting encrypted mock endpoints", logging.INFO),
                ("Saving encrypted mock endpoints failed", logging.ERROR),
            ],
        )

    @pytest.mark.parametrize("input_value", ["Y", "y"])
    def test_when_app_environment_is_production_execution_is_resumed_with_confirmation(
        self, mocker: MockerFixture, input_value: str
    ) -> None:
        mocker.patch("builtins.input", return_value=input_value)
        mock_print = mocker.patch("builtins.print")
        mock_organization_mock_repository = mocker.Mock(spec=MockNormalizedOrganizationReadRepository)

        command = UpdateMockSearchIndexCommand(
            app_env=AppEnvironment.production,
            mock_normalized_organization_repository=mock_organization_mock_repository,
            encrypted_endpoints_provider=mocker.Mock(),
            normalized_organizations_repository=mocker.Mock(),
            encrypted_endpoints_repository=mocker.Mock(),
        )

        command.run(Namespace())

        mock_print.assert_not_called()
        mock_organization_mock_repository.get_mock_organizations.assert_called_once()

    @pytest.mark.parametrize("input_value", ["N", "n", ""])
    def test_when_app_environment_is_production_execution_is_aborted_without_confirmation(
        self, mocker: MockerFixture, input_value: str
    ) -> None:
        mocker.patch("builtins.input", return_value=input_value)
        mock_print = mocker.patch("builtins.print")
        mock_organization_mock_repository = mocker.Mock(spec=MockNormalizedOrganizationReadRepository)

        command = UpdateMockSearchIndexCommand(
            app_env=AppEnvironment.production,
            mock_normalized_organization_repository=mock_organization_mock_repository,
            encrypted_endpoints_provider=mocker.Mock(),
            normalized_organizations_repository=mocker.Mock(),
            encrypted_endpoints_repository=mocker.Mock(),
        )

        command.run(Namespace())

        mock_print.assert_called_once_with("Aborting...")
        mock_organization_mock_repository.get_mock_organizations.assert_not_called()

    def test_init_arguments(self) -> None:
        parser = argparse.ArgumentParser()
        subparsers = parser.add_subparsers()

        UpdateMockSearchIndexCommand.init_arguments(subparsers)

        parser.parse_args([UpdateMockSearchIndexCommand.NAME])
        assert UpdateMockSearchIndexCommand.NAME in parser.format_help()
