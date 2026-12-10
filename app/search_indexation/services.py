import logging
from typing import Protocol

import inject

from app.addressing.services import EndpointJWEWrapper
from app.normalization.organization import OrganizationNormalizer
from app.search_indexation.models import EncryptedEndpoints, NormalizedOrganizations, RawEndpoints
from app.search_indexation.repositories import (
    MockNormalizedOrganizationReadRepository,
    MockRawEndpointsRepository,
    ZorgABRawEndpointsRepository,
)
from app.zorgab_scraper.config import IdentifierSource
from app.zorgab_scraper.scraper import ZorgabScraper

logger = logging.getLogger(__name__)


class RawEndpointsEncryptor:
    """
    Encrypts a collection of raw endpoint URLs into JWE-wrapped tokens,
    indexed by endpoint id.
    """

    @inject.autoparams("endpoint_jwe_wrapper")
    def __init__(self, endpoint_jwe_wrapper: EndpointJWEWrapper) -> None:
        self.__endpoint_jwe_wrapper = endpoint_jwe_wrapper

    def encrypt(self, endpoints: RawEndpoints) -> EncryptedEndpoints:
        encrypted: EncryptedEndpoints = {}

        for endpoint_id, url in endpoints.items():
            try:
                encrypted[endpoint_id] = self.__endpoint_jwe_wrapper.wrap(url)
            except Exception as e:
                raise RuntimeError(f"Failed to encrypt endpoint id={endpoint_id}") from e

        return encrypted


class EncryptedEndpointsProvider(Protocol):
    """Shared interface for use-case-specific encrypted endpoint providers."""

    def get_all(self) -> EncryptedEndpoints: ...


class MockEncryptedEndpointsProvider(EncryptedEndpointsProvider):
    """
    Provides encrypted endpoints for the mock search index command.
    Fetches mock endpoints from the filesystem and encrypts them.
    """

    @inject.autoparams("mock_raw_endpoints_repository", "raw_endpoints_encryptor")
    def __init__(
        self,
        mock_raw_endpoints_repository: MockRawEndpointsRepository,
        raw_endpoints_encryptor: RawEndpointsEncryptor,
    ) -> None:
        self.__mock_raw_endpoints_repository = mock_raw_endpoints_repository
        self.__raw_endpoints_encryptor = raw_endpoints_encryptor

    def get_all(self) -> EncryptedEndpoints:
        logger.debug("Started fetching endpoints to use in the mock search index")

        raw_mock_endpoints = self.__mock_raw_endpoints_repository.find_all()
        logger.debug("Found %s mock endpoints to encrypt", len(raw_mock_endpoints))

        return self.__raw_endpoints_encryptor.encrypt(raw_mock_endpoints)


class ZorgABEncryptedEndpointsProvider(EncryptedEndpointsProvider):
    """
    Provides encrypted endpoints for the ZorgAB search index command.
    Fetches all endpoints from the database, optionally merges in mock endpoints,
    and encrypts the combined set.
    """

    @inject.autoparams("zorgab_raw_endpoints_repository", "mock_raw_endpoints_repository", "raw_endpoints_encryptor")
    def __init__(
        self,
        zorgab_raw_endpoints_repository: ZorgABRawEndpointsRepository,
        mock_raw_endpoints_repository: MockRawEndpointsRepository,
        raw_endpoints_encryptor: RawEndpointsEncryptor,
        include_mock_organizations: bool = False,
    ) -> None:
        self.__zorgab_raw_endpoints_repository = zorgab_raw_endpoints_repository
        self.__mock_raw_endpoints_repository = mock_raw_endpoints_repository
        self.__raw_endpoints_encryptor = raw_endpoints_encryptor
        self.__include_mock_organizations = include_mock_organizations

    def get_all(self) -> EncryptedEndpoints:
        logger.debug("Started fetching endpoints to use in the ZorgAB search index")

        all_endpoints = self.__zorgab_raw_endpoints_repository.find_all()

        if self.__include_mock_organizations:
            mock_endpoints = self.__mock_raw_endpoints_repository.find_all()
            logger.debug(
                "Fetched %d ZorgAB endpoints and %d mock endpoints, together %d endpoints",
                len(all_endpoints),
                len(mock_endpoints),
                len(all_endpoints) + len(mock_endpoints),
            )
            all_endpoints = {**all_endpoints, **mock_endpoints}

        logger.debug("Found %s endpoints to encrypt to use in the ZorgAB search index", len(all_endpoints))
        return self.__raw_endpoints_encryptor.encrypt(all_endpoints)


class ZorgABNormalizedOrganizationsProvider:
    """
    Provides normalized organizations for the ZorgAB search index command.
    Scrapes organizations from ZorgAB, normalizes them, and optionally merges in mock organizations
    based on what is configured.
    """

    @inject.autoparams("zorgab_scraper", "organization_normalizer", "mock_organization_repository")
    def __init__(
        self,
        zorgab_scraper: ZorgabScraper,
        organization_normalizer: OrganizationNormalizer,
        mock_organization_repository: MockNormalizedOrganizationReadRepository,
        include_mock_organizations: bool,
    ) -> None:
        self.__zorgab_scraper = zorgab_scraper
        self.__organization_normalizer = organization_normalizer
        self.__mock_organization_repository = mock_organization_repository
        self.__include_mock_organizations = include_mock_organizations

    def get_all(
        self,
        scrape_limit: int,
        scrape_workers: int,
        identifier_sources: list[IdentifierSource],
    ) -> NormalizedOrganizations:
        seen_ids: set[str] = set()

        logger.info(
            "Scraping organizations from ZorgAB (limit=%d, workers=%d, sources=%s)",
            scrape_limit,
            scrape_workers,
            [source.value for source in identifier_sources],
        )

        try:
            entries = self.__zorgab_scraper.run(scrape_limit, scrape_workers, identifier_sources)
        except Exception:
            logger.exception(
                "Scraping organizations from ZorgAB failed (limit=%d, workers=%d, sources=%s)",
                scrape_limit,
                scrape_workers,
                [source.value for source in identifier_sources],
            )
            raise

        for entry in entries:
            logger.debug("Normalizing organization with entry fullUrl=%s", entry.full_url)
            normalized_organization = self.__organization_normalizer.normalize(entry.resource)
            seen_ids.add(normalized_organization["id"])
            yield normalized_organization

        if self.__include_mock_organizations:
            for mock_organization in self.__mock_organization_repository.get_mock_organizations():
                if mock_organization["id"] in seen_ids:
                    raise RuntimeError(
                        "Duplicate organization id between normalized organizations and mock organizations: %s"
                        % mock_organization.get("id"),
                    )
                yield mock_organization
