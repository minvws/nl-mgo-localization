import argparse
import logging
from argparse import Namespace
from typing import Iterator

import pytest
from pytest import LogCaptureFixture
from pytest_mock import MockerFixture

from app.cli.commands.update_zorgab_search_index_command import UpdateZorgABSearchIndexCommand
from app.normalization.models import NormalizedOrganization
from app.search_indexation.repositories import (
    ZorgABEncryptedEndpointsRepository,
    ZorgABNormalizedOrganizationsRepository,
)
from app.search_indexation.services import (
    ZorgABEncryptedEndpointsProvider,
    ZorgABNormalizedOrganizationsProvider,
)
from app.zorgab_scraper.config import IdentifierSource
from tests.utils import assert_captured_logs


@pytest.fixture()
def normalized_organization() -> NormalizedOrganization:
    return {"id": "org-123", "name": "Test Organization"}


class TestUpdateZorgABSearchIndexCommand:
    def test_happy_path(
        self,
        normalized_organization: NormalizedOrganization,
        caplog: LogCaptureFixture,
        mocker: MockerFixture,
    ) -> None:
        mock_provider = mocker.Mock(spec=ZorgABNormalizedOrganizationsProvider)
        mock_normalized_organizations_repository = mocker.Mock(spec=ZorgABNormalizedOrganizationsRepository)
        mock_encrypted_endpoints_provider = mocker.Mock(spec=ZorgABEncryptedEndpointsProvider)
        mock_encrypted_endpoints_repository = mocker.Mock(spec=ZorgABEncryptedEndpointsRepository)

        mock_provider.get_all.return_value = iter([normalized_organization])
        mock_encrypted_endpoints_provider.get_all.return_value = {"org-123": "encrypted-url-123"}
        mock_normalized_organizations_repository.save.side_effect = lambda orgs: list(orgs)

        args = Namespace(
            scrape_limit=0,
            scrape_workers=4,
            scrape_sources=[IdentifierSource.zakl_xml, IdentifierSource.agb_csv],
        )
        caplog.set_level(logging.INFO)

        command = UpdateZorgABSearchIndexCommand(
            normalized_organizations_provider=mock_provider,
            normalized_organizations_repository=mock_normalized_organizations_repository,
            encrypted_endpoints_provider=mock_encrypted_endpoints_provider,
            encrypted_endpoints_repository=mock_encrypted_endpoints_repository,
        )
        command.run(args)

        assert_captured_logs(
            caplog,
            [
                ("Search index update started", logging.INFO),
                ("Saving search index", logging.INFO),
                ("Search index saved successfully", logging.INFO),
                ("Exporting encrypted endpoints for search index", logging.INFO),
                ("Encrypted endpoints export completed successfully", logging.INFO),
                ("Saving encrypted endpoints", logging.INFO),
                ("Encrypted endpoints saved successfully", logging.INFO),
                ("Search index update completed successfully", logging.INFO),
            ],
        )

        mock_provider.get_all.assert_called_once_with(args.scrape_limit, args.scrape_workers, args.scrape_sources)
        mock_normalized_organizations_repository.save.assert_called_once()
        mock_encrypted_endpoints_repository.save.assert_called_once_with({"org-123": "encrypted-url-123"})
        mock_encrypted_endpoints_provider.get_all.assert_called_once()

    def test_persistence_failure(
        self,
        normalized_organization: NormalizedOrganization,
        caplog: LogCaptureFixture,
        mocker: MockerFixture,
    ) -> None:
        mock_provider = mocker.Mock(spec=ZorgABNormalizedOrganizationsProvider)
        mock_normalized_organizations_repository = mocker.Mock(spec=ZorgABNormalizedOrganizationsRepository)
        mock_encrypted_endpoints_provider = mocker.Mock(spec=ZorgABEncryptedEndpointsProvider)
        mock_encrypted_endpoints_repository = mocker.Mock(spec=ZorgABEncryptedEndpointsRepository)

        mock_provider.get_all.return_value = iter([normalized_organization])

        def save_then_fail(normalized_organizations: Iterator[NormalizedOrganization]) -> None:
            list(normalized_organizations)
            raise Exception("Persistence failure")

        mock_normalized_organizations_repository.save.side_effect = save_then_fail

        args = Namespace(
            scrape_limit=0,
            scrape_workers=4,
            scrape_sources=[IdentifierSource.zakl_xml, IdentifierSource.agb_csv],
        )
        caplog.set_level(logging.INFO)

        command = UpdateZorgABSearchIndexCommand(
            normalized_organizations_provider=mock_provider,
            normalized_organizations_repository=mock_normalized_organizations_repository,
            encrypted_endpoints_provider=mock_encrypted_endpoints_provider,
            encrypted_endpoints_repository=mock_encrypted_endpoints_repository,
        )

        with pytest.raises(Exception, match="Persistence failure"):
            command.run(args)

        assert_captured_logs(
            caplog,
            [
                ("Search index update started", logging.INFO),
                ("Saving search index", logging.INFO),
            ],
        )

        mock_provider.get_all.assert_called_once_with(args.scrape_limit, args.scrape_workers, args.scrape_sources)
        mock_normalized_organizations_repository.save.assert_called_once()
        mock_encrypted_endpoints_repository.save.assert_not_called()
        mock_encrypted_endpoints_provider.get_all.assert_not_called()

    def test_encrypted_endpoints_save_failure(
        self,
        normalized_organization: NormalizedOrganization,
        caplog: LogCaptureFixture,
        mocker: MockerFixture,
    ) -> None:
        mock_provider = mocker.Mock(spec=ZorgABNormalizedOrganizationsProvider)
        mock_normalized_organizations_repository = mocker.Mock(spec=ZorgABNormalizedOrganizationsRepository)
        mock_encrypted_endpoints_provider = mocker.Mock(spec=ZorgABEncryptedEndpointsProvider)
        mock_encrypted_endpoints_repository = mocker.Mock(spec=ZorgABEncryptedEndpointsRepository)

        mock_provider.get_all.return_value = iter([normalized_organization])
        mock_encrypted_endpoints_provider.get_all.return_value = {"org-123": "encrypted-url-123"}
        mock_normalized_organizations_repository.save.side_effect = lambda orgs: list(orgs)
        mock_encrypted_endpoints_repository.save.side_effect = Exception("Save failure")

        args = Namespace(
            scrape_limit=0,
            scrape_workers=4,
            scrape_sources=[IdentifierSource.zakl_xml, IdentifierSource.agb_csv],
        )
        caplog.set_level(logging.INFO)

        command = UpdateZorgABSearchIndexCommand(
            normalized_organizations_provider=mock_provider,
            normalized_organizations_repository=mock_normalized_organizations_repository,
            encrypted_endpoints_provider=mock_encrypted_endpoints_provider,
            encrypted_endpoints_repository=mock_encrypted_endpoints_repository,
        )

        with pytest.raises(Exception, match="Save failure"):
            command.run(args)

        assert_captured_logs(
            caplog,
            [
                ("Search index update started", logging.INFO),
                ("Saving search index", logging.INFO),
                ("Search index saved successfully", logging.INFO),
                ("Exporting encrypted endpoints for search index", logging.INFO),
                ("Encrypted endpoints export completed successfully", logging.INFO),
                ("Saving encrypted endpoints", logging.INFO),
                ("Saving encrypted endpoints failed", logging.ERROR),
            ],
        )

        mock_provider.get_all.assert_called_once_with(args.scrape_limit, args.scrape_workers, args.scrape_sources)
        mock_normalized_organizations_repository.save.assert_called_once()
        mock_encrypted_endpoints_repository.save.assert_called_once_with({"org-123": "encrypted-url-123"})
        mock_encrypted_endpoints_provider.get_all.assert_called_once()

    def test_init_arguments(self) -> None:
        parser = argparse.ArgumentParser()
        subparsers = parser.add_subparsers()

        UpdateZorgABSearchIndexCommand.init_arguments(subparsers)

        args = parser.parse_args(
            [
                UpdateZorgABSearchIndexCommand.NAME,
                "--scrape-limit",
                "10",
                "--scrape-workers",
                "2",
            ]
        )

        assert args.scrape_limit == 10
        assert args.scrape_workers == 2
