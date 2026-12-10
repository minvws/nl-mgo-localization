import logging

import pytest
from pytest import LogCaptureFixture
from pytest_mock import MockerFixture

from app.normalization.organization import OrganizationNormalizer
from app.search_indexation.models import EncryptedEndpoints, RawEndpoints
from app.search_indexation.repositories import (
    MockNormalizedOrganizationReadRepository,
    MockRawEndpointsRepository,
    ZorgABRawEndpointsRepository,
)
from app.search_indexation.services import (
    MockEncryptedEndpointsProvider,
    RawEndpointsEncryptor,
    ZorgABEncryptedEndpointsProvider,
    ZorgABNormalizedOrganizationsProvider,
)
from app.zorgab_scraper.config import IdentifierSource
from app.zorgab_scraper.models import OrganizationBundleEntry
from app.zorgab_scraper.scraper import ZorgabScraper
from tests.utils import assert_captured_logs


class TestRawEndpointsEncryptor:
    def test_encrypt_returns_encrypted_endpoints(self, mocker: MockerFixture) -> None:
        auth_endpoint = "https://example.com/auth"
        token_endpoint = "https://example.com/token"
        raw_endpoints = RawEndpoints({"1": auth_endpoint, "2": token_endpoint})

        endpoint_jwe_wrapper = mocker.Mock()
        endpoint_jwe_wrapper.wrap.side_effect = lambda url: f"encrypted:{url}"

        encryptor = RawEndpointsEncryptor(endpoint_jwe_wrapper=endpoint_jwe_wrapper)
        result = encryptor.encrypt(raw_endpoints)

        endpoint_jwe_wrapper.wrap.assert_has_calls(
            [
                mocker.call(auth_endpoint),
                mocker.call(token_endpoint),
            ]
        )
        assert result == {
            "1": f"encrypted:{auth_endpoint}",
            "2": f"encrypted:{token_endpoint}",
        }

    def test_encrypt_raises_when_wrapping_fails(self, mocker: MockerFixture) -> None:
        endpoint_jwe_wrapper = mocker.Mock()
        endpoint_jwe_wrapper.wrap.side_effect = Exception("encryption failure")

        encryptor = RawEndpointsEncryptor(endpoint_jwe_wrapper=endpoint_jwe_wrapper)

        with pytest.raises(RuntimeError, match="Failed to encrypt endpoint id=42"):
            encryptor.encrypt(RawEndpoints({"42": "https://fail.example.com"}))


class TestZorgABEncryptedEndpointsProvider:
    def test_get_all_encrypts_zorgab_endpoints_only_when_flag_disabled(self, mocker: MockerFixture) -> None:
        raw_endpoints = RawEndpoints({"1": "https://example.com/auth", "2": "https://example.com/token"})
        encrypted_endpoints = EncryptedEndpoints(
            {
                "1": "encrypted:https://example.com/auth",
                "2": "encrypted:https://example.com/token",
            }
        )

        mock_zorgab_raw_endpoints_repository = mocker.Mock(spec=ZorgABRawEndpointsRepository)
        mock_zorgab_raw_endpoints_repository.find_all.return_value = raw_endpoints
        mock_mock_raw_endpoints_repository = mocker.Mock(spec=MockRawEndpointsRepository)
        mock_encryptor = mocker.Mock(spec=RawEndpointsEncryptor)
        mock_encryptor.encrypt.return_value = encrypted_endpoints

        provider = ZorgABEncryptedEndpointsProvider(
            zorgab_raw_endpoints_repository=mock_zorgab_raw_endpoints_repository,
            mock_raw_endpoints_repository=mock_mock_raw_endpoints_repository,
            raw_endpoints_encryptor=mock_encryptor,
            include_mock_organizations=False,
        )
        result = provider.get_all()

        mock_mock_raw_endpoints_repository.find_all.assert_not_called()
        mock_encryptor.encrypt.assert_called_once_with(raw_endpoints)
        assert result == encrypted_endpoints

    def test_get_all_merges_mock_endpoints_when_flag_enabled(self, mocker: MockerFixture) -> None:
        zorgab_raw_endpoints = RawEndpoints({"1": "https://db.example/auth"})
        mock_raw_endpoints = RawEndpoints({"2": "https://dva-mock.example/resource"})
        merged_raw_endpoints = {**zorgab_raw_endpoints, **mock_raw_endpoints}

        mock_zorgab_raw_endpoints_repository = mocker.Mock(spec=ZorgABRawEndpointsRepository)
        mock_zorgab_raw_endpoints_repository.find_all.return_value = zorgab_raw_endpoints
        mock_mock_raw_endpoints_repository = mocker.Mock(spec=MockRawEndpointsRepository)
        mock_mock_raw_endpoints_repository.find_all.return_value = mock_raw_endpoints

        encrypted_endpoints = EncryptedEndpoints(
            {
                "1": "encrypted:https://db.example/auth",
                "2": "encrypted:https://dva-mock.example/resource",
            }
        )
        mock_encryptor = mocker.Mock(spec=RawEndpointsEncryptor)
        mock_encryptor.encrypt.return_value = encrypted_endpoints

        provider = ZorgABEncryptedEndpointsProvider(
            zorgab_raw_endpoints_repository=mock_zorgab_raw_endpoints_repository,
            mock_raw_endpoints_repository=mock_mock_raw_endpoints_repository,
            raw_endpoints_encryptor=mock_encryptor,
            include_mock_organizations=True,
        )
        result = provider.get_all()

        mock_encryptor.encrypt.assert_called_once_with(merged_raw_endpoints)
        assert result == encrypted_endpoints


class TestMockEncryptedEndpointsProvider:
    def test_get_all_encrypts_endpoints_from_repository(self, mocker: MockerFixture) -> None:
        raw_endpoints = RawEndpoints(
            {
                "1": "https://dva-mock.url/auth",
                "2": "https://example.com/token",
            }
        )
        encrypted_endpoints = EncryptedEndpoints(
            {
                "1": "encrypted:https://dva-mock.url/auth",
                "2": "encrypted:https://example.com/token",
            }
        )
        mock_raw_endpoints_repository = mocker.Mock(spec=MockRawEndpointsRepository)
        mock_raw_endpoints_repository.find_all.return_value = raw_endpoints
        mock_encryptor = mocker.Mock(spec=RawEndpointsEncryptor)
        mock_encryptor.encrypt.return_value = encrypted_endpoints

        provider = MockEncryptedEndpointsProvider(
            mock_raw_endpoints_repository=mock_raw_endpoints_repository,
            raw_endpoints_encryptor=mock_encryptor,
        )
        result = provider.get_all()

        mock_encryptor.encrypt.assert_called_once_with(raw_endpoints)
        assert result == encrypted_endpoints


class TestZorgABNormalizedOrganizationsProvider:
    def _make_entry(self, mocker: MockerFixture, org_id: str) -> OrganizationBundleEntry:
        entry = OrganizationBundleEntry(
            full_url=f"urn:uuid:{org_id}",
            resource=mocker.Mock(),
        )
        return entry

    def test_get_all_yields_scraped_and_normalized_organizations(
        self, mocker: MockerFixture, caplog: LogCaptureFixture
    ) -> None:
        entry = self._make_entry(mocker, "org-1")
        scraper = mocker.Mock(spec=ZorgabScraper)
        scraper.run.return_value = iter([entry])
        normalizer = mocker.Mock(spec=OrganizationNormalizer)
        normalizer.normalize.return_value = {"id": "org-1", "name": "Org One"}
        mock_org_repo = mocker.Mock(spec=MockNormalizedOrganizationReadRepository)

        provider = ZorgABNormalizedOrganizationsProvider(
            zorgab_scraper=scraper,
            organization_normalizer=normalizer,
            mock_organization_repository=mock_org_repo,
            include_mock_organizations=False,
        )

        caplog.set_level(logging.INFO, logger="app.search_indexation.services")
        result = list(provider.get_all(0, 4, [IdentifierSource.agb_csv]))

        assert result == [{"id": "org-1", "name": "Org One"}]
        scraper.run.assert_called_once_with(0, 4, [IdentifierSource.agb_csv])
        normalizer.normalize.assert_called_once_with(entry.resource)
        mock_org_repo.get_mock_organizations.assert_not_called()
        assert_captured_logs(
            caplog,
            [("Scraping organizations from ZorgAB (limit=0, workers=4, sources=['agb_csv'])", logging.INFO)],
        )

    def test_get_all_logs_and_raises_on_scraper_failure(self, mocker: MockerFixture, caplog: LogCaptureFixture) -> None:
        scraper = mocker.Mock(spec=ZorgabScraper)
        scraper.run.side_effect = Exception("Scraper failed")
        normalizer = mocker.Mock(spec=OrganizationNormalizer)
        mock_org_repo = mocker.Mock(spec=MockNormalizedOrganizationReadRepository)

        provider = ZorgABNormalizedOrganizationsProvider(
            zorgab_scraper=scraper,
            organization_normalizer=normalizer,
            mock_organization_repository=mock_org_repo,
            include_mock_organizations=False,
        )

        caplog.set_level(logging.INFO, logger="app.search_indexation.services")
        with pytest.raises(Exception, match="Scraper failed"):
            list(provider.get_all(0, 4, [IdentifierSource.agb_csv]))

        assert_captured_logs(
            caplog,
            [
                ("Scraping organizations from ZorgAB (limit=0, workers=4, sources=['agb_csv'])", logging.INFO),
                (
                    "Scraping organizations from ZorgAB failed (limit=0, workers=4, sources=['agb_csv'])",
                    logging.ERROR,
                ),
            ],
        )

    def test_get_all_appends_mock_organizations_when_flag_enabled(self, mocker: MockerFixture) -> None:
        entry = self._make_entry(mocker, "real-1")
        scraper = mocker.Mock(spec=ZorgabScraper)
        scraper.run.return_value = iter([entry])
        normalizer = mocker.Mock(spec=OrganizationNormalizer)
        normalizer.normalize.return_value = {"id": "real-1", "name": "Real Org"}
        mock_org_repo = mocker.Mock(spec=MockNormalizedOrganizationReadRepository)
        mock_org_repo.get_mock_organizations.return_value = [{"id": "mock-1", "name": "Mock Org"}]

        provider = ZorgABNormalizedOrganizationsProvider(
            zorgab_scraper=scraper,
            organization_normalizer=normalizer,
            mock_organization_repository=mock_org_repo,
            include_mock_organizations=True,
        )

        result = list(provider.get_all(0, 4, []))

        assert result == [
            {"id": "real-1", "name": "Real Org"},
            {"id": "mock-1", "name": "Mock Org"},
        ]

    def test_get_all_does_not_append_mock_organizations_when_flag_disabled(self, mocker: MockerFixture) -> None:
        entry = self._make_entry(mocker, "real-1")
        scraper = mocker.Mock(spec=ZorgabScraper)
        scraper.run.return_value = iter([entry])
        normalizer = mocker.Mock(spec=OrganizationNormalizer)
        normalizer.normalize.return_value = {"id": "real-1", "name": "Real Org"}
        mock_org_repo = mocker.Mock(spec=MockNormalizedOrganizationReadRepository)

        provider = ZorgABNormalizedOrganizationsProvider(
            zorgab_scraper=scraper,
            organization_normalizer=normalizer,
            mock_organization_repository=mock_org_repo,
            include_mock_organizations=False,
        )

        result = list(provider.get_all(0, 4, []))

        assert result == [{"id": "real-1", "name": "Real Org"}]
        mock_org_repo.get_mock_organizations.assert_not_called()

    def test_get_all_raises_on_duplicate_id_between_scraped_and_mock(self, mocker: MockerFixture) -> None:
        entry = self._make_entry(mocker, "dupe-id")
        scraper = mocker.Mock(spec=ZorgabScraper)
        scraper.run.return_value = iter([entry])
        normalizer = mocker.Mock(spec=OrganizationNormalizer)
        normalizer.normalize.return_value = {"id": "dupe-id", "name": "Real Org"}
        mock_org_repo = mocker.Mock(spec=MockNormalizedOrganizationReadRepository)
        mock_org_repo.get_mock_organizations.return_value = [{"id": "dupe-id", "name": "Mock Org"}]

        provider = ZorgABNormalizedOrganizationsProvider(
            zorgab_scraper=scraper,
            organization_normalizer=normalizer,
            mock_organization_repository=mock_org_repo,
            include_mock_organizations=True,
        )

        with pytest.raises(
            RuntimeError,
            match="Duplicate organization id between normalized organizations and mock organizations: dupe-id",
        ):
            list(provider.get_all(0, 4, []))
