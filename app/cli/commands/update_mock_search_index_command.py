import logging
from argparse import Namespace
from typing import Final

import inject

from app.config.models import AppEnvironment
from app.search_indexation.repositories import (
    MockEncryptedEndpointsRepository,
    MockNormalizedOrganizationReadRepository,
    MockNormalizedOrganizationsRepository,
)
from app.search_indexation.services import MockEncryptedEndpointsProvider
from cli import Command, SubParsers

logger = logging.getLogger(__name__)


class UpdateMockSearchIndexCommand(Command):
    """
    Export mock-only search index files for development and e2e testing.
    """

    NAME: Final[str] = "mock-search-index:update"

    @inject.autoparams(
        "app_env",
        "mock_normalized_organization_repository",
        "encrypted_endpoints_provider",
        "normalized_organizations_repository",
        "encrypted_endpoints_repository",
    )
    def __init__(
        self,
        app_env: AppEnvironment,
        mock_normalized_organization_repository: MockNormalizedOrganizationReadRepository,
        encrypted_endpoints_provider: MockEncryptedEndpointsProvider,
        normalized_organizations_repository: MockNormalizedOrganizationsRepository,
        encrypted_endpoints_repository: MockEncryptedEndpointsRepository,
    ) -> None:
        self.__app_env = app_env
        self.__mock_normalized_organization_repository = mock_normalized_organization_repository
        self.__encrypted_endpoints_provider = encrypted_endpoints_provider
        self.__normalized_organizations_repository = normalized_organizations_repository
        self.__encrypted_endpoints_repository = encrypted_endpoints_repository

    @classmethod
    def init_arguments(cls, subparser: SubParsers) -> None:
        subparser.add_parser(cls.NAME)

    def run(self, args: Namespace) -> None:
        if self.__app_env == AppEnvironment.production:
            confirmation = input(
                (
                    "This command generates mock data not meant for production environments. "
                    "Do you want to continue? (y/N): "
                )
            )

            if confirmation.lower() != "y":
                print("Aborting...")
                return

        logger.info("Mock search index update started")

        self.__save_mock_search_index()
        self.__save_mock_encrypted_endpoints()

        logger.info("Mock search index update completed successfully")

    def __save_mock_search_index(self) -> None:
        logger.info("Saving mock search index")

        mock_organizations = self.__mock_normalized_organization_repository.get_mock_organizations()
        self.__normalized_organizations_repository.save(mock_organizations)

        logger.info("Mock search index saved successfully")

    def __save_mock_encrypted_endpoints(self) -> None:
        logger.info("Exporting encrypted mock endpoints")

        encrypted_endpoints = self.__encrypted_endpoints_provider.get_all()

        try:
            self.__encrypted_endpoints_repository.save(encrypted_endpoints)
        except Exception:
            logger.exception("Saving encrypted mock endpoints failed")
            raise

        logger.info("Encrypted mock endpoints saved successfully")
