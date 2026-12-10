from argparse import Namespace
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import inject
import orjson
import pytest
from pytest_mock import MockerFixture

from app.cli.commands.update_zorgab_search_index_command import UpdateZorgABSearchIndexCommand
from app.config.models import Config, HealthcareAdapterType
from app.db.repositories import (
    DataServiceRepository,
    EndpointRepository,
    IdentifyingFeatureRepository,
    OrganisationRepository,
    SystemRoleRepository,
)
from app.search_indexation.constants import (
    SEARCH_INDEX_OUTPUT_ZORGAB_ADDRESSING_FILENAME,
    SEARCH_INDEX_OUTPUT_ZORGAB_ORGANIZATIONS_FILENAME,
)
from app.search_indexation.models import EncryptedEndpoints, NormalizedOrganizations
from app.zal_importer.enums import IdentifyingFeatureType, OrganisationType
from app.zorgab_scraper.config import IdentifierSource, ZorgABScraperConfig
from tests.utils import configure_bindings


@dataclass(slots=True)
class SearchIndexResult:
    normalized_organizations: NormalizedOrganizations
    encrypted_endpoints: EncryptedEndpoints


SEARCH_INDEX_SCENARIOS = ["basic", "missing_address", "aliases", "geolocation"]
REAL_AND_MOCKED_ORGANIZATIONS_SCENARIO = "real_and_mocked_organizations"
MOCK_ORGANIZATION_IDS = {"agb:99999997", "agb:99999998"}
MOCK_ENDPOINT_IDS = {"9999999990000001", "9999999990000002", "9999999990000003"}


class TestUpdateZorgABSearchIndexCommandFunctional:
    @pytest.fixture
    def paths(
        self,
        tmp_path: Path,
        test_resources_path: Path,
        test_stubs_path: Path,
        test_snapshots_path: Path,
        test_identifier_sources_path: Path,
    ) -> dict[str, Path]:
        return {
            "test_snapshots_path": test_snapshots_path,
            "test_identifier_sources_path": test_identifier_sources_path,
            "search_index_temp_path": tmp_path / "search_index",
            "test_stubs_path": test_stubs_path,
            "search_index_output_path": tmp_path / "static/search",
            "search_index_resources_mock_path": test_resources_path / "search_index",
        }

    @pytest.fixture()
    def include_mock_organizations(self, config: Config) -> None:
        config.search_indexation.include_mock_organizations = True

    @pytest.fixture()
    def configure_app(self, config: Config, paths: dict[str, Path], mocker: MockerFixture) -> None:
        config.app.healthcare_adapter = HealthcareAdapterType.zorgab
        config.app.mock_base_url = "https://dva-mock.url"

        config.zorgab_scraper = ZorgABScraperConfig(
            zakl_path=paths["test_identifier_sources_path"] / "zakl_dummy.xml",
            agb_csv_path=paths["test_identifier_sources_path"] / "agb_dummy.csv",
        )

        mocker.patch("app.bindings.SEARCH_INDEX_OUTPUT_PATH", paths["search_index_output_path"])
        mocker.patch("app.bindings.SEARCH_INDEX_RESOURCES_MOCK_PATH", paths["search_index_resources_mock_path"])
        mocker.patch("app.bindings.SEARCH_INDEX_TEMP_PATH", paths["search_index_temp_path"])

        configure_bindings(config=config)

    @pytest.fixture()
    def seed_db(
        self,
        organisation_repository: OrganisationRepository,
        identifying_feature_repository: IdentifyingFeatureRepository,
        endpoint_repository: EndpointRepository,
        data_service_repository: DataServiceRepository,
        system_role_repository: SystemRoleRepository,
    ) -> None:
        """Seed the database with one organisation per scenario, each with 3 endpoints.

        Seeding order is deterministic so that auto-increment IDs in the snapshot are stable:
          • basic        dataservice 48 (AGB 11111111) → auth=1,  token=2,  resource=3
          • aliases      dataservice 49 (URA 12345678) → auth=4,  token=5,  resource=6
          • missing_addr dataservice 51 (AGB 87654321) → auth=7,  token=8,  resource=9
          • geolocation  dataservice 63 (AGB 99999999) → auth=10, token=11, resource=12
        """
        import_reference = "test-import-2024"

        organizations = [
            ("basic-org", OrganisationType.ZA, IdentifyingFeatureType.AGB, "11111111", "48"),
            ("aliases-org", OrganisationType.ZA, IdentifyingFeatureType.URA, "12345678", "49"),
            (
                "missing-address-org",
                OrganisationType.ZA,
                IdentifyingFeatureType.AGB,
                "87654321",
                "51",
            ),
            ("geolocation-org", OrganisationType.ZA, IdentifyingFeatureType.AGB, "99999999", "63"),
        ]

        for (
            name,
            organization_type,
            identifying_feature_type,
            identifying_feature_value,
            data_service_external_id,
        ) in organizations:
            organization = organisation_repository.create(
                name=name, type=organization_type, import_ref=import_reference, persist=True
            )

            identifying_feature_repository.create(
                organisation_id=organization.id,
                type=identifying_feature_type,
                value=identifying_feature_value,
                import_ref=import_reference,
                persist=True,
            )

            auth_endpoint = endpoint_repository.create(url=f"https://{name}.example.com/auth", persist=True)
            token_endpoint = endpoint_repository.create(url=f"https://{name}.example.com/token", persist=True)
            resource_endpoint = endpoint_repository.create(url=f"https://{name}.example.com/resource", persist=True)

            dataservice = data_service_repository.create(
                organisation_id=organization.id,
                external_id=data_service_external_id,
                name=f"{name} data service",
                auth_endpoint_id=auth_endpoint.id,
                token_endpoint_id=token_endpoint.id,
                persist=True,
            )

            system_role_repository.create(
                data_service_id=dataservice.id,
                code=f"{name}-B-FHIR",
                resource_endpoint_id=resource_endpoint.id,
                persist=True,
            )

    @pytest.mark.usefixtures("configure_app", "seed_db")
    def test_endpoints_are_jwe_encrypted(
        self,
        paths: dict[str, Path],
        mocker: MockerFixture,
        endpoint_repository: EndpointRepository,
    ) -> None:
        self._patch_zorgab_http_response(mocker, paths, "basic")
        self._execute_search_index_command()
        search_index_result: SearchIndexResult = self._parse_search_index_result(paths)

        database_endpoint_ids = {str(endpoint.id) for endpoint in endpoint_repository.find_all()}
        assert set(search_index_result.encrypted_endpoints.keys()) == database_endpoint_ids

        for endpoint_id in database_endpoint_ids:
            assert not search_index_result.encrypted_endpoints[endpoint_id].startswith("https://")

    @pytest.mark.parametrize("scenario", SEARCH_INDEX_SCENARIOS)
    @pytest.mark.usefixtures("configure_app", "seed_db")
    def test_search_index_scenario_matches_snapshot(
        self,
        paths: dict[str, Path],
        scenario: str,
        mocker: MockerFixture,
        endpoint_repository: EndpointRepository,
    ) -> None:
        self._patch_zorgab_http_response(mocker, paths, scenario)
        self._execute_search_index_command()
        search_index_result: SearchIndexResult = self._parse_search_index_result(paths)

        snapshot_file = paths["test_snapshots_path"] / f"search-index-{scenario}.json"
        normalized_organizations = self._load_normalized_organizations_from_file(snapshot_file)
        assert search_index_result.normalized_organizations == normalized_organizations
        assert set(search_index_result.encrypted_endpoints.keys()) == {
            str(e.id) for e in endpoint_repository.find_all()
        }

    @pytest.mark.usefixtures("include_mock_organizations", "configure_app", "seed_db")
    def test_mock_organizations_included_when_flag_enabled(
        self,
        paths: dict[str, Path],
        mocker: MockerFixture,
        endpoint_repository: EndpointRepository,
    ) -> None:
        self._patch_zorgab_http_response(mocker, paths, REAL_AND_MOCKED_ORGANIZATIONS_SCENARIO)
        self._execute_search_index_command()
        search_index_result: SearchIndexResult = self._parse_search_index_result(paths)
        snapshot_file = paths["test_snapshots_path"] / f"search-index-{REAL_AND_MOCKED_ORGANIZATIONS_SCENARIO}.json"
        normalized_organizations = self._load_normalized_organizations_from_file(snapshot_file)

        organization_ids = {organization["id"] for organization in search_index_result.normalized_organizations}
        database_endpoint_ids = {str(endpoint.id) for endpoint in endpoint_repository.find_all()}

        assert search_index_result.normalized_organizations == normalized_organizations
        assert "agb:11111111" in organization_ids
        assert organization_ids >= MOCK_ORGANIZATION_IDS

        #  compare the set of endpoint IDs in the output with the union of database endpoint IDs and mock endpoint IDs
        assert set(search_index_result.encrypted_endpoints.keys()) == database_endpoint_ids | MOCK_ENDPOINT_IDS

        interoplab = next(o for o in search_index_result.normalized_organizations if o["id"] == "agb:99999997")
        assert interoplab["name"] == "Interoplab Hospital"
        assert interoplab["data_services"][0]["resource_endpoint"] == "9999999990000003"

        no_dataservice = next(o for o in search_index_result.normalized_organizations if o["id"] == "agb:99999998")
        assert no_dataservice.get("data_services") == []

        # Verify mock endpoint URLs are JWE-encrypted, not stored as plaintext
        for endpoint_id in MOCK_ENDPOINT_IDS:
            assert not search_index_result.encrypted_endpoints[endpoint_id].startswith("https://")

    @pytest.mark.usefixtures("include_mock_organizations", "configure_app", "seed_db")
    def test_when_clashing_ids_mock_organizations_take_precedence_over_database_organizations(
        self,
        paths: dict[str, Path],
        mocker: MockerFixture,
        endpoint_repository: EndpointRepository,
    ) -> None:
        """Clashing id is 1"""
        self._patch_zorgab_http_response(mocker, paths, REAL_AND_MOCKED_ORGANIZATIONS_SCENARIO)
        self._execute_search_index_command()
        search_index_result: SearchIndexResult = self._parse_search_index_result(paths)

        actual_organization_ids = {organization["id"] for organization in search_index_result.normalized_organizations}

        database_endpoint_ids = {str(endpoint.id) for endpoint in endpoint_repository.find_all()}
        expected_endpoint_ids = database_endpoint_ids | {"9999999990000001", "9999999990000002", "9999999990000003"}

        assert actual_organization_ids >= MOCK_ORGANIZATION_IDS
        assert set(search_index_result.encrypted_endpoints.keys()) == expected_endpoint_ids
        assert len(search_index_result.encrypted_endpoints) == len(expected_endpoint_ids)
        assert "1" in search_index_result.encrypted_endpoints

        for endpoint_id in expected_endpoint_ids:
            assert not search_index_result.encrypted_endpoints[endpoint_id].startswith("https://")

    def _patch_zorgab_http_response(self, mocker: MockerFixture, paths: dict[str, Path], scenario_name: str) -> None:
        stub_file = paths["test_stubs_path"] / f"zorgab_search_bundle_{scenario_name}.json"
        payload = orjson.loads(stub_file.read_bytes())

        response = mocker.MagicMock(status_code=200)
        response.json.return_value = payload

        session = mocker.MagicMock()
        session.get.return_value = response

        mocker.patch("app.healthcarefinder.zorgab.zorgab.requests.Session", return_value=session)

    @staticmethod
    def _execute_search_index_command() -> None:
        args = Namespace(
            scrape_limit=10,
            scrape_workers=2,
            scrape_sources=[IdentifierSource.zakl_xml, IdentifierSource.agb_csv],
        )

        command = inject.instance(UpdateZorgABSearchIndexCommand)
        command.run(args)

    def _parse_search_index_result(self, paths: dict[str, Path]) -> SearchIndexResult:
        organizations_file = paths["search_index_output_path"] / SEARCH_INDEX_OUTPUT_ZORGAB_ORGANIZATIONS_FILENAME
        addressing_file = paths["search_index_output_path"] / SEARCH_INDEX_OUTPUT_ZORGAB_ADDRESSING_FILENAME

        return SearchIndexResult(
            normalized_organizations=self._load_normalized_organizations_from_file(organizations_file),
            encrypted_endpoints=self._load_encrypted_endpoints_from_file(addressing_file),
        )

    @staticmethod
    def _load_normalized_organizations_from_file(file: Path) -> NormalizedOrganizations:
        data = orjson.loads(file.read_bytes())

        if not isinstance(data, list):
            raise ValueError(f"Expected a list of normalized organizations in {file}")

        return sorted(
            cast(NormalizedOrganizations, data),
            key=lambda organization: str(organization["id"]),
        )

    @staticmethod
    def _load_encrypted_endpoints_from_file(file: Path) -> EncryptedEndpoints:
        data = orjson.loads(file.read_bytes())

        if not isinstance(data, dict):
            raise ValueError(f"Expected a dictionary of encrypted endpoints in {file}")

        return cast(EncryptedEndpoints, data)
