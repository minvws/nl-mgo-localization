import logging
from argparse import Namespace
from typing import Final

import inject

from app.search_indexation.models import EncryptedEndpoints, NormalizedOrganizations
from app.search_indexation.repositories import (
    ZorgABEncryptedEndpointsRepository,
    ZorgABNormalizedOrganizationsRepository,
)
from app.search_indexation.services import (
    ZorgABEncryptedEndpointsProvider,
    ZorgABNormalizedOrganizationsProvider,
)
from app.zorgab_scraper.config import IdentifierSource
from cli import Command, ListType, SubParsers

logger = logging.getLogger(__name__)


class UpdateZorgABSearchIndexCommand(Command):
    NAME: Final[str] = "search-index:update"

    @inject.autoparams(
        "normalized_organizations_provider",
        "normalized_organizations_repository",
        "encrypted_endpoints_provider",
        "encrypted_endpoints_repository",
    )
    def __init__(
        self,
        normalized_organizations_provider: ZorgABNormalizedOrganizationsProvider,
        normalized_organizations_repository: ZorgABNormalizedOrganizationsRepository,
        encrypted_endpoints_provider: ZorgABEncryptedEndpointsProvider,
        encrypted_endpoints_repository: ZorgABEncryptedEndpointsRepository,
    ) -> None:
        """
        Command to update the search index with organization data from ZorgAB.
        Scrapes and normalizes organizations into a format suitable for a search index.
        The output file is written to a static mount folder to serve it to clients.
        """
        self.__normalized_organizations_provider = normalized_organizations_provider
        self.__normalized_organizations_repository = normalized_organizations_repository
        self.__encrypted_endpoints_provider = encrypted_endpoints_provider
        self.__encrypted_endpoints_repository = encrypted_endpoints_repository

    @classmethod
    def init_arguments(cls, subparser: SubParsers) -> None:
        parser = subparser.add_parser(
            cls.NAME,
            help="Scrape organization data from ZorgAB, normalize it, and update the search index",
        )
        parser.add_argument(
            "--scrape-limit",
            "-l",
            type=int,
            default=0,
            help="Maximum number of identifiers to process for scraping; 0 or negative for no limit",
        )
        parser.add_argument(
            "--scrape-workers",
            "-w",
            type=int,
            default=4,
            help="Number of concurrent workers to use for scraping; set to 1 for sequential processing",
        )
        parser.add_argument(
            "--scrape-sources",
            "-s",
            type=ListType(IdentifierSource),
            default=list(IdentifierSource),
            help="Comma-separated list of identifier sources to use for scraping",
        )

    def run(self, args: Namespace) -> None:
        logger.info("Search index update started")

        normalized_organizations = self.__normalized_organizations_provider.get_all(
            args.scrape_limit,
            args.scrape_workers,
            args.scrape_sources,
        )

        self.__save_search_index(normalized_organizations)

        logger.info("Exporting encrypted endpoints for search index")
        encrypted_endpoints = self.__encrypted_endpoints_provider.get_all()
        logger.info("Encrypted endpoints export completed successfully")

        self.__save_encrypted_endpoints(encrypted_endpoints)

        logger.info("Search index update completed successfully")

    def __save_search_index(self, normalized_organizations: NormalizedOrganizations) -> None:
        logger.info("Saving search index")

        try:
            self.__normalized_organizations_repository.save(normalized_organizations)
        except Exception:
            logger.exception("Saving search index failed")
            raise

        logger.info("Search index saved successfully")

    def __save_encrypted_endpoints(self, encrypted_endpoints: EncryptedEndpoints) -> None:
        logger.info("Saving encrypted endpoints")

        try:
            self.__encrypted_endpoints_repository.save(encrypted_endpoints)
        except Exception:
            logger.exception("Saving encrypted endpoints failed")
            raise

        logger.info("Encrypted endpoints saved successfully")
